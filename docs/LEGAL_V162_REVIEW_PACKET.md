# V162 — Dossier de décision juridique

La V161 contient 15 champs validés sur 17. Ce dossier ne valide aucun champ et ne modifie pas la barrière de publication.

## Questions à soumettre au conseil juridique

- `applicable_law` : déterminer le droit applicable à la protection des données de DSIG-CONSULTING, société guinéenne, et aux prestations transfrontalières. Examiner séparément le droit contractuel et la protection des données.
- `supervisory_authority` : confirmer le nom légal, la compétence effective et les coordonnées publiques de l'autorité pertinente en Guinée ; déterminer si une autorité européenne est également pertinente selon les traitements.
- Vérifier les conditions d'application territoriale du RGPD, notamment les offres de services ou le suivi de personnes dans l'UE ; la présence d'un hébergeur européen ne tranche pas à elle seule cette question.
- Examiner les transferts internationaux, les contrats de sous-traitance OVH et IONOS, les droits des personnes, les durées de conservation et les obligations de notification.

## Pièces à réunir

Extrait RCCM, inventaire des traitements, pays des clients et personnes visées, contrats d'hébergement et de messagerie, localisation effective des données, politique de conservation et preuves techniques. Demander les références officielles exactes des textes en vigueur, articles, date de consultation, et confirmation écrite de leur applicabilité. Ne pas déduire une autorité de son seul intitulé.

## Retour attendu

Pour chacun des deux champs : valeur FR, traduction EN facultative, référence officielle, avis écrit daté, nom du validateur habilité. Conserver les pièces hors Git si elles contiennent des données personnelles.

## Contrôle de publication

Ne pas renseigner `confirmed: true` avant validation écrite. Vérifier `scripts/legal-content.mjs`, les tests de conformité et de release gate, puis obtenir l'autorisation de publication. Les informations légales existantes restent inchangées.

La rétention des journaux déclarée ne doit pas être présentée comme techniquement démontrée : la rotation par taille n'est pas une garantie temporelle. Revue exploitation distincte requise.
