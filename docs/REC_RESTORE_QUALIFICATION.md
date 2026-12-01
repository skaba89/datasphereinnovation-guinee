# REC — Qualification indépendante de la restauration

Prouve qu'une archive **retéléchargée depuis B2** se restaure réellement. Ne déploie rien, n'autorise rien
(`production_authorized=false`). Le rapport est haché, mais **non signé** : l'empreinte détecte une altération, pas un faussaire.

## Écart constaté avant ce lot

| Contrôle existant | Ce qu'il vérifie | Ce qu'il ne vérifie pas |
|---|---|---|
| `backup-rec.sh` / `--verify-encrypted-backup` | déchiffrement, 31 tables requises, `integrity_check` | contenu, clés étrangères, documents, copie distante |
| `export-rec-b2.py`, `audit-rec-b2.py` | SHA256 distant = SHA256 local | **aucune restauration** (la clé n'y est pas) |
| `rec_persisted_backup_review.py`, reçus | empreintes, cohérence des reçus | `independent_restore_verified=false` |
| `rec_offline_row_content.py` & co. | égalité de deux bases déjà en clair (fixtures) | n'étaient reliés à aucune archive |
| `pra_restore.py` | une image, health/ready | contenu avant/après, seconde version, retour arrière |

## Ce qui est vérifié

1. Fichiers privés (0600, sans lien), trois inodes distincts, répertoires distincts, reçu de téléchargement concordant.
2. Déchiffrement dans un répertoire privé (par défaut `/dev/shm`, donc en mémoire), horodatage **authentifié** du jeton
   Fernet confronté au nom de l'archive (une archive ancienne renommée est refusée).
3. `integrity_check`, `foreign_key_check`, `sqlite_master` complet (tables, index, triggers, vues), `user_version`,
   `application_id`, encodage, compteurs, puis chaque ligne : type de stockage, doublons, rowid, `WITHOUT ROWID`,
   `sqlite_sequence`.
4. Documents : ils sont **dans la base** (`documents.ciphertext`). Chacun est déchiffré, taille et SHA256 comparés, entité
   et historique résolus. Les secrets MFA chiffrés sont aussi ouverts.
5. `restore_isolated` natif, puis démarrage réel d'au moins deux versions : la première sur l'archive, la suivante sur la
   base migrée par la précédente, enfin **retour arrière** de la première sur la base migrée. Aucune ligne perdue ni modifiée.

Tout écart donne `BLOCKED` avec un code (`failure`) et les noms de tables concernées (`differences`), jamais de contenu.

## Commandes exactes

À exécuter sur l'hôte de reprise, dans un checkout du commit approuvé, sous un compte non root ayant accès à Docker,
avec Python ≥ 3.10 et `cryptography` (`python3 -m pip install -r requirements.txt` dans un venv).

### 1. Archive, puis instantané, sans écriture entre les deux

L'égalité est exigée ligne à ligne : fermer la REC aux écritures (connexions comprises, elles journalisent) entre les deux
commandes. Sur le serveur REC, hors fenêtre 02:00–04:30 UTC. Sous `ubuntu` :

```bash
(
set -euo pipefail
umask 077
bash scripts/backup-rec.sh
cid=$(docker container inspect --format '{{.Id}}' dsig-rec-dsig-1)
shots="$HOME/dsig-qualification"
mkdir -p -m 700 "$shots"
tmp=$(docker exec "$cid" mktemp -d /tmp/dsig-snapshot.XXXXXXXX)
trap 'docker exec "$cid" rm -f -- "$tmp/snapshot.dsigbak"; docker exec "$cid" rmdir -- "$tmp"' EXIT
docker exec "$cid" python server.py --backup-encrypted "$tmp/snapshot.dsigbak"
docker exec "$cid" cat "$tmp/snapshot.dsigbak" > "$shots/snapshot.dsigbak"
python3 scripts/export-rec-b2.py --manual
)
```

L'instantané passe par l'API backup SQLite en lecture seule et reste chiffré : aucune copie en clair n'est écrite sur disque.

### 2. Téléchargement indépendant (étape opérateur, compte B2 déjà autorisé)

```bash
ARCHIVE=dsig-rec-AAAAMMJJTHHMMSSZ.dsigbak
python3 scripts/qualify-rec-restore.py download --archive "$ARCHIVE" --directory "$HOME/dsig-qualification/remote-$ARCHIVE"
```

Le répertoire doit être nouveau. `download.json` porte la durée mesurée. Pour l'indépendance, téléchargez sur l'hôte de
reprise et transférez-y l'archive locale et l'instantané par un canal séparé.

### 3. Qualification

Les clés viennent de l'environnement, saisies sans écho, jamais en argument. `DSIG_DOCUMENT_PREVIOUS_KEY` est nécessaire si
l'archive est antérieure à une rotation documentaire (sinon appuyer sur Entrée). Versions : de la plus ancienne à la plus récente.

```bash
for k in DSIG_BACKUP_KEY DSIG_DOCUMENT_KEY DSIG_DOCUMENT_PREVIOUS_KEY DSIG_MFA_KEY; do
  read -rsp "$k: " "$k"; echo; export "$k"
done
OLD=sha256:REMPLACER_PAR_ID_IMAGE_ACTIVE
NEW=sha256:REMPLACER_PAR_ID_IMAGE_CANDIDATE
python3 scripts/qualify-rec-restore.py run \
  --remote "$HOME/dsig-qualification/remote-$ARCHIVE/$ARCHIVE" \
  --receipt "$HOME/dsig-qualification/remote-$ARCHIVE/download.json" \
  --local "$HOME/dsig-backups/$ARCHIVE" \
  --snapshot "$HOME/dsig-qualification/snapshot.dsigbak" \
  --image "$OLD" --image "$NEW" \
  --max-rpo-seconds 86400 --max-rto-seconds 14400 \
  --output "$HOME/dsig-qualification/evidence-$ARCHIVE.json"
unset DSIG_BACKUP_KEY DSIG_DOCUMENT_KEY DSIG_DOCUMENT_PREVIOUS_KEY DSIG_MFA_KEY
```

Sans Docker, remplacer `--image` par deux arbres sources : `--app-root /chemin/ancienne --app-root /chemin/nouvelle`.
Les conteneurs d'essai sont sans réseau, sans volume, en lecture seule, et supprimés par leur nom unique.
Code retour 0 = `PASS`, 1 = `BLOCKED`. Ne jamais relancer avec un instantané « corrigé » pour obtenir `PASS`.

### 4. Nettoyage

```bash
rm -f -- "$HOME/dsig-qualification/snapshot.dsigbak"
ls -d /dev/shm/dsig-restore-qualification-* /dev/shm/dsig-pra-native-* 2>/dev/null || echo 'aucun résidu'
```

Les temporaires sont supprimés en fin normale, sur erreur, SIGINT, SIGTERM et SIGHUP. **SIGKILL ou panne hôte** ne sont pas
couverts : c'est l'objet du contrôle ci-dessus (un redémarrage vide `/dev/shm`). L'effacement physique n'est pas garanti.
Le swap de l'hôte peut contenir des pages de `/dev/shm` : le désactiver ou le chiffrer.

## RPO / RTO mesurés

- `rpo_seconds` = horodatage authentifié de l'instantané − date portée par l'archive (prise *avant* la copie, donc majorant).
  En qualification à froid, il est de l'ordre de la minute ; l'exposition réelle du cycle quotidien va jusqu'à 24 h plus la
  durée du cycle. Ne pas confondre les deux.
- `rto_seconds` = téléchargement (reçu) + déchiffrement + vérification + démarrage le plus lent. Horloge monotone, aucun
  chiffre en dur. Exclut détection, décision, provisionnement de l'hôte et DNS : voir `PRA_QUALIFICATION_V184.md`.
- `--max-rpo-seconds` / `--max-rto-seconds` rendent le dépassement bloquant ; sans eux, la mesure est seulement rapportée.

## Règles de conservation

- Cible (`OPERATIONS.md`) : 7 archives quotidiennes et 4 hebdomadaires hors serveur. **Aucune suppression n'est automatisée**,
  ni locale ni B2 : surveiller l'espace disque ; toute suppression est une décision opérateur tracée.
- Ne jamais supprimer : la dernière archive qualifiée `PASS`, une archive liée à un incident, transaction ou retour arrière ouvert.
- Conserver **chaque** clé (`BACKUP`, `DOCUMENT`, `DOCUMENT_PREVIOUS`, `MFA`) aussi longtemps que la plus ancienne archive
  qu'elle ouvre, dans un coffre distinct des archives. Après une rotation, refaire une qualification.
- Conserver les preuves JSON avec l'archive. Refaire la qualification chaque mois et avant toute promotion.

## Limites

- Plafonds hérités : base 64 Mio, 250 000 lignes ; au-delà `BLOCKED`. Tables virtuelles refusées.
- Seule `requests.sqlite3` est sauvegardée. **Non couverts** : base du service de contact (`compose.contact.yaml` : **non déployé**,
  volume `dsig-contact-data` absent du VPS, vitrine sans montage, constat du 1er décembre 2026 ; à couvrir s'il est déployé), secrets d'environnement, médias et stockages CMS publics, configuration
  Caddy/systemd (kits PRA V180–V183).
- Le reçu de téléchargement n'est pas signé : un opérateur malveillant peut le fabriquer.
- Archive et instantané utilisent le même code de sauvegarde SQLite.
