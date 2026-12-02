# Rapport de release DSIG REC

**Décision au 1er décembre 2026 : BLOCKED.** Aucun déploiement, aucune activation, aucune action de production.

Aucun score global n'est annoncé. La seule mesure recevable est celle du Release Gate sur le commit candidat
(`docs/RELEASE_GATE.md`) : nombre de contrôles PASS sur 18. Dernière exécution réelle
le 1er décembre 2026 sur `9e60f065`, image `sha256:9432ad94…` : **11/18 PASS, 0 FAIL, 7 MISSING** (code 2), avant ce travail 5/18 sur `ec4f77e5`.

- Exécution précédente, même résultat : `e349f5a466fd87249cb96e2456ca523771c09344` (10/10 jobs verts sur `main`)
- Image CI : `sha256:6ddf26608efc1a87b2a46f4879d18de8ce02f2b6a589b236ee4cc87ae238170e` (artefact de l'exécution 46588382276, rechargé et vérifié localement)
- PASS : commit, image, CI requise, tests unitaires, intégration, navigateur, sécurité, dépendances, transaction
  (21 scénarios), rollback, documentation
- MISSING : sauvegarde locale, sauvegarde distante, restauration indépendante, compatibilité des données, validation
  métier signée, autorisations, supervision. Toutes exigent les clés ou l'hôte réels.
- Recette métier de cette image exacte : 8/8 contrôles PASS, isolée, données synthétiques, antivirus émulé. Non signée,
  donc non comptée.

Ce candidat ne peut pas obtenir GO tel quel : les empreintes publiques sont lues dans le commit évalué. La PR ajoutant
`deploy/rec-release-trust.json` produira un nouveau commit et une nouvelle image, sur lesquels tout est à réévaluer.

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

- Sur le VPS, seules des lectures ont eu lieu (`docs/FINAL_RELEASE_TRACKER.md`) : aucune restauration, aucune clé, aucune admission.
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
| `main` protégée sans exigence de branche à jour (`strict` désactivé) | à activer si les PR parallèles se multiplient |
| `DSIG_BACKUP_KEY` exposée, scellée dans chaque `compose.approved.json` | rotation avant activation, `docs/BACKUP_KEY_ROTATION.md` |
| REC sans politique de redémarrage | arrêtée après un redémarrage du VPS, décision opérateur |
| Rétention manuelle | action opérateur |
| Ancien moniteur de dérive lié à `a30df6c5` | alertes attendues, `docs/DEPLOYMENT_RUNBOOK.md` §8 |
| Données synthétiques visibles dans les totaux financiers REC | préfixe `SYNTHETIC ACCEPTANCE` |

## Chemin vers l'activation REC

1. CI entièrement verte sur la tête de `main`. 2. Actions opérateur du tracker. 3. `docs/REC_CANDIDATE_ADMISSION.md`.
4. `docs/DEPLOYMENT_RUNBOOK.md` jusqu'au gate. 5. GO et accord explicite. 6. Activation, validation, 72 h d'observation.

La production fait l'objet d'une procédure et d'un accord séparés.
