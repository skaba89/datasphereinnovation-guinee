# Dossier GO/NO-GO — activation REC du candidat `99c6183`

**Décision proposée au 2 décembre 2026 : NO-GO en l'état (BLOCKED).** Aucune activation n'a été faite ni
préparée sur l'hôte. Ce dossier n'est ni un GO, ni un permis opérationnel, ni une autorisation PROD.

| Élément | Valeur |
|---|---|
| Commit | `99c618342634328c08c6a2af71c9015d2d2a9e44` (tête de `main`, merge de #735) |
| Image | `sha256:11b2cde2104e84b3c30909690bd8a3f17015210646dcf48697bda5db603ea077`, `dsig-rec-suite:99c61834…` |
| Statut registre | `QUALIFIED_INACTIVE` |
| Release active | `a30df6c5443b690600f0d71c71b3a090921e9795` |
| CI de `main` sur ce commit | `ci.yml`, `cms.yml`, `dependency-audit.yml`, `rec-transaction.yml` : success |

## 1. Ce qui est prouvé

Détail et chiffres : `docs/FINAL_RELEASE_TRACKER.md`, section « Qualification du candidat `99c6183` ».

| Exigence | Preuve | État |
|---|---|---|
| Intégrité de l'image, commit = image | `image-load.json`, `image-verification.json` | PASS |
| CI du commit exact | `ci-proof.json` (5/5 jobs) | PASS |
| Manifeste du candidat | `sha256sum -c SHA256SUMS` sur l'hôte | OK |
| Restauration par la candidate et par l'active, compatibilité SQLite, intégrité référentielle | résultats bruts : 86 tables, 977 lignes, 0 violation | PASS |
| Démarrage et disponibilité | health et ready sur les trois restaurations | PASS |
| Écritures métier réelles sur données synthétiques, rollback métier | 8 écritures, 28/28 faits | PASS |
| Non-régression | 2076 tests dans l'image, 0 échec | PASS |
| Nettoyage | vérifié indépendamment, inventaire de conteneurs inchangé | PASS |

## 2. Configuration cible (lue, non appliquée)

| Point | Active | Candidate |
|---|---|---|
| Projet, volume | `dsig-rec`, `dsig-rec_dsig-data` | identiques |
| Port | `127.0.0.1:8300 → 8080` | identique |
| Réseaux | `dsig-rec_default`, `edge` (externe, Caddy) | identiques |
| Système de fichiers | lecture seule, ClamAV monté en lecture seule | identique |
| Politique de redémarrage | **aucune** | **aucune** |
| Protection Caddy | `rec.dsig-consulting.com` répond 403 sans autorisation (constaté depuis le VPS et l'extérieur) | inchangée |

La seule différence est l'image. La politique de redémarrage absente signifie qu'après un redémarrage du
VPS la REC reste arrêtée. L'ajouter est un changement de configuration : même limite que la rotation
de clé (le registre n'accepte que le changement d'image).

## 3. Ce qui bloque le GO

Le Release Gate (`docs/RELEASE_GATE.md`) exige 18/18. Dernière mesure documentée : 11/18, 0 FAIL, 7 MISSING.
Les 7 preuves manquantes sont signées et périssables ; elles exigent les clés privées des autorités,
détenues hors VPS :

| Contrôle | Âge max. | Action |
|---|---|---|
| `local_backup`, `remote_backup` | 24 h | sauvegarde du jour + export B2, preuve signée |
| `independent_restore`, `data_compatibility` | 24 h | `scripts/qualify-rec-restore.py` sur l'archive retéléchargée |
| `business_validation` | 7 jours | recette signée par l'autorité métier |
| `authorization_readiness` | 24 h | signée par l'autorité opérationnelle |
| `supervision` | 1 h | supervision installée (`docs/REC_SUPERVISION.md`) et signée |

Bloquant supplémentaire : la valeur actuelle de `DSIG_BACKUP_KEY` est exposée et inscrite dans chaque
`compose.approved.json`, y compris celui du candidat. Faire la rotation **avant** de produire les
preuves de sauvegarde, sinon elles seraient à refaire (`docs/BACKUP_KEY_ROTATION.md`).

## 4. Ordre proposé

1. Rotation de `DSIG_BACKUP_KEY` (§5 du protocole). Prérequis : une transition « configuration
   seule » dans le registre, qui n'existe pas (seul le changement d'image est accepté). À défaut,
   décision explicite d'activer avec la clé actuelle et de faire la rotation ensuite.
2. Sauvegarde, export B2, retéléchargement, restauration indépendante avec la nouvelle clé.
3. Supervision installée et active.
4. Preuves signées, Release Gate sur `99c6183` : attendu `GO`, code 0, 18/18.
5. Accord explicite écrit du responsable, fenêtre annoncée (1 à 3 minutes d'interruption).
6. Activation par le chemin officiel (`docs/DEPLOYMENT_RUNBOOK.md`), validation, observation 72 h.

## 5. Rollback

Officiel : `docs/ROLLBACK_RUNBOOK.md` — retour signé à `a30df6c5` (son image et sa configuration sont
présentes dans le registre). Les données restent dans `dsig-rec_dsig-data` ; la restauration
« retour vers l'image active » prouve que `a30df6c5` relit une base écrite par la candidate.
Après rotation, un rollback vers `a30df6c5` doit utiliser sa configuration **réenregistrée** avec la
nouvelle clé, faute de quoi les sauvegardes suivantes repasseraient sous la clé exposée.

## 6. Signatures

| Rôle | Décision | Date |
|---|---|---|
| Responsable technique | | |
| Autorité opérationnelle | | |
| Autorité métier | | |
