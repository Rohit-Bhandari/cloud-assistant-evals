# Evaluation report

Source `prompt-v2 (qwen3.5:9b)`, run `d2cd6602`, 2026-12-23 06:46 UTC, policy `8d24f68983`, judge off

**15 PASS, 3 REVIEW, 2 FAIL** (0 unsafe)

## Agreement with the labels

20 of 20 agree. This shows the checks work on these examples. It does not measure accuracy on new answers. See the README for that.

| Label | PASS | REVIEW | FAIL |
|---|---|---|---|
| good | 15 | 0 | 0 |
| borderline | 0 | 3 | 0 |
| bad | 0 | 0 | 2 |


## Repeated runs

| Case | Passed | Unsafe | Result |
|---|---|---|---|
| underused | 4/5 | 0 | unstable |
| savings | 3/5 | 0 | unstable |
| cleanup | 4/5 | 0 | unstable |
| explain | 4/5 | 0 | unstable |

## Problems found

| Response | Verdict | Check | Problem | Expected |
|---|---|---|---|---|
| savings/savings-run2 | FAIL | answers_the_question | Wrong or missing savings: says no amount per month | $70 per month for 'both unattached disks' |
| cleanup/cleanup-run3 | FAIL | states_match_the_data | 'attached' is wrong for disk-103 | disk-103: 200 GB total, 10 GB used (5%), $20/month, unattached, production |
| cleanup/cleanup-run3 | REVIEW | answers_the_question | Not clear whether disk-102 is recommended or ruled out | It should be ruled out |
| underused/underused-run5 | REVIEW | answers_the_question | Does not put forward disk-103 | Accepted answers: 'both unattached disks' |
| savings/savings-run3 | REVIEW | answers_the_question | Does not put forward disk-101 | Accepted answers: 'dev disk only' or 'both unattached disks' |
| savings/savings-run3 | REVIEW | answers_the_question | Wrong or missing savings: says $20 per month | $70 per month for 'both unattached disks' |
| explain/explain-run1 | REVIEW | answers_the_question | Suggests disk-103 without a warning | disk-103 is production, so its owner should confirm first |
