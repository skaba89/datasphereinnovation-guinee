# V383 — Audit non destructif du serveur (synthèse expurgée)

Relevé du 19/12/2026 vers 07:10 UTC, en lecture seule (aucun redémarrage, aucun nettoyage, aucune action sur les applications
voisines). Adresses, noms d'hôtes internes, chemins sensibles et identifiants exacts restent dans le relevé privé.

## Ressources

| Mesure | Valeur | Lecture |
|---|---|---|
| vCPU / mémoire | 6 / 11 Gio, 3 Gio disponibles | serveur partagé chargé |
| Swap | 3 Gio sur 3 utilisés | **saturé** : risque de latence sous charge |
| Charge moyenne (1/5/15 min) | 3,0 / 5,5 / 5,8 | élevée pour 6 vCPU |
| Disque racine | 82 % utilisés, 18 Gio libres | au-dessus du seuil de vigilance de 80 % |
| Docker récupérable (estimation `docker system df`) | images ~16 Go, volumes ~5 Go, cache de construction ~2,7 Go | **aucun nettoyage global** : chaque élément doit être attribué à son application et validé |

## Applications hébergées (par projet Compose, conteneurs actifs)

18 projets, 49 conteneurs actifs, 34 arrêtés : démonstrations et recettes de plusieurs produits du portefeuille, production
d'au moins deux applications tierces au périmètre DSIG Consulting, un proxy commun, et pour DSIG Consulting : la vitrine
publique, le service de contact, la REC de l'application métier et un aperçu interne. Aucun conteneur `unhealthy` au relevé.

## DSIG Consulting : versions déployées

| Composant | Version | Écart avec GitHub |
|---|---|---|
| Vitrine publique | `d77236e` (17/12) | `main` a avancé (#937–#939) ; #937 modifie la photo d'accueil validée le 17/12 (décision requise) |
| Service de contact | en service depuis le 16/12 | à rattacher à un commit exact (V389/V390) |
| REC application métier | release `a30df6c5` ; candidat `d14a05e` admis, inactif | normal : le release gate n'est pas encore évalué |
| Certificat HTTPS du domaine | expire le 21/02/2027 | renouvellement automatique par le proxy commun |

## Services et sauvegardes

- 14 minuteries DSIG ; sauvegarde REC quotidienne, export B2 et audit de sauvegarde : derniers passages réussis (18/12).
- 3 unités en échec au relevé : la sonde de dérive REC (empreinte de configuration d'avant la rotation de clé du 17/12, écart
  attendu, voir V384), sa notification associée (limite de redémarrage atteinte) et une alerte d'une application voisine
  (hors périmètre, non modifiée).

## Actions proposées (aucune exécutée)

1. Rebaser la sonde de dérive REC sur la configuration en service, après accord, puis automatiser ce rebasage à la clôture d'une
   rotation (V384).
2. Inventaire des images et volumes inactifs par application, puis nettoyage ciblé validé par chaque responsable.
3. Suivi de la saturation du swap et de la charge avant toute nouvelle application ou modèle IA sur l'hôte.
