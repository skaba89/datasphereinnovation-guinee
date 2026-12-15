# Workflow de publication du catalogue (V368)

Politique décidée par le propriétaire le 15 décembre 2026, appliquée à **tout** le portefeuille DSIG.
Source unique : `scripts/product-approvals.mjs`. Rapport à jour : `node scripts/product-approvals.mjs`.

## Règle
Une fiche produit n'apparaît sur le site public que si **tous** les critères obligatoires sont remplis :

| Critère (`checks`) | Ce qui est exigé |
|---|---|
| `availability_verified` | Disponibilité réelle vérifiée : instance joignable constatée |
| `functional_qualification` | Qualification fonctionnelle |
| `technical_qualification` | Qualification technique |
| `security_validation` | Validation de la sécurité |
| `authentic_screenshots` | Captures authentiques, fichiers sous `assets/products/<slug>/` |
| `commercial_status` | Statut commercial validé, identique au statut de la fiche |

Chaque critère porte la personne (`by`), la date (`date`) et la preuve (`evidence`).

En plus des critères :
- **Statut publiable :** le statut doit être « En recette privée », « Pilote autorisé » ou « Disponible commercialement ». Les statuts « Non vérifiée » et « En développement » restent internes et ne sont pas commercialisables.
- **Approbation nominative :** elle est donnée par un responsable DSIG inscrit dans `authorisedApprovers`. Depuis le 15 décembre 2026 (V369), ce sont **Moussa KABA** (gérant) et **Sekouna KABA** (directeur de la publication). Être habilité permet d'approuver, mais ne publie rien : tous les critères restent obligatoires.

## Traçabilité
L'historique (`history`) est rangé par date. Chaque critère rempli doit y figurer, avec la même personne et la même date.

L'approbation (`event: approval`) vient après tous les critères. Une révocation (`event: revocation`) postérieure à l'approbation retire la fiche du site.

Une fiche non approuvée peut suivre son avancement (statut, critères partiels), sans être publiée.

## Interdits
On n'invente jamais un approbateur, une instance de recette, une référence client ni une fonctionnalité disponible.

Le test `scripts/test-public-product-catalogue.mjs` refuse toute fiche incomplète, non tracée ou approuvée par une personne non habilitée.

## État au 15 décembre 2026
- **Toutes les fiches :** les 11 sont non publiées. Aucune n'était autorisée auparavant, donc il n'y a pas de régression.
- **FretSignal (`logistiq-360-africa`) et DossierGO (`tender360-africa`) :** statut « En développement ». Ils restent au référentiel interne, non publiés et non commercialisables, conformément à la décision du propriétaire, inscrite dans leur historique.
- **Site vitrine :** il garde les familles de solutions.
