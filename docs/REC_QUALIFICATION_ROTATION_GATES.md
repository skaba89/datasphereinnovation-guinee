# REC — Reprise de qualification et rotation de la clé de sauvegarde

Statut : procédure proposée, aucune activation ni rotation autorisée par ce document.

## Reprise
La référence historique du candidat est 99c618342634328c08c6a2af71c9015d2d2a9e44.
Les preuves de chargement, CI et vérification image ont été rapportées présentes.
Le contrôle manuel de l'archive du 1 décembre a rapporté 86 tables, intégrité SQLite
et zéro violation FK ; ce contrôle ne constitue pas une qualification consolidée.
Les phases qualify et register restent à constater sur l'hôte.

Utiliser le checkout root propre du SHA exact et l'interpréteur Python qualifié
conformément à REC_CANDIDATE_ADMISSION.md. Ne jamais substituer le code de main
au code du candidat pour exécuter une phase. Vérifier les preuves déjà publiées
avant toute reprise ; ne pas les effacer ni les remplacer.

Inventaire non destructif sur l'hôte REC :
```sh
SHA=99c618342634328c08c6a2af71c9015d2d2a9e44
sudo stat -c '%a %U %n' "/opt/dsig-release/$SHA"
sudo git -C "/opt/dsig-release/$SHA" rev-parse HEAD
sudo git -C "/opt/dsig-release/$SHA" status --porcelain --untracked-files=no
sudo find "/etc/dsig-rec/evidence/$SHA" -maxdepth 1 -type f -printf '%m %u %f\n'
sudo test -d "/etc/dsig-rec/releases/$SHA" && echo 'REGISTERED_DIRECTORY_PRESENT'
```

La présence de fichiers ne prouve pas leur validité. Exécuter les vérificateurs
officiels du registre et comparer le SHA actif, le SHA candidat et le SHA main.
Si une phase a échoué, conserver le code reason et corriger la cause exacte.
Ne pas relancer une phase déjà publiée. Utiliser une archive récente copiée dans
un emplacement root privé, et la clé correspondant à cette archive.
Ne pas afficher les secrets. Ne pas modifier le pointeur actif.

## Rotation : portes de décision
La clé REC précédemment exposée doit être traitée comme compromise.
1. Inventorier les archives locales et B2, empreintes, dates, identifiants de clé
   non secrets et dépendances de restauration. Ne pas lister le contenu des bases.
2. Mettre l'ancienne clé dans un coffre autorisé, accès restreint et journalisé.
   Examiner l'exposition des archives et les obligations de notification.
3. En environnement isolé uniquement, générer une nouvelle clé éphémère, restaurer
   une archive synthétique, rechiffrer vers un nouveau fichier et vérifier les
   octets déchiffrés, SQLite et les sessions invalidées via les outils officiels.
4. Tester une interruption, une mauvaise clé, une archive altérée, un espace
   disque insuffisant et la restauration des archives historiques avec leur clé.
5. Mesurer RPO depuis le dernier point restaurable vérifié et RTO depuis le début
   de l'exercice jusqu'à la disponibilité métier vérifiée. Consigner les limites.
6. Préparer la nouvelle configuration REC, les sauvegardes et leur export.
   Faire valider une fenêtre, le rollback, les responsables et le plan de réponse
   à incident. Aucun changement de clé active avant approbation explicite.
7. Après approbation seulement : établir un point de reprise, basculer le secret
   selon la procédure officielle, créer une nouvelle sauvegarde, vérifier la
   restauration locale et distante et surveiller les sauvegardes planifiées.
8. En cas d'échec, rétablir la configuration précédente via le mécanisme autorisé,
   préserver toutes les archives et traiter l'incident. Ne pas supprimer l'ancienne
   clé tant qu'une archive dépendante doit rester restaurable.

Le rechiffrement n'annule pas une divulgation passée. Ne pas écraser les archives
existantes ni supprimer les objets B2 pendant la qualification. Les secrets ne
doivent figurer ni dans Git, ni dans les arguments CLI, ni dans les rapports.

## GO / NO-GO
- GO admission inactive : preuves CI exactes, huit contrôles locaux réussis,
  registre vérifié, aucune activation.
- GO rotation : exercice isolé documenté, inventaire historique complet,
  restauration locale et B2 démontrée, rollback et approbation explicite.
- NO-GO activation : preuve manquante, incohérence de SHA, clé non maîtrisée,
  sauvegarde non restaurable ou approbation absente.
- PROD : décision indépendante, hors périmètre.

Aucun résultat de test ou de mesure n'est affirmé par cette procédure.
