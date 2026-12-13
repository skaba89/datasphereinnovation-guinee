# Programme V321–V350 — pilotage

Relevé du 13 décembre 2026, 18 h 30 UTC. V321 à V341 sont fusionnées (#898 à #902) ; **rien n'est déployé**. L'application est figée au commit `ce0470b` pour la qualification REC : les fusions suivantes n'entrent pas dans ce candidat. Dépôt public : le détail des écarts d'exploitation et de sécurité non corrigés reste hors dépôt.

Statuts : `VERIFIED` prouvé, `MERGED` dans `main` (ne vaut pas qualification), `IN_PROGRESS`, `BLOCKED`, `NOT_STARTED`.

## Tableau

| Vague | Statut | Fait et prouvé | Reste ou blocage |
|---|---|---|---|
| V321 Réconciliation GitHub | VERIFIED | #880, #884, #887, #889, #890, #893, #894 fusionnées ; #879 obsolète (sa fusion redonne exactement l'arbre de `main`) | fermer #879 |
| V322 Anomalies A1 à A4 | MERGED | plafond documentaire réglable, alerte à 80 % | A2 atténuée seulement : 32 Mio au plus tant que les documents sont dans SQLite |
| V323 Pipeline | MERGED | A8 : l'opportunité existante est réutilisée ; pas de rattachement entre organisations différentes | — |
| V324 Devis et contrats | MERGED | A7 : acceptation ou refus seulement avec preuve, après transmission | A6 : filigrane lié aux mentions légales |
| V325 Missions | MERGED | A15 : l'auteur d'un CRA ne le valide pas | exception de l'administrateur seul à confirmer |
| V326 Notifications, agenda | MERGED | A10, A12, A14, A16 | recherche sans accents sur toutes les listes (PR V334) ; journal d'audit exclu |
| V327 Trésorerie | MERGED | A5 : trésorerie, reporting et consolidation concordants | — |
| V328 Corrections | MERGED | A11 : contre-écriture à deux personnes, missions et SaaS | pas de remboursement |
| V329 Abonnements | MERGED | A9 : suspension hors MRR et hors facturation | règle à confirmer, pas de prorata, aucun accès produit coupé |
| V330 Tarification | MERGED (#880) | grille versionnée, validation humaine | aucun tarif saisi ni approuvé |
| V331 Kora Finance | BLOCKED | côté DSIG : préparation, approbation, signature, rapprochement d'un accusé | Kora (`8b57026`) n'a pas d'import de créances ; aucun transfert réel |
| V332 Mobile Money | MERGED | import CSV, doublons, partiels, écarts, validation par un tiers | jamais essayé sur un vrai relevé ; aucun accès opérateur |
| V333 Portail client | MERGED | contrats, factures, documents publiés, isolation testée ; liste des accès et demande de changement par le support | création des comptes réservée à l'administrateur |
| V334 Support | MERGED | conversation, notes internes hors du portail, affectation, échéances, réouverture, avis du client | pièces jointes, durée de conservation des échanges ; délais 1/3/7/14 jours à valider |
| V335 Documents | MERGED, partiel | quotas global et par organisation | stockage objet, rétention, qualification antivirus |
| V336 CMS | MERGED | CMS privé utilisable : brouillon, revue, approbation, aperçu, publication locale, retour arrière | texte seul ; la mise en ligne reste une PR |
| V337 Site et acquisition | BLOCKED | 110 pages, formulaire testé | deux mentions légales, approbations |
| V338 Onze SaaS | IN_PROGRESS | dépôts, commits et CI relevés (`SAAS_CATALOG_EVIDENCE_MATRIX.md`) | parcours, captures, approbations |
| V339 Assistant commercial | MERGED (#898) | aide au tri, décision humaine, désactivée par défaut | testé avec une passerelle **simulée** |
| V340 AI Gateway | BLOCKED | client, quotas, disjoncteur testés en simulation | aucune instance en service : qualification réelle à faire |
| V341 Appels d'offres | MERGED | import PDF et citation de la page, lecture isolée après antivirus | PDF numérisés (OCR), essai sur de vrais dossiers |
| V342 Services communs | NOT_STARTED | — | dépend de V331 et V340 |
| V343 Performance | VERIFIED sur `ce0470b` | 50 utilisateurs simultanés ; WAL désactivé | p95 au niveau du seuil à 100 |
| V344 Cybersécurité | IN_PROGRESS | matrice des rôles sur toutes les routes, CSRF, isolation, limites par visiteur ; texte piégé sans effet sur les écrans privés (PR V334) | qualification antivirus, test d'intrusion |
| V345 Secrets | BLOCKED | rotation outillée, 31 scénarios isolés | nouvelle clé au coffre et fenêtre |
| V346 Restauration | BLOCKED | copies locale et B2 du 13 décembre vérifiées | restauration avec la vraie clé |
| V347 Supervision | IN_PROGRESS | alertes, retour arrière répétés en isolement | détail hors dépôt |
| V348 Juridique | BLOCKED | 15 champs sur 17 | `applicable_law`, `supervisory_authority` |
| V349 Candidat final | IN_PROGRESS | `ce0470b` figé et qualifié en isolement : données dans les deux sens, charge, image, recette 8/8 (`QUALIFICATION.md`) | preuves de V345 à V347 |
| V350 Release Gate | BLOCKED | évaluée sur `ce0470b` : 11/18 PASS, 0 FAIL, 7 MISSING | V345 à V348, signatures, observation de 72 h |

## Suite

1. Preuves manquantes de la Release Gate sur `ce0470b` : nouvelle clé, sauvegarde et restauration réelles, supervision, signatures.
2. Activation de la REC par transaction signée, puis 72 h d'observation.
3. Aucun nouveau lot métier avant cette étape ; un correctif indispensable impose un nouveau candidat et une nouvelle qualification.

## Décisions attendues

| Sujet | Décision | Proposition |
|---|---|---|
| Suspension SaaS | une période commencée pendant une suspension n'est pas facturée ; les frais de mise en service de la première période non plus | facturer malgré tout les frais de mise en service |
| Correction d'encaissement | datée du jour de validation | conserver |
| CRA | un administrateur réellement seul peut valider sa saisie, avec trace d'audit | conserver jusqu'au deuxième compte |
| Notifications | le commercial voit les rappels de devis et d'opportunités de toute l'équipe ; RH sans accès | conserver |
| Kora | développer ou non la réception des créances côté Kora | oui, avant toute annonce d'interconnexion |
| Documents | au-delà de 32 Mio : stockage objet ou sauvegardes plus grandes | stockage objet chiffré |
| CMS | trois personnes au moins, machine et garde de la clé MFA | — |
| Juridique, clé de sauvegarde, publication | voir `GO_NO_GO.md` | — |

## Risques

| Risque | Mesure |
|---|---|
| Retour à l'image précédente après une correction d'encaissement : les données restent, mais l'ancienne version ignore la correction | vérifier les corrections avant un retour arrière |
| `compose.yaml` ajoute trois variables vides : la configuration REC changera | suivre la procédure de transition de configuration |
| Tests Mobile Money, Kora et IA sur données simulées | ne pas présenter ces liaisons comme disponibles |
