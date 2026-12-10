# Operational qualification V251–V260

Status: NOT_RUN on the VPS. No production authorization.

## Execution boundaries

- Preserve the approved REC registry, original database, and V241 inert reference.
- Never start the V241 reference or use global Docker prune.
- Review exact container and image identities and approved manifests before any mutation.
- No automatic worker sends, Telegram/SMTP delivery, candidate startup or restart policy changes from this runbook.
- Do not expose credentials, raw Docker environment, or private logs in public issues or CI artifacts.

## Independent qualification tracks

| Track | Required evidence |
| --- | --- |
| Incident storage | Reject malformed state and hardlinks; preserve previous valid state |
| Telegram adapter | Simulated rejection, retry, acceptance, recovery; separately approved test destination for real transport |
| Restore | Independently downloaded object digest, authenticated Fernet decryption, SQLite integrity and foreign keys, private scratch on verified tmpfs, cleanup |
| Workers | Pinned REC identity, healthy container, ready endpoint; no unintended sends |
| Candidate | Exact image, dedicated volume, local port, expected actual network attachment; independent external routing check |
| Restart | Approved manifest review, rollback, controlled restart rehearsal, drift check |
| Docker protection | Include stopped containers in inventory; no deletion authorized by a pure validator |
| Release | Exact commit, artifact digests, independently reviewed evidence; distinguish CI from VPS and business tests |

## Integration gate

Run Python 3.10 and 3.12 regression, browser acceptance, Docker smoke, dependency audit, CMS and REC transaction qualification. Check results for the exact merged commit. Validate VPS procedures separately with exclusive coordination of state-changing actions.

The modules do not enforce a host-wide deletion policy or automatically configure systemd. Hash matching does not authenticate evidence provenance. A transport receipt is not a human delivery receipt. Temporary-file deletion is not secure erasure; verify RAM-backed scratch before processing real backups.

Final status remains NO_GO for business production until the existing release gate and human approval are satisfied.
