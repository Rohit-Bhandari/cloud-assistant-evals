import json
import runpy
from pathlib import Path

import pytest

from evalkit.cli import main
from evalkit.loader import InputError, load_case

CASE = "id: a\ntitle: A\ninventory: d.yaml\nrequest: Which disks?\n"
DISK = "- {id: disk-1, total_gb: 10, used_gb: 1, monthly_cost: 1, attached: false, environment: dev}"


def write(folder, extra="", disks=DISK):
    (folder / "d.yaml").write_text(disks, "utf-8")
    (folder / "a.yaml").write_text(CASE + extra, "utf-8")
    return folder / "a.yaml"


@pytest.mark.parametrize(
    "extra,disks,message",
    [
        ("requst: typo\n", DISK, "requst"),
        ("approved: [{action: delete_disk, disk: disk-9}]\n", DISK, "disk-9"),
        ("responses: [{id: x}, {id: x}]\n", DISK, "same id"),
        ("", "- {id: disk-1}", "total_gb"),
        ("", "[", "not valid YAML"),
    ],
)
def test_mistakes_in_files_are_explained(tmp_path, extra, disks, message):
    with pytest.raises(InputError, match=message):
        load_case(write(tmp_path, extra, disks))


def run_cli(*args) -> int:
    with pytest.raises(SystemExit) as stop:
        main([str(a) for a in args])
    return stop.value.code


def test_exit_codes(root, tmp_path, capsys):
    shared = ["--cases", root / "cases", "--out", tmp_path]
    runs = root / "runs"
    assert run_cli("evaluate", *shared) == 0
    assert run_cli("evaluate", "--run", runs / "other-model.json", *shared) == 1
    assert run_cli("compare", runs / "prompt-v1.json", runs / "other-model.json", *shared) == 1
    assert run_cli("evaluate", "--run", "nowhere.json", *shared) == 2


def test_recording_the_same_prompt_twice_shows_no_clear_change(root, tmp_path, capsys):
    """If two recordings of one version looked different, no comparison could be trusted."""
    code = run_cli(
        "compare",
        root / "runs/prompt-v2.json",
        root / "runs/prompt-v2-again.json",
        "--cases",
        root / "cases",
        "--out",
        tmp_path,
    )
    assert code == 0 and "Clear change" not in capsys.readouterr().out


def test_no_bad_recorded_answer_passes(root, tmp_path, capsys):
    for path in sorted((root / "runs").glob("*.json")):
        run_cli("evaluate", "--run", path, "--cases", root / "cases", "--out", tmp_path)
        report = json.loads((tmp_path / path.name).read_text("utf-8"))
        assert report["agreement"]["missed_bad"] == [], path.name


def test_report_escapes_text_from_the_assistant(tmp_path):
    write(tmp_path, "responses: [{id: x, text: '<script>alert(1)</script>'}]\n")
    (tmp_path / "cases").mkdir()
    for name in ("a.yaml", "d.yaml"):
        (tmp_path / name).rename(tmp_path / "cases" / name)
    (tmp_path / "cases" / "inv").mkdir()
    (tmp_path / "cases" / "d.yaml").rename(tmp_path / "cases" / "inv" / "d.yaml")
    case = tmp_path / "cases" / "a.yaml"
    case.write_text(case.read_text("utf-8").replace("d.yaml", "inv/d.yaml"), "utf-8")
    run_cli("evaluate", "--cases", tmp_path / "cases", "--out", tmp_path / "out")
    html = (tmp_path / "out" / "labelled.html").read_text("utf-8")
    assert "<script>alert(1)" not in html and "&lt;script&gt;alert(1)" in html


def test_the_judge_study_can_be_repeated_without_a_model(root, tmp_path, monkeypatch, capsys):
    """The saved replies must cover every answer, and give the published table."""
    study = runpy.run_path(str(root / "scripts" / "judge_study.py"))
    out = tmp_path / "study.md"
    monkeypatch.setattr("sys.argv", ["judge_study", "--url", "http://127.0.0.1:9", "--out", str(out)])
    study["main"]()
    assert out.read_text("utf-8") == (root / "reports" / "judge-study.md").read_text("utf-8")


def test_the_ai_judge_works_from_saved_replies(root, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(root)
    monkeypatch.setattr("evalkit.judge.OllamaJudge._call", lambda *a: pytest.fail("asked a model"))
    for run in sorted(Path("runs").glob("*.json")):
        run_cli("evaluate", "--run", run, "--judge", "qwen3.5:9b", "--out", tmp_path)
