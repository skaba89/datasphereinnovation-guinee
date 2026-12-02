# Suivi de finalisation DSIG

Au 1er décembre 2026. « Testé » signifie exécuté en isolation. Sur le VPS : lectures seules uniquement (section « Constats VPS »).
Statuts : TODO, IN_PROGRESS, TESTING, CI_PENDING, CI_FAILED, BLOCKED, MERGED, QUALIFIED, DEPLOYED, VERIFIED.

| Lot | Prio. | Objet | Dépend de | PR | Tête fusionnée | CI | Statut |
|---|---|---|---|---|---|---|---|
| 1 | P0 | Exécuteur Docker REC | 4, 5 | #724 | `22ef7d6` | 41/41 | MERGED |
| 2 | P0 | Rollback signé | 1, 4 | #724 | `22ef7d6` | 41/41 | MERGED |
| 3 | P0 | Orchestrateur transactionnel | 1, 2, 4, 5 | #724 | `22ef7d6` | 41/41 | MERGED |
| 4 | P0 | Autorités Ed25519, révocation | — | #722 | `8235e21` | 40/40 | MERGED |
| 5 | P0 | Restauration indépendante | — | #723 | `fa15682` | 40/40 | MERGED |
| 6 | P0 | Validation métier | — | #728 | `51bad13` | 41/41 | MERGED |
| 7 | P0 | Résilience sur vrai Docker | 1, 2, 3 | #724 | `22ef7d6` | 41/41 | MERGED |
| 8 | P0 | Release Gate, audit des dépendances | 4, 5, 6, 7 | #725 | `1f326f7` | 43/43 | MERGED |
| 9 | P1 | Optimisation CI | — | #731 | `3b43563` | 10/10 | MERGED |
| 10 | P1 | Supervision | 3 | #729 | `5a7967f` | 41/41 | MERGED |
| 11 | P0 | Admission du candidat (maillon absent découvert) | 5 | #727 | `ca8f646` | 43/43 | MERGED |
| 12 | P0 | Intégration 6/8, journaux, documentation | 6, 8, 10 | #730 | `fd11696` | 44/44 | MERGED |
| — | Séc. | Pillow 13 | — | #726 | `1051d51` | 40/40 | MERGED |

| 13 | P0 | Registre de répétition en service, versions de l'hôte dans le labo | 1, 4 | #733 | `ca3f52e` | 10/10 | MERGED |
| 14 | P0 | Blocages constatés sur l'hôte réel | 1, 8, 10 | #734 | `053b4f3` | verte | MERGED |
| 15 | P0 | Empreintes publiques des autorités REC (`deploy/rec-release-trust.json`) | 4 | #735 | `99c6183` | 4/4 workflows | MERGED, QUALIFIED |
| 16 | P0 | Rotation contrôlée de `DSIG_BACKUP_KEY` (outil, protocole) | — | #737 | — | — | CI_PENDING |
| 17 | Continu | Preuves de qualification `99c6183`, dossier GO/NO-GO | 15 | #736 | — | — | CI_PENDING |

## Qualification du candidat `99c6183` (lecture seule sur le VPS, 2 décembre 2026)

Preuves présentes dans `/etc/dsig-rec/evidence/99c618342634328c08c6a2af71c9015d2d2a9e44/`, relues et
recalculées ; aucune exécution nouvelle.

| Étape | Fichier | Résultat |
|---|---|---|
| Chargement de l'image | `image-load.json` | PASS |
| Preuve CI du commit exact | `ci-proof.json` | `ci.yml` exécution 46750789230, 5/5 jobs `success`, push sur `main` |
| Vérification de l'image | `image-verification.json` | PASS : contenu (725 fichiers), identité, référence immuable, révision, manifeste source |
| Qualification | `qualification-consolidated.json` + résultats bruts | `LOCAL_PASS`, 8/8 contrôles |
| Enregistrement | `releases/99c61834…/manifest.json` | `QUALIFIED_INACTIVE`, `sha256sum -c SHA256SUMS` OK |
| Release active | `releases/active.json` | inchangée : `a30df6c5` |

Détail des résultats bruts (image `sha256:11b2cde2…`, base de référence `a30df6c5`, archive `fb13564a…`) :

| Contrôle | Tables | Lignes | Intégrité, clés étrangères, health, ready | Sessions invalidées |
|---|---|---|---|---|
| Restauration avec l'image active (témoin) | 86 | 977 | PASS | oui |
| Restauration avec la candidate | 86 | 977 | PASS | oui |
| Retour vers l'image active | 86 | 977 | PASS | oui |
| Rollback métier | 85 | 114 | PASS | oui |

Écritures métier réelles sur données synthétiques : 2 demandes, 1 opportunité, 1 devis, 1 mission,
1 facture, 2 paiements ; 28/28 faits métier vrais. Suite unitaire dans l'image chargée : 2076 tests,
0 échec, 1 ignoré. Nettoyage vérifié indépendamment ; aucun conteneur, volume ou réseau temporaire
restant (seul `dsig-prod-candidate`, antérieur de 6 jours, subsiste).

Le rollback métier porte sur 85 tables et 114 lignes contre 86 et 977 ailleurs : par construction
(`rec_candidate_admission.py`, `qualify`), il rouvre avec l'image active la base synthétique neuve
écrite par la candidate sous une clé jetable, pas la base réelle ; le critère est
`rows >= lignes écrites` (114 ≥ 8). Ce contrôle prouve le retour arrière du schéma et des écritures de
la candidate, pas celui des données réelles, couvert par la restauration « retour vers l'image active ».

## Constats VPS (lecture seule, 1er décembre 2026, code `9e60f065`)

| Constat | Résultat |
|---|---|
| Préflight réel de la REC | 14/14 PASS |
| Registre, image active, volume non partagé, configuration candidate, HTTP | conformes |
| Inventaire des images et sémantique d'ID | PASS, `descriptor` : identique à la CI, pas de `image_store_semantics_mismatch` |
| Voisins | 32 conteneurs identiques à 130 s d'intervalle |
| Sauvegarde B2 du jour retéléchargée indépendamment | SHA-256 identique à l'archive locale, 1,8 s ; **non restaurée** (clés requises) |
| Supervision à blanc | hôte, sauvegardes, TLS et service PASS ; transaction UNKNOWN (répertoires non créés) ; unités non installées |
| Persistance | `requests.sqlite3` seule (documents compris) ; vitrine sans montage ; `dsig-contact-data` inexistant |
| Ancienne répétition | journal authentique, `AUTHORIZED`, jamais exécutée ; conservée |

## Preuves, critères et restes

| Lot | Preuves exécutées | Critère d'acceptation restant | Risque ou blocage |
|---|---|---|---|
| 1, 2, 3, 7 | 21 scénarios sur Docker 29.10.1 en CI : crash, timeout, rejeu, expiration, révocation, rollback réussi et bloqué ; voisins et volume inchangés | exécution sur la REC | attestations métier, restauration et gate synthétiques dans le labo |
| 4 | tests Linux et Windows, provisionnement réel en conteneur jetable | cérémonie réelle des clés | opérateur |
| 5 | 3 images réelles, aller-retour de version, perte de lignes refusée | téléchargement B2 réel, clés réelles, RPO/RTO réels | opérateur |
| 6, 12 | 48 sondes réelles dans le candidat isolé : 8/8 contrôles ; refus observés sans antivirus et sous limitation | même mesure en REC après activation | antivirus émulé en isolation |
| 8 | exécution réelle en lecture seule sur `e349f5a4` et son image CI : BLOCKED, 11/18, 0 FAIL, 7 MISSING ; mauvaise image (`ec4f77e5`) : NO-GO | GO avec preuves réelles | `deploy/rec-release-trust.json` absent tant que les clés n'existent pas |
| 10 | vrais serveurs TLS/HTTP locaux, `systemd-analyze verify` | systemd réel, envois réels, 72 h | dead-man sur le même hôte |
| 11 | load, verify, qualify, register sur vrai Docker ; 1899 tests dans l'image chargée | artefact et preuve GitHub réels | sémantique d'ID d'image si CI et VPS diffèrent |
| 9 | `main` `e349f5a4` : 4 exécutions, 10 jobs ; attente en file 2 à 3 s | — | chemin critique inchangé (`real-docker-transaction`, 860 s) |

## Défauts réels trouvés et corrigés

| Défaut | Correction |
|---|---|
| Aucun exécuteur : 50 modules `rec_*` sur 132 sans appelant | #724 |
| Aucun producteur des preuves ni de l'entrée de registre | #727 |
| Demande de prospect perdue (503) lors de premières connexions simultanées | #728, reproduit 5/40 avant, 0/60 après |
| Tables `sqliteX…` invisibles à la comparaison de restauration | #723 |
| `export-offsite.py` affichait PASS en ignorant des archives | #723 |
| Supervision tenant le verrou de déploiement | #729 |
| Pillow 12.3.0 vulnérable | #726 |
| Journaux recopiant du texte fourni par le client | lot 12 |
| Formats métier et gate incompatibles | lot 12 |
| Second registre de répétition vide qui aurait oublié une autorisation consommée | #733 |
| `prepare` refusait le pointeur indenté installé sur la REC ; le rollback ne savait restaurer que la forme canonique | lot 14 |
| Gate 18/18 impossible : la supervision refusait la transaction préparée qu'il exige, et lisait l'ancienne répétition | lot 14 |
| Runbook circulaire : GO exigé avant de pouvoir le produire | lot 14 |

## Changements d'exploitation effectués (2 décembre 2026, sur délégation du responsable)

| Changement | Avant | Après | Retour arrière |
|---|---|---|---|
| Protection de `main` : branche à jour avant fusion | `strict: false` | `strict: true`, 8 contrôles requis inchangés | `PATCH …/required_status_checks strict=false` |
| Alertes Dependabot | désactivées | activées ; 0 alerte ouverte au premier relevé | `DELETE …/vulnerability-alerts` |
| HSTS de `dsig-consulting.com` (proxy partagé, `sites/dsig-public.caddy` seul) | `max-age=86400` | `max-age=31536000`, sans `includeSubDomains` ni `preload` | `sites/dsig-public.caddy.bak-20261202-143608`, puis `./reload.sh` |

Le rechargement du proxy est passé par `./reload.sh` (validation Caddy, puis rechargement sans coupure).
Après coup : `dsig-consulting.com` 200 avec le nouvel en-tête ; REC, academy-guineenne.org, Kora et
rec-logistique répondent comme avant.

## Constats sur d'autres applications du VPS (non modifiées)

| Constat | Risque | Responsable |
|---|---|---|
| `rec-logistique.dsig-consulting.com` (Guinée Logistique) sans restriction d'IP, contrairement à `rec.` et `rec-geovision.` | recette accessible depuis Internet (307 constaté de l'extérieur) | projet Guinée Logistique |
| `rec-geovision.dsig-consulting.com` : enregistrement DNS absent (NXDOMAIN) | site injoignable ; Caddy retente l'obtention du certificat en boucle | projet GeoVision |
| Fichiers `sites/*.caddy` non suivis par le dépôt Git du proxy (9 fichiers `??`) | historique des changements du proxy incomplet | opérateur du proxy |

## Limite du registre REC découverte

Le registre n'accepte que des transitions où seule l'image change
(`rec_candidate_admission.candidate_config`, `rec_config_transition_review.review`). La rotation de
`DSIG_BACKUP_KEY` et l'ajout d'une politique de redémarrage n'ont donc pas de chemin officiel : il faut
concevoir une transition « configuration seule » avec les mêmes garanties avant de les appliquer.

## Actions opérateur

1. Installer la supervision (`docs/REC_SUPERVISION.md`) : identifiants Telegram, envoi réel constaté.
2. ~~Protéger `main` sur GitHub.~~ Constaté le 2 décembre 2026 : 8 contrôles requis (`regression`
   3.10 et 3.12, `docker-smoke`, `public-docker-smoke`, `browser-acceptance`, `qualification`,
   `pip-audit` 3.10 et 3.12), règles appliquées aux administrateurs, ni force push ni suppression.
   Reste à décider : `strict` (branche à jour avant fusion) est désactivé, ce qui laisse passer deux
   PR vertes séparément mais incompatibles ensemble ; alertes Dependabot désactivées (`pip-audit`
   en CI couvre les dépendances Python).
3. ~~Cérémonie des clés, puis PR relue ajoutant `deploy/rec-release-trust.json`.~~ Fait : #735.
3 bis. Rotation de `DSIG_BACKUP_KEY` (valeur exposée) selon `docs/BACKUP_KEY_ROTATION.md`, avant
   l'activation de `99c6183` : la clé est scellée dans chaque `compose.approved.json`.
4. Sauvegarde, export B2, retéléchargement et restauration avec les vraies clés.
5. Décider d'une rétention (aucune n'est automatisée ; 47 archives locales).
6. Accord explicite d'activation REC.
