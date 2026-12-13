# Audit initial G0 — 12 décembre 2026

## Versions

| Élément | Version | Constat |
|---|---|---|
| `main` | `f592bdc` | `ci.yml`, `cms.yml`, `dependency-audit.yml`, `rec-transaction.yml` réussis sur ce commit |
| Image applicative CI | `sha256:df6e124c331b9e1f30a3b4a9dd6e7f68a3ac0a3bf6c71cfb48821fffa57e79ad` | artefact supprimé par GitHub le 19 décembre 2026 |
| Vitrine en ligne | `e9cfe4a7` (23 novembre) | 96 pages, sans CSP ni Permissions-Policy ; `main` en publie 110, avec CSP |
| REC en service | `a30df6c5` | saine ; plusieurs centaines de fusions de retard |
| PROD métier | aucune | `server.py` refuse le mode PROD, par conception |

## PR #867 à #876

Toutes fusionnées, ainsi que #878 et #881. `main` exige huit contrôles et une branche à jour. #876 : CI et navigateur verts ; aucune fiche produit n'est approuvée, donc aucune n'est publiée.

## Exploitation

Quatre écarts bloquent la qualification REC : supervision à rétablir, espace disque, reprise après redémarrage de l'hôte, dernière transaction à clôturer. Détail et remèdes remis au responsable hors dépôt.

## Documents devenus historiques

| Document | Partie dépassée |
|---|---|
| `GO_NO_GO_REC.md` | candidat `99c6183` ; la transition « configuration seule » existe désormais (#878, #885) |
| `FINAL_RELEASE_TRACKER.md`, `FINAL_RELEASE_REPORT.md` | candidats et mesures du 1er et 2 décembre |
| `PUBLIC_SITE_RELEASE_READINESS.md` | 17 champs manquants : il en reste 2 ; nombre de pages |
| `PERFORMANCE_REPORT.md` | « charge non mesurée » : voir `QUALIFICATION.md` |

Leurs résultats PASS ne valent ni pour `f592bdc`, ni pour un commit suivant.
