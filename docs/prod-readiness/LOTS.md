# Registre des lots PROD-01 à PROD-12

État au 12 décembre 2026, 17:40 UTC. `main` : `6a45e82`, quatre workflows verts. Responsable des décisions : le responsable DSIG. Exécution : sessions Claude « readiness » (R) et « programme V271–V320 » (P).

| Lot | Exécution | Branche, PR, commit testé | Fichiers | Tests et résultat | Preuve | Blocage ou dépendance | Risque résiduel | Décision |
|---|---|---|---|---|---|---|---|---|
| 01 CI et PR | R, P | `main` `6a45e82` | — | CI, CMS, audit, transaction REC : verts | GitHub Actions | #877 en conflit avec #879, #880, #883 ; #884 avec `main` | chaque fusion impose une resynchronisation | CI_PASS |
| 02 Fonctionnel | P | #888 et #891 fusionnées, #884 | `own_activity.py`, `crm.py`, `client_portal.py` | 228 tests ciblés d'audit réussis | `PROD-02_AUDIT_FONCTIONNEL.md` | plafond et conservation du coffre documentaire à décider | 4 modules NO GO | TESTED |
| 03 Docker | R | `feature/prod-readiness-image-updates`, #890, `9ba7e94` | `Dockerfile`, `.contact`, `.public` | analyse Trivy avant et après, tests associés | `QUALIFICATION.md` | candidat final après fusions | failles sans correctif amont | CI_PASS |
| 04 Juridique | responsable, juriste | aucune | `scripts/legal-content.mjs` inchangé | 15 champs sur 17 ; verrou actif | `docs/LEGAL_FIELDS_TO_VALIDATE.md` | avis juridique écrit | publication impossible sans décision | BLOCKED |
| 05 Secrets | R | #885, `bc2d081` | `rec_key_rotation*.py`, `rec_key_generation.py` | 31/31 sur Docker isolé, 29 tests dédiés | `docs/BACKUP_KEY_ROTATION.md` | nouvelle clé au coffre, accord, fenêtre | clé actuelle à remplacer avant activation | BLOCKED |
| 06 Sauvegardes | R | aucune | — | cycles local et B2 du 12 décembre réussis | `QUALIFICATION.md` | détenteur des clés | restauration réelle non prouvée | IN_PROGRESS |
| 07 Sécurité | R | `feature/prod-readiness-client-address`, #886, `7cde6c2` | `accounts.py`, `authentication.py`, `server.py` | 126 tests existants, sondes d'accès, CSRF et SQL sans contournement ; limite par visiteur vérifiée sur image | rapport remis hors dépôt | constats moyens à trancher | antivirus réel et XSS en navigateur non testés | CI_PASS |
| 08 E2E | R, P | `main` | — | recette isolée 8/8, parcours navigateur de la CI | `QUALIFICATION.md` | A : juridique ; E et F : sans appelant | données fictives seulement | IN_PROGRESS |
| 09 Performance | R, P | #887, `d974ea8` | `server.py` | 0 erreur à 250 ; p95 à 100 de 1,4 à 2,5 s pour un seuil de 2 s | `QUALIFICATION.md` | cause des pics à 100 à trouver ; WAL (#893, #894) essayé, non retenu | latence instable à 100 sur hôte partagé | TESTED |
| 10 REC | R | `feature/prod-readiness-reference-absence`, #892, `930775e` | `rec_live_preflight.py` | 113 tests REC ; lecture sur Docker réel ; CI 10/10 | `docs/REC_SUPERVISION.md` | fusion puis réinstallation par l'opérateur | 72 h non commencées | BLOCKED |
| 11 Rollback | R | aucune | — | vitrine, schéma dans les deux sens, arrêt brutal, 31 scénarios | `QUALIFICATION.md` | fenêtre REC | jamais exécuté sur la REC | TESTED |
| 12 Release Gate | R | `f592bdc` | — | 11/18 PASS, 0 FAIL, 7 MISSING | `QUALIFICATION.md` | lots 05, 06 et 10, signatures hors VPS | à refaire sur le commit gelé | BLOCKED |

## Recherche de secrets

Historique Git public complet (1 839 commits, Gitleaks, valeurs masquées) : 3 signalements, **aucun secret réel** (un en-tête de format dans le code, deux valeurs de test). Aucun secret ni variable enregistré dans GitHub Actions. Détection et blocage à l'envoi actifs sur GitHub. Ce contrôle ne couvre ni les conversations ni les terminaux.
