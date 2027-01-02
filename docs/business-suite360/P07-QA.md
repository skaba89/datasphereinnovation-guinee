# P07 — Qualification CRM / ERP

This read-only evidence helper is complementary to the existing REC release gate and business coverage matrix. It never authenticates, sends requests, or authorizes production. Run existing QA only in an isolated candidate with synthetic records; do not exercise mutations on a live tenant.

Baseline reviewed: main `d4cde29f66886ba54c613c0305d109fb029b0dd2`.
GitHub Actions showed successful jobs on that baseline:
- REC transaction and candidate business: run 53116561085.
- CMS qualification: run 53116561059.
- Dependency audit Python 3.10 and 3.12: run 53116561089.
- DSIG CI regression (both versions), browser acceptance, Docker smoke, public Docker smoke: run 53116561117.

Public media processing and SEO export were skipped on Python 3.10, succeeded on 3.12. This is historical CI evidence, not a live environment measurement. Individual assertions and application behavior were not independently replayed here.

Normalize trusted GitHub run metadata for the exact target commit into a local JSON object containing `commit` and `jobs`, with each job containing `name`, `conclusion`, and `steps` (each with `name` and `conclusion`). Verify each run's head SHA against the target before normalization; the helper cannot authenticate a user-produced report. Run:

    python3 scripts/business_suite_qa_evidence.py report.json EXPECTED_COMMIT
    python3 -m unittest discover -p test_business_suite_qa_evidence.py

Additional acceptance before requesting GO (record actual evidence, operator and environment):
- Login, MFA, session expiry, account recovery and deny unauthorized access.
- CRM lead to opportunity, organization, tasks, quote and contract.
- ERP mission, billing, payments, reconciliation, credit notes, SaaS subscription.
- Portal and object isolation, four-eyes approvals, denied cross-role access.
- Persistence, concurrency, restart and synthetic restore; desktop and mobile browsers.
- Record uncovered cells in the existing business coverage matrix and resolve release-blocking defects.
- Re-run the complete reference CI on the integrated candidate only after confirming runner budget/approval.
- No production credentials, no real customer data, no external messages, no paid calls.

## Corrections du 2 janvier 2027

| Défaut reproduit | Correction | Test |
| --- | --- | --- |
| Une créance ou un paiement de mission était accepté avec une référence déjà enregistrée, écrite avec une autre casse. Les avoirs, décaissements et factures SaaS le refusaient déjà. | Refus 409, même règle partout. Aucune migration, aucune donnée existante modifiée. | `test_references_differing_only_by_case_are_duplicates` |
| Le rapport hebdomadaire comptait comme gagnée ou perdue une opportunité simplement modifiée après sa clôture. | Seul le passage au statut compte. | `test_won_and_lost_count_the_change_not_later_edits` |

Chaque test a échoué avant la correction. SQLite ignore la casse des lettres
non accentuées seulement, comme pour les autres registres.
