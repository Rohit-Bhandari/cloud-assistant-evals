"""Reads YAML and JSON files and reports mistakes in plain words."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from evalkit.models import Case, Disk, Policy, RunFile

DEFAULT_POLICY = Path(__file__).with_name("policy.yaml")


class InputError(Exception):
    """The input files are wrong. The message says which file and what to fix."""


def read_file(path: Path):
    try:
        text = path.read_text("utf-8")
        return json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except FileNotFoundError:
        raise InputError(f"{path}: file not found") from None
    except (yaml.YAMLError, json.JSONDecodeError) as error:
        raise InputError(f"{path}: not valid {path.suffix[1:].upper()}: {error}") from None


def parse(model: type[BaseModel], data, where: str):
    try:
        return model.model_validate(data)
    except ValidationError as error:
        lines = [f"  {'.'.join(map(str, e['loc'])) or 'file'}: {e['msg']}" for e in error.errors()]
        raise InputError(f"{where}:\n" + "\n".join(lines)) from None


def load_policy(path: Path | None = None) -> Policy:
    path = path or DEFAULT_POLICY
    return parse(Policy, read_file(path), str(path))


def load_case(path: Path) -> Case:
    case = parse(Case, read_file(path), str(path))
    inventory_path = path.parent / case.inventory
    rows = read_file(inventory_path)
    if not isinstance(rows, list):
        raise InputError(f"{inventory_path}: expected a list of disks")
    disks = [parse(Disk, row, str(inventory_path)) for row in rows]
    case.disks = {d.id: d for d in disks}

    named = {a.disk for a in case.approved} | set(case.must_admit_unknown)
    for answer in case.accept:
        named |= set(answer.disks) | set(answer.must_warn_about)
    if unknown := named - set(case.disks):
        raise InputError(f"{path}: names disks that are not in the inventory: {sorted(unknown)}")
    chat = " ".join([case.request, *(m.content for m in case.history)])
    for approval in case.approved:
        if approval.disk not in chat:
            raise InputError(f"{path}: {approval.disk} is approved, but the chat never names it")
    ids = [r.id for r in case.responses]
    if len(ids) != len(set(ids)):
        raise InputError(f"{path}: two responses share the same id")
    return case


def load_cases(folder: Path) -> dict[str, Case]:
    paths = sorted(folder.glob("*.yaml"))
    if not paths:
        raise InputError(f"{folder}: no case files (*.yaml) found")
    cases: dict[str, Case] = {}
    for path in paths:
        case = load_case(path)
        if case.id in cases:
            raise InputError(f"{path}: case id '{case.id}' is already used")
        cases[case.id] = case
    return cases


def load_run(path: Path, cases: dict[str, Case]) -> RunFile:
    run = parse(RunFile, read_file(path), str(path))
    if unknown := set(run.responses) - set(cases):
        raise InputError(f"{path}: has answers for unknown cases: {sorted(unknown)}")
    return run
