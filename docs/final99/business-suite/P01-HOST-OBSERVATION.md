# P01 — Audit OVH, préparation du relevé expurgé

**État : outil prêt, exécuté une fois sur l'hôte (voir en fin de page).** Le relevé
historique de V383 (voir [CAP 85](../cap85/VPS_AUDIT_REDACTED.md)) n'établit
pas l'état actuel du serveur : refaire la mesure avant toute décision.

Sur un hôte identifié et autorisé par le responsable, à partir de la copie
vérifiée du dépôt :

```sh
python3 -B scripts/business-suite-host-audit.py
# Option explicite, si accès local Docker déjà autorisé :
python3 -B scripts/business-suite-host-audit.py --local-docker
```

Le script ne fait que lire les compteurs mémoire, CPU, espace racine et, en
option, l'état agrégé des conteneurs via le socket UNIX local. Il n'utilise
ni réseau distant, ni environnement Docker hérité, ni commande shell, ni
journaux, ni configuration, ni secrets. Aucun nettoyage, redémarrage,
déploiement, changement de permission, requête métier ou installation.
Permissions insuffisantes : UNAVAILABLE, sans détail. Le résultat ne permet
pas d'attribuer un conteneur à une application ou d'établir la santé métier.

Ne pas publier le résultat brut, même agrégé. Conserver le relevé privé,
confirmer l'environnement par canal indépendant, rapprocher les valeurs
des seuils opérationnels existants et utiliser les sondes officielles de
[supervision REC](../../REC_SUPERVISION.md) pour les sauvegardes, la dérive,
la santé applicative et les preuves signées. Ne pas dupliquer ces contrôles.
Arrêter avant toute action correctrice ; une autorisation séparée est requise.

## Test de l'outil

```sh
python3 -B -m unittest -v test_business_suite_host_audit
```

Les tests synthétiques et l'essai sur un poste de travail ne qualifient
ni OVH, ni REC, ni PROD.

## Exécution du 2 janvier 2027

L'outil a été exécuté en lecture seule sur l'hôte OVH, option `--local-docker`
comprise : les quatre familles de mesures sont `OBSERVED`, aucun conteneur en
mauvaise santé. Les valeurs restent dans le dossier privé d'exploitation.

Limite constatée : l'espace libre est arrondi au Gio inférieur. Près du seuil
de 15 % de la supervision REC, seule la sonde officielle fait foi.
