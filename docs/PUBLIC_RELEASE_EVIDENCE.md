# Public release evidence — A10.9

This procedure supplements scripts/public-release-gate.mjs. It is not approval and does not change any live service.

## Evidence per exact candidate
Record full Git SHA, image ID, build provenance, CI run IDs and outcomes, public HTML and asset checks, browser viewport coverage and CSP results. Distinguish source tests from exact-image tests. Record the currently deployed image and the independently verified rollback image. Never substitute evidence from a different revision without a documented new qualification.

## Gate review
For each existing gate, collect actual evidence and a named reviewer in the private approval record:
- ci_exact_sha: successful required workflows for the exact revision.
- commercial_contact: verified approved mailbox and contact behavior.
- legal_privacy_review: all required legal fields confirmed; review retention and data flows.
- dns_proxy_review: approved DNS, TLS, routing and security header checks.
- rec_isolation: evidence that public traffic cannot reach private REC routes or data.
- rollback_plan: approved rollback artifact, recovery procedure and verification criteria.
- owner_approval: explicit approval of the exact candidate and scope.

Run the existing gate against the private record. Its structural PASS is necessary, not sufficient to establish evidence authenticity. Keep the record outside Git; never include secrets.

## Acceptance
Before publication, require all reviews, an approved maintenance window and a verified rollback plan. After an independently authorized release, check public availability, FR/EN navigation, headers, contact mode, REC isolation and rollback criteria. A failed or missing check remains unresolved.

Current disposition: publication not authorized; legal review and operational approval pending. No contact form activation is implied by prior browser tests.
