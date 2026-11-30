# REC final qualification handoff

The operational contracts are not an execution permit. Do not start PROD.

## Remaining implementation blockers

- Provision a distinct operational signing authority and trusted pins.
- Bind independent restoration evidence and write quiescence to a fresh candidate.
- Integrate the authorized REC-only executor and its image-only rollback.
- Exercise the complete transaction on isolated infrastructure, including interruption and recovery.
- Verify business behavior and data integrity independently before pointer commit.

## Candidate qualification

Use a fresh exact main revision after required CI succeeds. Verify the immutable local image ID, backup archive checksum, remote copy and independent restoration. Run synthetic business and security checks without mounting live data. Preserve evidence of all checks.

## Progressive deployment

Only after a separate operator approval, a fresh signature and a successful release gate: replace REC only; inspect runtime identity, health, readiness and protected resources; verify business operations and data integrity; reconcile the registry and journal. Stop on any discrepancy. No automatic retry of an ambiguous Docker operation. A single-container replacement may cause downtime; snapshots cannot certify continuous availability.

Production requires a separate qualification and approval.
