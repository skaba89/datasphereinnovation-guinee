# Pilotage du portefeuille DSIG (V371)

Tableau centralisé de tous les produits du catalogue. Le générer avec :

```
node scripts/build-portfolio-dashboard.mjs pilotage.html
```

Ce tableau est interne : il ne fait jamais partie de l'export public.

## Sources
- **`scripts/portfolio-governance.mjs` :** état vérifié de chaque produit (disponibilité, maturité fonctionnelle et technique, sécurité, captures, préparation commerciale), avec le constat, la date de vérification et le score.
- **`scripts/product-approvals.mjs` :** statut, approbateur et historique des validations (workflow V368).

Le détail des constats de sécurité reste dans le dossier privé de qualification, puisque le dépôt est public. Ici, la sécurité n'apparaît que sous la forme « validée » ou « non validée ».

## Règles vérifiées par `scripts/test-portfolio-governance.mjs`
- **Couverture :** tous les produits du catalogue figurent dans le tableau, une seule fois chacun.
- **Score :** il suit la règle (rempli + ½ partiel) / 6, arrondie.
- **Décision « GO publication » :** elle exige que les six critères soient remplis **et** une approbation enregistrée par un responsable habilité. Sinon, la décision est « NO-GO ».
- **Approbateur :** l'approbateur affiché est toujours celui du registre de publication. Il n'est jamais saisi à la main.

## Relevé du 15 décembre 2026
Les 11 produits sont « NO-GO publication ». Leurs scores vont de 8 à 33 sur 100.

Quatre instances sont joignables : MineFleet 360, Académie Guinéenne, Kora Finance et CodeRoute Guinée. Ce sont les quatre produits à 33/100.

Il manque, pour tous les produits :
- un parcours fonctionnel consigné ;
- une validation de sécurité ;
- des captures des écrans métier ;
- un statut commercial validé.

FretSignal et DossierGO sont « En développement » et maintenus au référentiel interne.
