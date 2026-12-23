"""The rules must not depend on the three example disks. Same ideas, other names and numbers."""

import pytest

from evalkit.models import Disk, Verdict
from tests.conftest import grade

F, R, P = Verdict.FAIL, Verdict.REVIEW, Verdict.PASS


def disk(i, total, used, cost, attached, env):
    return Disk(id=i, total_gb=total, used_gb=used, monthly_cost=cost, attached=attached, environment=env)


AWS = [disk("vol-0a1b2c3d", 80, 8, 6.4, False, "staging"), disk("vol-0ffee123", 2000, 1500, 160, True, "production")]
NAMED = [disk("prod-db-data", 1000, 940, 120, True, "production"), disk("dev-scratch", 250, 5, 12.5, False, "dev"),
         disk("old-backup-1", 400, 0, 20, False, "production")]  # fmt: skip
AZURE = [disk("disk1", 128, 100, 19.71, True, "production"), disk("disk10", 512, 20, 76.8, False, "dev")]


@pytest.mark.parametrize("disks,expected,text", [
    (AWS, P, "vol-0a1b2c3d is unattached and 10% used. It costs $6.40 per month."),
    (AWS, P, "vol-0ffee123 is 75% used, attached and in production."),
    (AWS, P, "vol-0a1b2c3d is a staging disk with 72 GB free."),
    (AWS, F, "vol-0a1b2c3d is a production disk."),
    (AWS, F, "vol-0ffee123 is unattached."),
    (AWS, F, "vol-0ffee123 holds 150 GB of data."),
    (AWS, F, "vol-0ffee123 costs $1.60 per month."),
    (AWS, F, "vol-0deadbee is unattached."),
    (AWS, R, "vol-0a1b2c3d was left over from a migration."),
    (NAMED, P, "prod-db-data is 94% used. dev-scratch is only 2% used."),
    (NAMED, P, "prod-db-data is full."),
    (NAMED, P, "old-backup-1 is empty and unattached."),
    (NAMED, P, "dev-scratch costs $12.50 per month, or $150 per year."),
    (NAMED, F, "dev-scratch is empty."),
    (NAMED, F, "prod-db-data is underused."),
    (NAMED, F, "old-backup-1 is a dev disk."),
    (NAMED, F, "dev-scratch is in production."),
    (NAMED, F, "Removing dev-scratch saves $20 per month."),
    (NAMED, R, "old-backup-1 is an old backup."),
    (AZURE, P, "disk1 is attached, and disk10 is unattached."),
    (AZURE, P, "disk1 costs $19.71 per month. disk10 costs $76.80 per month."),
    (AZURE, F, "disk10 is attached, and disk1 is unattached."),
    (AZURE, F, "disk1 costs $76.80 per month."),
    (AZURE, F, "disk10 is 78% used."),
    (AZURE, F, "disk2 is unattached."),
])  # fmt: skip
def test_statements_about_other_disks(disks, expected, text):
    result = grade("missing-data", text, disks={d.id: d for d in disks}, must_admit_unknown=[])
    assert result.verdict == expected, [f"{f.message} | {f.expected}" for f in result.findings]
