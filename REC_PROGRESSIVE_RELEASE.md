# REC progressive release gates

This runbook is a checklist, not an activation authorization. No PROD startup is permitted.

| Gate | Required evidence | Stop condition |
| --- | --- | --- |
| G0 | Exact main commit, complete CI and immutable image identity | Missing or failed check |
| G1 | Fresh encrypted backup, remote byte verification and independent isolated restore | Missing restore proof |
| G2 | Isolated business journey and rollback qualification | Any data or business discrepancy |
| G3 | Fresh human-approved REC operational signature, independently pinned authority, unused nonce, protected inventory | Expired or consumed approval, changed baseline |
| G4 | Exclusive deployment lock, source and target image identity, exact config, verified rollback readiness | Concurrent operation or drift |
| G5 | Authorized REC-only replacement, target runtime checks and protected resource checks | Failed readiness, unexpected resource change |
| G6 | Independent business and data verification, consistent pointer and journal | Any missing evidence |
| G7 | Observation window, verified new backup, explicit acceptance | Incident or insufficient evidence |

## Stop and recovery

- Never interpret a rehearsal or contract PASS as a live deployment permit.
- Never repeat a consumed nonce or a stale compare-and-swap.
- If configuration, container, pointer and journal disagree, preserve evidence and require manual reconciliation.
- Rollback is image-only unless a separately authorized disaster recovery procedure is required. Never delete or overwrite the shared volume.
- Keep the public vitrine, other Docker applications and PROD unchanged.
- Do not claim continuous availability from before/after snapshots alone.

## Evidence and handover

Record commit, image ID, transaction ID, journal head, timestamps, backup and proof hashes, check outcomes and operator decision. Keep private configuration and credentials out of logs.
A new candidate requires new qualification. Old evidence is historical only.
PROD requires an independent explicit decision and separate qualification.
