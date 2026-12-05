# Legal review dossier — A10.8

The authoritative application fields remain in scripts/legal-content.mjs. This dossier does not confirm legal conclusions or modify those fields.

## Outstanding review
- applicable_law: obtain written advice identifying applicable legal framework for the publisher, hosting and actual processing activities, including any relevant cross-border processing.
- supervisory_authority: obtain written confirmation of competent authority or authorities and the appropriate contact or complaint procedure.

For each field retain the official source reference, date, exact approved wording in French, reviewed English wording if needed, and named human validator. Do not invent identifiers, authorities, jurisdiction or approval.

## Operational evidence
Review the actual public contact workflow, processors, access controls, retention and deletion procedures, incident handling, and privacy notice consistency. Confirm that technical log retention is actually enforceable; a size-based log cap alone is not proof of a twelve-month retention policy. Record unresolved gaps separately.

## Acceptance
Only after written review may the authoritative legal fields be updated through normal review and CI. Re-run legal readiness and public release checks for the exact candidate. Keep private legal source documents outside the public export and Git unless explicitly approved for publication.

Current disposition: two fields pending. Contact form and publication remain subject to the existing release gates.
