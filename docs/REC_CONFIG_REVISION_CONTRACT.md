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

## Status

`rec_key_generation.py` implements the registry part, inactive: a complete resealed
registry per key generation, with its single-entry revision chain anchored on the
configuration it was derived from. Migration of schema-1 entries is a copy; the
historical entries stay untouched. Because every release of a generation carries
the same key, an image rollback inside it cannot restore the same key, an image rollback inside it cannot restore an older key.

`rec_key_rotation.py` implements the transition itself: signed single-use
authorization, attempt journal, atomic registry exchange, container replacement at
identical image, verification and signed rollback before commit. Fault injection runs
in `scripts/rec_transaction_lab.py` (`key_*`). It has never been run on REC.

A configuration hash is not a key identifier or a secret store. Keep private
configuration bytes root-only. Do not edit historical manifests or active.json.
