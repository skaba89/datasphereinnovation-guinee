# Runbook de rollback REC

Rollback **d'image uniquement**. Le volume `dsig-rec_dsig-data` n'est jamais restauré, recréé ni supprimé.
`tx` et `E` sont définis dans `docs/DEPLOYMENT_RUNBOOK.md`, section 3.

## 1. Constater

```bash
tx status
```

| `journal_state` | Commande |
|---|---|
| `ACTIVATING` ou `VERIFYING` | `tx request-rollback RAISON` |
| `ROLLBACK_REQUIRED` | étape 2 |
| `MANUAL_REQUIRED` | section 4 |
| `COMMITTED` | plus de rollback dans cette transaction : nouvelle transaction vers la release précédente |

Raisons : `readiness_failed`, `runtime_failed`, `replacement_timeout`, `business_validation_failed`,
`protected_inventory_changed`, `pointer_ambiguous`, `configuration_ambiguous` (les trois dernières mènent à `MANUAL_REQUIRED`).

## 2. Autoriser et exécuter

```bash
tx rollback-bindings           # signer hors ligne : --type rollback -> $E/rollback.json
tx rollback $E/rollback.json   # une seule tentative par transaction
```

Déroulement contrôlé : identité du conteneur défaillant ; arrêt par identifiant complet (écritures stoppées) ; vérification
que rien d'autre n'utilise le volume ; démarrage de l'**image source** sur une copie en mémoire des données (volume en
lecture seule) ; aucune ligne durable perdue ; configuration ; remplacement ; health et ready ; ressources protégées ; pointeur.

Tout écart donne `MANUAL_REQUIRED`. Le conteneur reste alors arrêté : **interruption de service**, données intactes.

## 3. Clore

Rapport métier réel sur la release source (valeurs affichées par `rollback`), signé `--type business` :

```bash
tx close-rollback $E/business-rollback.json
tx archive        # conserve journaux, marqueurs et preuves de l'incident
```

## 4. Intervention manuelle

Aucune commande automatique. Ne rien supprimer.

1. Conserver : `docker inspect dsig-rec-dsig-1`, `docker logs dsig-rec-dsig-1`, copie de `/var/lib/dsig-rec-transaction`
   (en root, 0700 ; `inspect` contient des secrets, ne pas le diffuser).
2. Établir laquelle des releases est cohérente avec : conteneur, `/etc/dsig-rec/compose.rec.approved.json`, `active.json`.
3. Décider à deux personnes. Une restauration de base est une décision métier distincte, jamais un geste de rollback.
4. `tx archive` n'est accepté que si conteneur, configuration et pointeur concordent et que le préflight passe.

`tx manual` déclare explicitement une transaction interrompue comme relevant de cette section.
