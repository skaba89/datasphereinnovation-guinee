# REC configuration revision contract

This is the first implementation boundary for P0 backup-key rotation. It is not
an executable rotation procedure. The existing schema-1 registry and its image
transition checks are unchanged.

A configuration revision identifies the same application release and image,
the exact old and new configuration digests and the intended key generation.
Only DSIG_BACKUP_KEY may change. The planner refuses drift, malformed keys and
any other Compose difference, and does not return secret values.

Before any host mutation, the next integration must provide:
- an immutable configuration revision registry and independently anchored
  current generation, with migration from legacy schema-1 entries;
- a distinct signed purpose binding revision, transaction, current generation,
  archive restoration proof, runtime generation and nonce;
- single-use authorization, shared deployment lock and durable attempt journal;
- atomic configuration/pointer persistence and post-replacement checks;
- image rollback resolved against the current key generation, never a historical
  Compose containing the exposed key. An incompatible recovery must stop for
  manual intervention, not silently revert encryption;
- real isolated Docker fault-injection tests and fresh backup/B2 evidence.

A configuration hash is not a key identifier or a secret store. Keep private
configuration bytes root-only. Do not edit historical manifests or active.json.
