# P02 — Suivi de qualification REC Business Suite 360

**État : NON ÉVALUÉ sur la candidate actuelle.** Aucune image, archive,
clé privée, signature, accès REC ou décision d'activation n'est présumé.
Les résultats historiques dans CAP 85 ne valent pas pour un nouveau SHA.

La seule autorité technique reste le [Release Gate REC](../../RELEASE_GATE.md)
et son programme `scripts/rec-release-gate.py`. Aucun nouveau gate, seuil,
exception, registre d'autorisation, preuve simulée ou contournement.

## Checklist opérateur — preuves à garder privées

| Ensemble de contrôles existant | Preuve à réunir, liée au SHA/image exacts |
| --- | --- |
| Commit et image, CI, unité, intégration, navigateur, sécurité, dépendances | API GitHub en direct, artefacts authentifiés, rapport exact de la candidate ; aucune preuve hors-ligne ne suffit |
| Transaction et rollback | Rapports officiels du workflow de qualification |
| Sauvegarde locale et distante | Archive et copie distante indépendantes, reçus et signatures officiels |
| Restauration et compatibilité | Restauration isolée, aller-retour image source/candidate sur l'archive, preuves signées |
| Validation métier | Parcours isolés de la candidate avec données fictives, signature métier |
| Autorisations | Registres, clés publiques et révocations vérifiés, clés privées hors ligne |
| Supervision et documentation | Rapport récent signé, documentation du commit évalué |

Les âges maximaux, formats, règles de calcul et exigences de confiance sont
ceux du gate, pas de cette checklist. L'évaluation est uniquement celle
de la section 5 du runbook officiel. Toute opération d'activation exige
l'approbation séparée et l'exécuteur officiel ; PROD hors périmètre.

## Vue de suivi expurgée, facultative

Sur le poste de confiance ayant produit le rapport officiel, après une
évaluation réelle distinctement autorisée :

```sh
python3 -B scripts/business-suite-rec-progress.py --report "$REPORT" --commit "$COMMIT" --image "$IMAGE"
```

Le programme réutilise les constantes, le hash canonique, le chargement borné
et la règle de décision du gate. Il ne lance pas celui-ci, ne crée aucune
attestation, ne renouvelle aucune preuve et ne vérifie pas les signatures.
Il liste seulement les statuts agrégés et les contrôles non PASS. Il refuse
un candidat différent, un total incohérent, une version inexacte, un rapport
modifié sans mise à jour de son empreinte ou une autorisation déclarée.
Il n'exporte ni les motifs bruts, ni faits, ni identités de l'image ou
du candidat. Le hash interne **n'est pas une authentification** : le
rapport officiel est non signé, un faux rapport rehashé reste possible.
N'utiliser cette vue que pour suivre un rapport produit sur un poste
maîtrisé. Toute décision doit repartir du gate réel.

Le code de sortie 0 signifie seulement que la lecture structurée est
réussie ; le code 2 signifie invérifiable. **Ne pas utiliser ce programme
dans une chaîne de déploiement.** Même si le rapport indique GO, toutes
les autorisations renvoyées restent false et la réévaluation requise.

## Tests

```sh
python3 -B -m unittest -v test_business_suite_rec_progress
```

Les rapports fictifs testent le format, la cohérence, la séparation entre
observation et décision et la redaction. Pas de preuve réelle de REC.

## Point du 2 janvier 2027

- Base du lot : `d4cde29f66886ba54c613c0305d109fb029b0dd2`, CI complète verte sur ce commit.
- Le gate officiel n'a pas été évalué sur ce commit : aucun GO, aucun chiffre à citer.
- Une fusion des lots P01 à P08 crée un nouveau commit : image, CI, admission,
  sauvegarde, restauration et signatures sont alors à refaire pour ce commit.
- Les contrôles `local_backup`, `remote_backup`, `independent_restore`,
  `authorization_readiness` et `supervision` demandent une séance avec l'opérateur
  et des clés hors serveur. Ils ne peuvent pas être produits par la CI.
