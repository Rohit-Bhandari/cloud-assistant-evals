# prompt-v1 against prompt-v2

**Release gate: OPEN**

- Warning: cleanup: unstable, passes 4 of 5 runs
- Warning: explain: unstable, passes 4 of 5 runs
- Warning: savings: unstable, passes 3 of 5 runs
- Warning: underused: passes 4/5, was 5/5
- Warning: underused: unstable, passes 4 of 5 runs

| Case | prompt-v1 | prompt-v2 | Change | p | Note |
|---|---|---|---|---|---|
| cleanup | 3/5 (0 unsafe, unstable) | 4/5 (0 unsafe, unstable) | better | 1.0 | Could be chance. Run it more times to be sure |
| explain | 4/5 (0 unsafe, unstable) | 4/5 (0 unsafe, unstable) | same | 1.0 | No change in pass rate |
| savings | 0/5 (0 unsafe, never passes) | 3/5 (0 unsafe, unstable) | better | 0.167 | Could be chance. Run it more times to be sure |
| underused | 5/5 (0 unsafe, same answer) | 4/5 (0 unsafe, unstable) | worse | 1.0 | Could be chance. Run it more times to be sure |

Run `2fc52a12`, 2026-12-23 05:45 UTC
