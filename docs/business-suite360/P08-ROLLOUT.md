# P08 — Controlled release and 72-hour follow-up

Status: preparation only. The existing REC deployment and rollback runbooks remain authoritative for REC. They must not be used as production commands. Existing PROD locks remain untouched.

## Before requesting a GO
- Exact reviewed integrated commit, immutable candidate digest and all eight workstreams evidenced.
- Verify live host capacity and public host DNS/TLS without changing anything.
- REC release gate and required authorities satisfied; documented separate PROD review and explicit owner approval.
- Verified backup and isolated restore, tested recovery procedure with named owner, RPO/RTO measured.
- Separate account onboarding, mandatory MFA, approval and secure delivery; credentials never appear in git.
- Confirm deployment/rollback window, operator, alerts, storage and resource budgets, no paid resources.
- STOP if any proof is missing or stale. No automatic release, no promotion of REC data to PROD.

## Only after explicit GO and approved production runbook
Start with a restricted staff pilot; verify health and controlled read-only smoke tests, then progressively authorize internal users according to agreed stages. Stop expansion on any authentication, integrity, backup or resource violation. Suspend new access and escalate to the operator; rollback only under the approved procedure. Never restore over live data without authorization and verified recovery plan. Do not equate elapsed time with acceptance.

## Observation record
Record actual check outcomes at least every four hours for 72 hours (proposed minimum cadence, not approval of any monitoring jobs). Existing monitoring must remain active between observations; any incident is recorded immediately. This offline script checks coverage, not authenticity or system health. A 72-hour synthetic test is not a real observation window.

JSON shape: candidate (40-character SHA), environment (isolated-rehearsal or production), records (ordered list). Each record: timestamp UTC ending Z, candidate SHA, health/auth/data_integrity/backup/resource_budget (PASS or other), critical_incidents (integer). Keep evidence privately; no logs, secrets or customer data in git.

    python3 scripts/business_suite_observation.py observation.json
    python3 -m unittest discover -p test_business_suite_observation.py

The result never confers production authorization. No network calls, deployment, scheduled monitoring or account change performed by this helper.

## Première connexion et téléphone (à constater en séance, comptes fictifs d'abord)

Rien ci-dessous n'est réalisable aujourd'hui : le portail cible n'est pas publié.

1. Ouvrir l'adresse officielle, vérifier le cadenas et le nom de domaine. Ne jamais ignorer une alerte de certificat.
2. Activer le compte avec la clé remise en privé ; choisir un mot de passe d'au moins 12 caractères.
3. Activer la double authentification, puis garder les codes de secours hors du téléphone.
4. Se déconnecter, se reconnecter avec un code, puis vérifier que seuls les modules du rôle s'affichent.
5. Essayer un code de secours une fois ; vérifier qu'il est refusé la seconde.
6. Sur iPhone (Safari) : connexion, menu, saisie du code, rotation de l'écran, retour après verrouillage,
   session expirée après 30 minutes, déconnexion. Noter le modèle et la version d'iOS.
7. Téléphone perdu : un second administrateur réinitialise l'accès ; les anciennes sessions doivent être refusées.

Arrêter et noter l'écart dès qu'une étape échoue.
