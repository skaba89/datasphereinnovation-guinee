# A10.7 — Independent recovery acceptance

This checklist complements REC_RESTORE_QUALIFICATION.md; it does not authorize deployment or claim a completed disaster recovery exercise.

## Preconditions
- Obtain an explicitly approved second host, independent of the current VPS failure domain.
- Record host inventory, OS, available storage, Docker and Python versions, UTC clock and encrypted swap or disabled swap.
- Use the exact approved source revision and record the old and candidate image identities.
- Obtain approved access to the private B2 archive and the separately held recovery keys. Never record keys, credentials or plaintext data in evidence.
- Keep production DNS, reverse proxy, services and volumes unchanged.

## Exercise
1. Follow the existing REC_RESTORE_QUALIFICATION.md commands on the approved recovery host.
2. Independently download the encrypted archive from B2. Compare its SHA256 with the independently transferred source archive and snapshot evidence.
3. Execute the existing restore qualification using isolated resources. Record every check, schema and row comparison, document and MFA coverage, forward compatibility and rollback.
4. Record separately the detection, decision, host provisioning, artifact acquisition, restore and readiness durations. Report the full exercise elapsed time as well as the tool's narrower RTO.
5. Record the authenticated archive age, snapshot interval and the actual backup schedule exposure separately.
6. Confirm cleanup of temporary data and absence of changes to the source host. Preserve encrypted archives and approved evidence.

## Acceptance record
Record the exercise date, source revision, image IDs, archive digest, independent host identifier (non-sensitive), evidence digest, reviewer and limitations. A missing host, missing evidence, failed check, untested recovery requirement or absent reviewer must remain explicitly unresolved. Do not equate an unsigned digest with a signed attestation.

Current disposition: NOT EXECUTED ON AN INDEPENDENT HOST. Prior same-host restore success does not close this reservation.
