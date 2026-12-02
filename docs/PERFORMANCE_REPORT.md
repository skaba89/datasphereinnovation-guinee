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
