# PROD READINESS 2026 — état de la campagne

Mesures du 12 décembre 2026 sur `main` `f592bdce6def87d3388a783f73ab22b66224051f`. **Aucun GO n'est accordé, aucune mise en service n'a eu lieu.** Le dépôt est public : le détail des constats de sécurité et d'exploitation non corrigés est remis au responsable hors dépôt.

| Document | Contenu |
|---|---|
| `AUDIT_G0.md` | état réel : versions, CI, REC, documents obsolètes |
| `QUALIFICATION.md` | image, vulnérabilités, données, charge, rollback, sauvegardes |
| `PROD-02_AUDIT_FONCTIONNEL.md` | 21 modules, décisions et anomalies |
| `GO_NO_GO.md` | dossiers D1 à D4, décisions attendues, commandes |
| `LOTS.md` | par lot : PR, commit, fichiers, tests, preuves, blocages, décision |
| `OBSERVATION_72H.md` | plan d'observation de la REC, non commencée |

## Suivi des lots

| Lot | Statut | Fait | Reste |
|---|---|---|---|
| PROD-01 CI et PR | CI_PASS | 4 workflows verts sur `main`, 0 alerte Dependabot | revue et fusion des PR ouvertes par le responsable |
| PROD-02 Fonctionnel | TESTED | 21 modules audités, 228 tests ciblés réussis | 4 anomalies élevées en correction |
| PROD-03 Docker | TESTED | image de la CI vérifiée, recette isolée 8/8, SBOM | candidat final après fusions |
| PROD-04 Juridique | BLOCKED | formulaire refusé à la construction : verrou vérifié en CI | `applicable_law`, `supervisory_authority` |
| PROD-05 Secrets | BLOCKED | rotation de `DSIG_BACKUP_KEY` outillée (#878, #885), 31/31 sur Docker isolé | nouvelle clé au coffre, accord, fenêtre |
| PROD-06 Sauvegardes | IN_PROGRESS | cycles local et B2 du jour réussis | restauration avec la vraie clé, RPO et RTO réels |
| PROD-07 Sécurité | TESTED | aucune faille critique trouvée ; correctifs proposés | points élevés et moyens à trancher |
| PROD-08 E2E | IN_PROGRESS | parcours B, C, D et G couverts en isolement | E et F sans appelant ; A bloqué par PROD-04 |
| PROD-09 Performance | TESTED | vitrine conforme à 250 ; application : 50 non fiable et **échec à 100** sur `f592bdc` ; avec #887, 50 conforme, 0 erreur à 250, mais 100 non fiable (p95 de 1,4 à 2,5 s pour un seuil de 2 s) | trouver la cause des pics à 100 (WAL essayé, non retenu), qualifier l'image finale |
| PROD-10 REC | BLOCKED | alertes reçues et acceptées | supervision à rétablir au vert (détail hors dépôt) ; 72 h non commencées |
| PROD-11 Rollback | TESTED | vitrine, schéma de données et 31 scénarios REC, en isolement | exécution réelle |
| PROD-12 Release Gate | BLOCKED | 11/18, 0 échec | 7 preuves signées |

## Matrice de maturité : 63/100, provisoire

| Domaine | Points | Justification |
|---|---:|---|
| Fonctionnalités métier | 11/20 | 17 modules conditionnels, 4 NO GO, 4 anomalies élevées |
| Sécurité et confidentialité | 11/15 | contrôles d'accès solides en test ; points à corriger avant ouverture |
| CI/CD et non-régression | 14/15 | tout est vert et obligatoire sur `main` |
| Sauvegardes et restauration | 8/15 | cycles quotidiens réussis ; aucune restauration réelle récente, clé à remplacer |
| Résilience et supervision | 4/10 | écarts d'exploitation à corriger (détail hors dépôt) |
| UX/UI et accessibilité | 8/10 | parcours navigateur verts ; corrections de contraste en attente de fusion |
| Performance | 3/5 | vitrine large ; application limitée à partir de 50 utilisateurs |
| Conformité juridique | 2/5 | 15 champs sur 17 |
| Préparation commerciale | 2/5 | vitrine prête techniquement, 0 fiche produit approuvée sur 11, formulaire fermé |

Ce score est un jugement argumenté, pas une mesure. Il ne vaut pas GO : un seul contrôle obligatoire manquant bloque une phase.
