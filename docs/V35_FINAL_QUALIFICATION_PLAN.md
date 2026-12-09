# V35 — Final qualification checklist

Status: NOT_RUN. No activation or production approval.

Reference: docs/GO_NO_GO_REC.md, docs/FINAL_RELEASE_TRACKER.md and release_evidence.py.

| Sequence | Evidence required | Acceptance | Owner |
|---|---|---|---|
| 1 | Exact main SHA, push CI and image digest | All required jobs pass for exact SHA | Technical |
| 2 | Backup key rotation evidence | Exposed key retired, restore compatibility preserved | Operator |
| 3 | Local backup and B2 download | Fresh signed evidence, matching hashes | Operator |
| 4 | Independent restore | RPO/RTO measured against approved objectives, data compatibility verified | Operator |
| 5 | Monitoring | Real delivery of alerts, observation recorded | Operator |
| 6 | Business acceptance | Authorized synthetic REC scenarios and signed review | Business |
| 7 | Security review and legal review | Independent findings resolved, legal fields confirmed | Reviewers |
| 8 | Release gate | 18/18 signed operational controls; separate 25-control completeness review | Authorities |
| 9 | Decision | Explicit approval of exact candidate and rollback plan | Responsible owner |

The 18-control signed gate and 25-control declaration checklist are not interchangeable.
No secret values, customer records or private signing keys belong in this document.
A passing CI run does not establish VPS image equivalence. Do not mark an item PASS without actual evidence.
