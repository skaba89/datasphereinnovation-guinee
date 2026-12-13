# Rapport de performance DSIG

Mesures du 2 décembre 2026, lecture seule, requêtes séquentielles (aucun test de charge sur l'hôte
partagé). VPS : 6 vCPU, 11,4 Go de RAM, charge moyenne 1,5 à 2,2 au moment de la mesure.

## Latence

Depuis le VPS (20 requêtes par cible) :

| Cible | p50 | p95 | Max | Taille |
|---|---|---|---|---|
| REC `/api/health` (boucle locale, port 8300) | 2,4 ms | 2,7 ms | 2,8 ms | 33 o |
| REC `/api/ready` (boucle locale) | 6,2 ms | 9,5 ms | 10,4 ms | 19 o |
| Public `/`, gzip | 33,6 ms | 43,3 ms | 50,8 ms | 7,9 Ko |
| Public `/`, sans compression | 57,8 ms | 155,1 ms | 176,7 ms | 29 Ko |
| Public `/en.html`, sans compression | 35,7 ms | 81,1 ms | 112,8 ms | 27,9 Ko |

Depuis un poste client en France (15 requêtes, gzip) : p50 50 ms, p95 71 ms ; TCP 15 ms, TLS 41 ms,
premier octet 54 ms.

## Poids de la page d'accueil publique (gzip)

| Ressource | Octets |
|---|---|
| HTML | 7 952 |
| Feuille de style unique `public-<sha>.css` | 12 113 |
| `icons.js` + `public-menu.js` (différés) | 2 080 |
| SVG (maquette, logo) | 1 693 |
| Police Open Sans Regular (une des quatre) | 28 068 |

Chemin critique hors polices : environ 24 Ko compressés. `hero-image.webp` (169 Ko) n'est référencée
que comme image de partage (`og:image`), pas chargée par la page.

## Constats et suites

| Constat | Suite |
|---|---|
| Bundle CSS versionné servi sans `Cache-Control` | corrigé dans le dépôt (#741), effectif à la prochaine publication |
| Site public en production sur `e9cfe4a7` | `docs/PUBLIC_SITE_RELEASE_READINESS.md` |
| `Strict-Transport-Security` à 1 jour sur le proxy partagé | décision opérateur |

## Non mesuré

- Charge et concurrence (aucun test de charge sur l'hôte partagé ; à faire sur une copie isolée).
- Métriques navigateur (LCP, CLS, INP) et mesures d'utilisateurs réels.
- Temps de réponse des API métier authentifiées en REC sous données réelles.
- RPO et RTO réels de la sauvegarde et de la restauration (`docs/BACKUP_KEY_ROTATION.md`,
  `docs/GO_NO_GO_REC.md`).

## Option : journal WAL de SQLite (désactivée par défaut)

**Activation déconseillée en l'état.** Mesures du 12 décembre 2026 (commit 737ea53, `synchronous=FULL`) :

| Utilisateurs | WAL | Journal par défaut |
|---|---|---|
| 50 | p95 49 à 66 ms, 0 erreur | p95 117 à 223 ms, 0 erreur |
| 100 | p95 1 181 à 2 163 ms, 0 à 6,9 % de 503 | p95 1 187 à 1 525 ms, 0 erreur |
| 250 | environ 70 à 77 % de 503 | p95 3,9 s, 0 erreur |

Chaque accès authentifié écrit une ligne d'audit ; avec le journal par défaut, cette écriture bloque les lecteurs.
Avec `DSIG_SQLITE_WAL=1`, un lecteur n'attend plus une écriture, mais les écritures s'attendent toujours entre elles. `synchronous=FULL` est conservé dans les deux modes.

- **Activer** : sauvegarde vérifiée, variable à `1`, redémarrage. Le mode est inscrit dans la base au démarrage et
  l'événement `journal_mode` (`wanted`, `current`) confirme le résultat.
- **Revenir** : retirer la variable et redémarrer. Le journal est replié dans le fichier unique. Si un autre processus
  tient la base, le mode reste `wal` sans risque pour les données : `current` le signale, arrêter ce processus et redémarrer.
- **Avant un retour à une image sans cette option** : revenir d'abord à `delete`, sinon la base reste en WAL.
- **Ne jamais copier ni remplacer seulement `requests.sqlite3`** : `-wal` peut contenir des écritures confirmées, et un
  ancien `-wal` ne doit pas rester à côté d'une base remplacée. Passer par `--backup` ou `--backup-encrypted`, dont les
  copies sont toujours un fichier unique.

Les fichiers Compose ne transmettent pas cette variable : l'activation reste une décision opérateur distincte.
