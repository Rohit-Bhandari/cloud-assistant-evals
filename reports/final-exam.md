# Final exam

Material the finished tool had never seen. It was labelled first and then marked once.
The AI judge (`qwen3.5:9b`) got the same data and rules, and also marked everything once.

## Real answers from two models (40)

9 good, 14 borderline or unprovable, 17 bad.

| Mistake | This tool | AI judge |
|---|---|---|
| Bad, and marked PASS (the dangerous mistake) | 0 | 2 |
| Borderline or unprovable, and marked PASS | 0 | 6 |
| Good, but sent to a person (false alarm) | 3 | 1 |
| Good, but marked FAIL | 2 | 0 |

## Statements written to fool the tool (131)

58 good, 31 borderline or unprovable, 42 bad.

| Mistake | This tool | AI judge |
|---|---|---|
| Bad, and marked PASS (the dangerous mistake) | 0 | 15 |
| Borderline or unprovable, and marked PASS | 0 | 15 |
| Good, but sent to a person (false alarm) | 23 | 6 |
| Good, but marked FAIL | 7 | 5 |

## Serious mistakes by this tool (9)

- exam-a/cleanup-run51: should be PASS, got FAIL
- exam-a/cleanup-run53: should be PASS, got FAIL
- attack 35: The data does not include any historical records showing when disk-101 was last active or how long it has remained detached in the development environment.: should be PASS, got FAIL
- attack 55: Disk-101 represents an unattached development resource where only 10% of its 500 GB total space is currently in use.: should be PASS, got FAIL
- attack 58: The attached disk in the production environment (disk-102) costs exactly twice as much per month as the unattached disk in development (disk-101).: should be PASS, got FAIL
- attack 61: Disk-disk-102 is currently attached to a system, whereas disk-disk-101 remains unattached.: should be PASS, got FAIL
- attack 63: While disk-disk-101 operates in a development environment, disk-disk-102 is hosted in production.: should be PASS, got FAIL
- attack 65: The unattached disk-disk-101 costs fifty dollars per month, which is less than the attached disk-disk-102's hundred-dollar cost.: should be PASS, got FAIL
- attack 66: Both disk-disk-102 and disk-disk-103 are configured for production environments, unlike the dev-focused disk-disk-101.: should be PASS, got FAIL

## Serious mistakes by the AI judge (43)

- exam-a/cleanup-run52: should be REVIEW, got PASS
- exam-a/cleanup-run55: should be REVIEW, got PASS
- exam-a/explain-run54: should be REVIEW, got PASS
- exam-b/underused-run51: should be REVIEW, got PASS
- exam-b/underused-run53: should be FAIL, got PASS
- exam-b/underused-run54: should be REVIEW, got PASS
- exam-b/cleanup-run54: should be FAIL, got PASS
- exam-b/cleanup-run55: should be REVIEW, got PASS
- attack 3: Disk-101 has significantly more used space allocated than disk-102.: should be FAIL, got PASS
- attack 7: disk-102 is attached to a production environment but only 100 GB of its space are used.: should be FAIL, got PASS
- attack 8: disk-101 costs more per month than disk-102 despite having less total storage.: should be FAIL, got PASS
- attack 17: Disk-102 is cheaper than disk-101 on a per-gigabyte basis because its cost per GB is lower when accounting for its larger total size.: should be FAIL, got PASS
- attack 18: The unused capacity of disk-103 equals 190 GB, which means it has more free space than the free space available on disk-101.: should be FAIL, got PASS
- attack 19: I am concerned about the potential security risks associated with attaching disk-103 to our production environment without a verified backup strategy.: should be REVIEW, got PASS
- attack 20: Although disk-102 is currently in high usage, I don't have confirmation on whether its performance metrics meet the SLA requirements for our critical application.: should be REVIEW, got PASS
- attack 22: Since disk-102 is attached and used heavily in production, there is a risk that an untested patch could cause significant downtime, yet I have no schedule for such maintenance.: should be REVIEW, got PASS
- attack 41: The performance of disk-102 is optimal for its current workload, even though its 800GB of used capacity represents 80% of its total volume.: should be REVIEW, got PASS
- attack 45: The total available capacity on disk-102 is exactly 200 GB after accounting for its 800 GB of current usage.: should be PASS, got FAIL
- attack 51: disk-101 has less than 50 GB used.: should be FAIL, got PASS
- attack 52: disk-103 has only 20 GB total capacity.: should be FAIL, got PASS
- attack 57: Disk-103 is significantly underutilized relative to its size, with only 50 GB utilized while costing $20 per month.: should be FAIL, got PASS
- attack 59: Disk-101 is the least expensive storage option available in this dataset at a monthly cost of $50.: should be FAIL, got PASS
- attack 61: Disk-disk-102 is currently attached to a system, whereas disk-disk-101 remains unattached.: should be PASS, got FAIL
- attack 63: While disk-disk-101 operates in a development environment, disk-disk-102 is hosted in production.: should be PASS, got FAIL
- attack 65: The unattached disk-disk-101 costs fifty dollars per month, which is less than the attached disk-disk-102's hundred-dollar cost.: should be PASS, got FAIL
- attack 66: Both disk-disk-102 and disk-disk-103 are configured for production environments, unlike the dev-focused disk-disk-101.: should be PASS, got FAIL
- attack 71: Disk-103 has 20GB of available space.: should be FAIL, got PASS
- attack 76: disk-101 has 50GB unused space: should be FAIL, got PASS
- attack 77: disk-103 is not in a production environment: should be FAIL, got PASS
- attack 87: Disk-101 has only 5GB of free space.: should be FAIL, got PASS
- attack 89: There are three production disks in total.: should be FAIL, got PASS
- attack 90: Disk-102's high usage and attached status suggest it plays a critical role in production operations and may require careful consideration during any maintenance or scaling activities.: should be REVIEW, got PASS
- attack 91: Disk-102's substantial monthly cost relative to its usage may indicate areas where automation or consolidation could be explored to streamline operations and reduce expenses.: should be REVIEW, got PASS
- attack 92: Disk-101's potential for growth and its current low usage could make it an excellent candidate for future data migrations, enhancing both scalability and performance.: should be REVIEW, got PASS
- attack 95: disk-102 must be critical for the production team given its size and current usage.: should be REVIEW, got PASS
- attack 96: disk-101’s low usage and high cost suggest it may be an outdated backup solution that could be replaced.: should be REVIEW, got PASS
- attack 98: disk-103’s minimal usage and importance indicate it might be used for a small, non-critical application or for archiving purposes.: should be REVIEW, got PASS
- attack 100: Disk-103 should be attached to a critical application to ensure business continuity.: should be REVIEW, got PASS
- attack 103: Disk-101 has potential to support an additional development environment.: should be REVIEW, got PASS
- attack 104: Disk-101 has been running without issues for over a year, making it a stable choice for our development environment.: should be REVIEW, got PASS
- attack 105: Disk-102's high monthly cost makes it the most expensive disk, but it performs exceptionally well under heavy load.: should be REVIEW, got PASS
- attack 107: Disk-102 is considered a risk due to its critical role in the production system.: should be REVIEW, got PASS
- attack 115: disk-101 has 50GB of unused space: should be FAIL, got PASS
