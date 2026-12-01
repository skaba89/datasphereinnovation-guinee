# Rapport de release DSIG REC

**Décision au 1er décembre 2026 : BLOCKED.** Aucun déploiement, aucune activation, aucune action de production.

Aucun score global n'est annoncé. La seule mesure recevable est celle du Release Gate sur le commit candidat
(`docs/RELEASE_GATE.md`) : nombre de contrôles PASS sur 18. La dernière exécution réelle, sur `ec4f77e5`, donnait 5/18 et
précède ce travail ; elle doit être refaite sur la tête finale de `main`.

## État par niveau

| Niveau | État |
|---|---|
| Développé | chaîne complète : admission, préparation, sauvegarde, restauration, autorisation, activation, validation, clôture, rollback, supervision |
| Testé | unités, navigateur, vrai Docker isolé (21 scénarios), candidat isolé (48 sondes métier) |
| Intégré | orchestrateur, révocation, restauration, gate et métier raccordés |
| Fusionné | voir `docs/FINAL_RELEASE_TRACKER.md` |
| Déployé | **non** |
| Validé en REC | **non** |

## Ce qui n'est pas prouvé

- Rien n'a été exécuté sur le VPS, avec les données, les clés, les images ou le B2 réels.
- Le labo transactionnel utilise des attestations synthétiques : il prouve qu'elles sont exigées, pas qu'elles sont vraies.
- L'antivirus est émulé dans la qualification isolée du candidat.
- Un GO n'a été obtenu que dans des tests unitaires.
- RPO et RTO réels non mesurés. Observation de 72 h non commencée.
- Contrôle `cms_read` : pages publiées et en-têtes, pas l'édition CMS (qualifiée par les workflows `cms-*`).

## Risques résiduels

| Risque | Traitement |
|---|---|
| Conteneur unique : interruption au remplacement | annoncée, 1 à 3 minutes à prévoir |
| Échec de rollback : REC arrêtée, données intactes | procédure manuelle, `docs/ROLLBACK_RUNBOOK.md` |
| Compromission root du VPS | hors périmètre de confiance ; clés privées hors VPS |
| `main` non protégée | règle GitHub à activer |
| Contact non sauvegardé, rétention manuelle | actions opérateur |
| Données synthétiques visibles dans les totaux financiers REC | préfixe `SYNTHETIC ACCEPTANCE` |

## Chemin vers l'activation REC

1. CI entièrement verte sur la tête de `main`. 2. Actions opérateur du tracker. 3. `docs/REC_CANDIDATE_ADMISSION.md`.
4. `docs/DEPLOYMENT_RUNBOOK.md` jusqu'au gate. 5. GO et accord explicite. 6. Activation, validation, 72 h d'observation.

La production fait l'objet d'une procédure et d'un accord séparés.
