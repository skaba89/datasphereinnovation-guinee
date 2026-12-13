# Qualification technique

# Candidat `ce0470b` — 13 décembre 2026 (V349)

Application figée au commit `ce0470bcb1e3ff93cb390d1be3859224e98b0d54`, image `sha256:c175e84838c7f0ffd71f133b9c751922542416b9d6673bf3fae4420ea0fb7bf7` construite par la CI (exécution 49141419366). Les fusions suivantes n'entrent pas dans ce candidat. Environnements jetables sur le VPS, sans accès réseau, données synthétiques. Rien n'a été activé ni déployé.

| Contrôle | Résultat |
|---|---|
| CI du commit exact | quatre workflows verts |
| Identité : empreinte de l'archive, image chargée, commit | identiques |
| Recette métier isolée (`rec-candidate-business.py`) | 8/8, antivirus émulé, **non signée** |
| Dépendances Python (pip-audit, CI) | 0 vulnérabilité connue |
| Paquets de l'image (Trivy) | 0 critique ; 47 élevées, **aucune corrigeable** à ce jour ; 5 moyennes sur `pip`, inutilisé en service |
| Secrets dans l'image | 0 trouvé |
| Release Gate, 18:21 UTC | **BLOCKED, 11/18 PASS, 0 FAIL, 7 MISSING** : `local_backup`, `remote_backup`, `independent_restore`, `data_compatibility`, `business_validation`, `authorization_readiness`, `supervision` |

**Données, mise à jour et retour arrière.** Bases produites par les tests serveur de chaque version, ouvertes tour à tour par les images exactes, avec une écriture à l'étape du milieu.

| Parcours | Bases | Lignes contrôlées | Perdues ou modifiées | Intégrité |
|---|---:|---:|---:|---|
| `a30df6c5` (REC) → candidat → `a30df6c5` | 49 | 1 023, dans 77 tables | 0 | `ok` partout |
| candidat → `a30df6c5` → candidat | 49 | 1 059, dans 80 tables | 0 | `ok` partout |

Aucun objet de la base n'est retiré ni redéfini ; les nouveautés sont des ajouts. Après un retour arrière, l'ancienne version ignore les corrections d'encaissement (voir `MASTER_PROGRAM.md`). Ce n'est pas une restauration de la vraie sauvegarde REC.

**Charge** (2 CPU, 512 Mo, 90 % lectures et 10 % écritures, 300 opportunités au départ, plus de 2 000 à la fin, une minute par palier).

| Utilisateurs | Essais | Req/s | Erreurs | p95 | p99 |
|---:|---:|---:|---:|---:|---:|
| 10 | 1 | 9,5 | 0 | 46 ms | 78 ms |
| 25 | 1 | 23,9 | 0 | 59 ms | 89 ms |
| 50 | 2 | 46 | 0 | 166 et 189 ms | 298 et 501 ms |
| 100 | 3 | 61 à 63 | 0, 0 et 0,03 % | 1 821, 1 872 et 2 000 ms | 3 108 à 3 615 ms |

Capacité retenue : **50 utilisateurs simultanés**. À 100, le p95 est au niveau du seuil de 2 s. Mémoire : 257 Mo. Arrêt brutal après la charge : prêt en 0,7 s, intégrité `ok`, aucune erreur serveur. 250 utilisateurs non testés, pour ménager l'hôte partagé.

**Constat mineur.** Une ligne de devis ou d'offre SaaS illisible, insérée hors de l'application, empêche l'affichage de toute la liste : le serveur coupe la réponse. L'interface refuse ce type de ligne et l'ancienne version se comporte de même. À corriger après ce candidat.

# Campagne du 12 décembre 2026 — commit `f592bdc`


Commit `f592bdc`. Environnements jetables sur le VPS, réseau interne, données synthétiques, puis nettoyage. Hôte partagé et chargé (moyenne de 10 à 15 sur 6 cœurs) : les temps sont pessimistes. Tout est à refaire sur le candidat final.

## Image applicative (PROD-03)

| Contrôle | Résultat |
|---|---|
| Identité : artefact CI, image chargée et commit | identiques |
| Utilisateur non root, code en lecture seule, sonde `ready` | conforme |
| Recette métier isolée, sans réseau (`rec-candidate-business.py`) | 8/8 contrôles, antivirus émulé, **non signée** |
| Dépendances Python (pip-audit, CI) | 0 vulnérabilité |
| Paquets système (Trivy) | 0 critique, 56 élevées ; 0 élevée corrigeable après la PR de mise à jour des images |
| Secrets dans l'image | 0 trouvé |
| SBOM CycloneDX | générés : 93 composants (application), 183 (vitrine) |

## Données (PROD-11)

Aller-retour `a30df6c5` → `f592bdc` → `a30df6c5` avec les images exactes : santé et `ready` à chaque étape, intégrité `ok`, 0 clé étrangère rompue, toutes les lignes préservées dans les deux sens. Ajout : table `credit_notes` et ses index. Rien de retiré ni redéfini. Volume synthétique très réduit : ce n'est pas une restauration réelle.

## Vitrine (PROD-11)

Répétition avec la logique de `deploy-public.sh` (projet et réseau isolés, porte d'approbation retirée de la copie d'essai) :

| Étape | Résultat |
|---|---|
| Image en service → candidate | saine en 13 s, 110 pages, CSP présente |
| Candidate volontairement défaillante | code 1, image précédente rétablie à l'identique |
| Candidate → image en service | saine, 96 pages |
| 110 pages et 125 liens internes | 0 erreur, un seul `h1` par page |
| Routes privées (9 essais) | 404 |

## Charge (PROD-09)

Seuils fixés avant les mesures. Utilisateur simulé : une requête, puis 0,5 à 1,5 s de pause.

**Vitrine** (0,5 CPU, 128 Mo). Seuil jusqu'à 100 : 0 erreur, p95 < 300 ms, p99 < 800 ms. **PASS.**

| Utilisateurs | Req/s | Erreurs | p50 | p95 | p99 |
|---:|---:|---:|---:|---:|---:|
| 10 | 9,9 | 0 | 3,5 ms | 11,7 ms | 62,5 ms |
| 25 | 25,2 | 0 | 2,3 ms | 6,5 ms | 11,1 ms |
| 50 | 49,9 | 0 | 2,5 ms | 7,6 ms | 13,6 ms |
| 100 | 99,2 | 0 | 3,3 ms | 17,3 ms | 39,7 ms |
| 250 | 247,1 | 0 | 4,4 ms | 36,6 ms | 85,1 ms |

CPU maximal relevé 16 %, mémoire 26 Mo.

**Application** (2 CPU, 512 Mo, 90 % lectures et 10 % écritures). Seuils : jusqu'à 50, erreurs < 0,1 % et p95 < 1 s ; à 100, erreurs < 1 % et p95 < 2 s. **PASS à 25, non fiable à 50, FAIL à 100.**

| Utilisateurs | Req/s | Erreurs | GET p50 | GET p95 | GET p99 |
|---:|---:|---:|---:|---:|---:|
| 10 | 10,0 | 0 % | 31 ms | 70 ms | 117 ms |
| 25 | 23,5 | 0 % | 37 ms | 148 ms | 243 ms |
| 50 | 41,2 | 0 % | 151 ms | 691 ms | 953 ms |
| 100 | 68,7 | **59,7 %** | 12 ms | 1 682 ms | 2 231 ms |

À 100, les connexions au-delà de 32 traitements simultanés sont coupées sans réponse ; le p50 ne reflète alors que ces coupures. Cause principale mesurée : 103 ordres de schéma réexécutés à chaque connexion. En essai, schéma exécuté une fois par processus : à 50, p95 de 157 ms ; à 100, 4,6 % d'erreurs, seuil toujours non atteint. Après la charge : intégrité `ok`, aucun redémarrage, 185 Mo au plus.

Le test utilise un jeton d'administration : coût de connexion, de MFA et taille réelle des données non mesurés. 250 utilisateurs sur l'application : non tenté sur l'image d'origine.

**Répétition à 12:40 UTC**, même image, même protocole : à 50, **2,23 % d'erreurs** et p95 GET de 1 378 ms. Le premier PASS à 50 n'est donc pas reproductible.

**Correctif proposé** (#887, `d974ea8` : `server.py` de ce commit monté sur la même image ; l'image définitive reste à qualifier) :

| Utilisateurs | Req/s | Erreurs | p50 | p95 | p99 | Seuil |
|---:|---:|---:|---:|---:|---:|---|
| 10 | 9,9 | 0 | 18 ms | 40 ms | 57 ms | PASS |
| 25 | 24,2 | 0 | 25 ms | 88 ms | 155 ms | PASS |
| 50 | 46,5 | 0 | 38 ms | 224 ms | 527 ms | PASS |
| 100 | 53,9 | 0 | 647 ms | **2 534 ms** | 3 652 ms | **FAIL** (p95 ≥ 2 s) |
| 250 | 62,4 | 0 | 2 925 ms | 5 771 ms | 7 532 ms | hors seuil défini, aucune coupure ni 503 |

Intégrité `ok`, aucun redémarrage. 
**Cause du plafond** (12:50 UTC, 100 utilisateurs, 0 erreur partout) : chaque accès privé écrit un événement d'audit, validé sur disque un par un.

| Variante de `d974ea8` | Req/s | p95 | p99 |
|---|---:|---:|---:|
| Journal actuel, deux essais | 70 à 72 | 1 564 et 1 422 ms | 2 730 et 2 360 ms |
| Journal WAL, deux essais | 89 | 407 et 533 ms | 907 et 1 220 ms |

**Ce gain n'a pas été confirmé.** Essais suivants sur l'implémentation proposée (#894, `737ea53`, `synchronous=FULL` dans les deux modes), 18:05 à 18:25 UTC, seuil d'erreurs de 1 % et p95 de 2 s à 100 :

| Mode | Essais à 100 | Erreurs (503) | p95 | p95 à 50 |
|---|---:|---|---|---|
| WAL | 4 | 3,1 %, 2,4 %, 0 %, 6,9 % | 2 163, 1 445, 1 181, 1 269 ms | 49 à 66 ms |
| Journal actuel | 3 | 0 % | 1 450, 1 525, 1 187 ms | 117 à 223 ms |

- WAL accélère nettement jusqu'à 50 utilisateurs. À 100, il échoue trois fois sur quatre.
- Le journal actuel avec #887 tient le seuil dans ces trois essais ; il l'avait manqué une fois auparavant (2 534 ms).
- Écarts importants entre essais identiques : hôte partagé, et cause des pics non établie. Le réglage de durabilité n'explique pas l'écart avec les premiers essais.
- Arrêt brutal après la charge : intégrité `ok`, aucune ligne perdue, dans les deux modes.

Recommandation : ne pas activer WAL. Capacité à retenir aujourd'hui : **50 utilisateurs simultanés**, avec #887.

## Répétition sur l'ensemble des PR de stabilisation

17:34 UTC, image construite localement depuis `main` `6a45e82` avec #877, #882, #885, #886, #887, #889, #890 et #892. Ce n'est pas un candidat : il servira à prévoir le résultat des fusions.

| Utilisateurs | Req/s | Erreurs | p50 | p95 | p99 |
|---:|---:|---:|---:|---:|---:|
| 50 | 47,8 | 0 | 27 ms | 111 ms | 213 ms |
| 100 | 71,5 | 0 | 211 ms | 1 441 ms | 2 327 ms |
| 250 | 74,3 | 0 | 2 208 ms | 4 529 ms | 6 001 ms |

- Limite de connexion : un visiteur qui falsifie son adresse est bloqué après 10 essais ; un autre visiteur n'est pas bloqué.
- Arrêt brutal du conteneur après la charge : service prêt en 1 s, intégrité `ok`.

## Sauvegardes (PROD-06)

| Contrôle | Résultat |
|---|---|
| Sauvegarde REC locale du 12 décembre, 02:15 UTC | réussie et vérifiée par le service |
| Export B2 et audit quotidien | réussis |
| Sauvegarde de préproduction, 01:15 UTC | réussie |
| Restauration indépendante avec la vraie clé, RPO et RTO réels | **non exécutés** : clés détenues par le responsable |

Fréquence quotidienne : perte possible jusqu'à 24 h environ.

## Rotation de clé et transaction REC

31/31 scénarios sur Docker réel isolé, dont 10 pour le changement de clé, 0 effet sur les voisins et le volume. Attestations synthétiques. Jamais exécuté sur la REC.

## Release Gate

`rec-release-gate.py evaluate`, 12 décembre 12:16 UTC, `f592bdc` et son image : **BLOCKED, 11/18 PASS, 0 FAIL, 7 MISSING** (`local_backup`, `remote_backup`, `independent_restore`, `data_compatibility`, `business_validation`, `authorization_readiness`, `supervision`).

## Parcours E2E (PROD-08)

| Parcours | Couverture | État |
|---|---|---|
| A. Formulaire → CRM → opportunité | tests de formulaire, transfert chiffré et conversion | BLOCKED : formulaire public verrouillé |
| B. Devis → contrat → mission → facture → règlement | recette isolée sur l'image exacte | TESTED |
| C. Portail client | recette isolée, isolation entre clients | TESTED ; documents et réponses de support incomplets |
| D. Abonnement → renouvellement → encaissement | tests serveur et navigateur | TESTED ; anomalies A5 et A9 |
| E. Export Kora Finance | module testé, aucun appelant | NO_GO |
| F. CMS → publication | tests CMS, aucun lanceur | NO_GO |
| G. Incident → alerte → rétablissement | tests, et alertes réelles acceptées | TESTED |
