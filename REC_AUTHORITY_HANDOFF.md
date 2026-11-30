# REC operational authority handoff

The rehearsal authority is not the operational authority. Generate a distinct Ed25519 key offline; keep its private key encrypted and outside the VPS and repository. Transfer only the raw 32-byte public key and verify its SHA-256 fingerprint independently. Do not copy private keys into deployment logs.

The operational ledger must be initialized explicitly once, in a private directory. Never reset an existing ledger or reuse a consumed nonce. Keep existing rehearsal evidence unchanged.

Before signing, independently verify the exact candidate revision and image, encrypted backup, remote copy, restored database, source generation, protected resource inventory and write quiescence. Approve only a fresh transaction. An expired rehearsal is historical evidence, not a live permit.

After replacement, business validation must concern the same transaction, release and runtime generation. Record the observed results without credentials or customer data. A signed statement cannot replace the underlying checks.

No production activation is authorized by this handoff. Do not proceed when any prerequisite is missing.
