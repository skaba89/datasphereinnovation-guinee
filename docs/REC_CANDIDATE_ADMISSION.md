# REC — Admission d'une version candidate

Produit, sans rien activer, ce que les lecteurs du registre attendent : l'image CI chargée localement, les trois preuves de
`/etc/dsig-rec/evidence/<sha>/` et l'entrée `/etc/dsig-rec/releases/<sha>/` au statut `QUALIFIED_INACTIVE`.

Jamais touchés : `active.json`, le Compose installé, tout conteneur existant, le volume REC. Aucun GO.

| Phase | Produit | Dérivé de |
|---|---|---|
| `load` | `image-load.json`, tag `dsig-rec-suite:<sha>` | preuves CI authentifiées, octets vérifiés puis chargés depuis **le même descripteur** |
| `prove-ci` | `ci-proof.json`, `raw-ci-*.json` | API REST GitHub (SHA exact, push main, 5 jobs) |
| `verify-image` | `image-verification.json` | `scripts/verify-prod-image.py` sur un checkout du commit |
| `qualify` | `qualification-consolidated.json`, `raw-qualification-*.json` | exécutions réelles ci-dessous |
| `register` | entrée du registre | les trois preuves ; `plan` avant, `simulate` après |

Fichiers créés une seule fois, jamais remplacés (`RENAME_NOREPLACE`). Toute erreur donne `BLOCKED`, un code `reason`, retour 1,
et **aucun fichier de preuve**.

## Prérequis (root, sur le serveur REC)

- Python ≥ 3.10 avec `cryptography`, `git`, Docker (`/usr/bin/docker`), glibc ≥ 2.28.
- Environ 2 Go libres ; accès réseau sortant à `api.github.com`, `*.blob.core.windows.net` et, pour `qualify`,
  aux dépôts Debian (`git` et `util-linux` de l'image de test ; l'image qualifiée n'est pas modifiée).
- Jeton GitHub en lecture seule (Actions : read) ; clé de sauvegarde REC ; une archive chiffrée récente.
- Le verrou `/run/dsig-deployment/global.lock`, le registre et `/etc/dsig-rec/evidence` existent déjà (root, 0700/0600).

```bash
sudo -i
umask 077
test -d /etc/dsig-rec/evidence || install -d -m 700 /etc/dsig-rec/evidence
test -d /etc/dsig-rec/admission || install -d -m 700 /etc/dsig-rec/admission
SHA=REMPLACER_PAR_LE_SHA_DE_MAIN
RUN=REMPLACER_PAR_LE_RUN_ID
ATTEMPT=1
```

`/etc/dsig-rec/admission` doit être sur le même système de fichiers que `/etc/dsig-rec/releases`.

Checkout **root**, propre, au commit exact (le code exécuté vient de là : ne pas utiliser un checkout modifiable par un autre compte) :

```bash
git clone https://github.com/skaba89/datasphereinnovation-guinee.git "/root/dsig-admission-$SHA"
git -C "/root/dsig-admission-$SHA" checkout --detach "$SHA"
cd "/root/dsig-admission-$SHA"
python3 -m venv /root/dsig-admission-venv
/root/dsig-admission-venv/bin/python -m pip install -r requirements.txt
PY=/root/dsig-admission-venv/bin/python
```

## 1. `load`

Télécharger l'artefact `dsig-rec-image-<run>-<attempt>` du run main vert (conservation : 7 jours) :

```bash
install -d -m 700 "/root/dsig-image-$RUN"
gh run download "$RUN" --repo skaba89/datasphereinnovation-guinee --name "dsig-rec-image-$RUN-$ATTEMPT" --dir "/root/dsig-image-$RUN"
chmod 600 "/root/dsig-image-$RUN/manifest.json" "/root/dsig-image-$RUN/image.tar.gz"
$PY -B scripts/rec-admit-candidate.py load "$SHA" --artifact "/root/dsig-image-$RUN" --run-id "$RUN" --attempt "$ATTEMPT"
```

Les secrets sont demandés sans écho ; ne jamais les passer en argument.

Refus notables :

- `image_store_semantics_mismatch` : l'ID d'image est le digest de configuration avec le stockage **classique**, celui du
  manifeste ou de l'index avec **containerd**. Si le runner CI et le serveur diffèrent, l'ID qualifié n'existera jamais sur le
  serveur : refus **avant** chargement. Ne pas retaguer ni éditer le manifeste. Vérifier :
  `docker info --format '{{json .DriverStatus}}'`. Aligner le stockage du serveur est une opération de maintenance distincte
  (un changement masque les images existantes).
- `tag_already_exists` : le tag désigne une autre image. Investiguer, ne pas le supprimer.
- `unexpected_images_after_load`, `loaded_image_rejected`, `archive_changed` : l'image a pu être chargée mais **n'est pas
  taguée**. Elle est inerte ; la retirer par ID exact (`docker image rm sha256:…`) après revue. Jamais de `prune`.

## 2. `prove-ci`

```bash
$PY -B scripts/rec-admit-candidate.py prove-ci "$SHA"
```

## 3. `verify-image`

```bash
$PY -B scripts/rec-admit-candidate.py verify-image "$SHA" --checkout "/root/dsig-admission-$SHA"
```

## 4. `qualify`

Sous le verrou global pendant toute la durée (compter 5 à 30 min) : hors fenêtre de sauvegarde, d'export et de déploiement.

```bash
ARCHIVE=dsig-rec-AAAAMMJJTHHMMSSZ.dsigbak
install -m 600 "/home/ubuntu/dsig-backups/$ARCHIVE" "/root/$ARCHIVE"
$PY -B scripts/rec-admit-candidate.py qualify "$SHA" --checkout "/root/dsig-admission-$SHA" --backup "/root/$ARCHIVE"
```

| Contrôle | Exécution réelle |
|---|---|
| `image_integrity` | `image-verification.json` de la phase 3, revérifié, et image toujours identique |
| `forward_restore` | la candidate restaure et démarre sur l'archive réelle (tmpfs, sans réseau) |
| `backward_restore` | l'image **active** démarre sur la base migrée par la candidate |
| `sqlite_compatibility` | intégrité, clés étrangères, aucune ligne perdue : aller, retour, témoin de l'image active |
| `application_startup` | `health` et `ready` des trois démarrages |
| `business_api_write` | charge consolidée existante **et** scénario métier écrit par l'API de la candidate |
| `business_rollback` | l'image active démarre sur la base **écrite** par la candidate |
| `local_regression` | toute la suite unitaire dans une dérivée de test de l'image **chargée** (pas de rebuild) |

`rows_preserved` est calculé par le worker : chaque ligne d'avant démarrage existe encore après, types compris. L'activité
conteneur de l'hôte doit rester stable : tout conteneur créé ou supprimé pendant la phase donne `container_inventory_changed`.

## 5. `register`

```bash
$PY -B scripts/rec-admit-candidate.py register "$SHA"
$PY -B rec_registry_cli.py qualify "$SHA"
$PY -B rec_registry_cli.py status
```

`compose.approved.json` reprend les octets approuvés de la version active, seule la valeur `services.dsig.image` change. Si
l'ancienne référence apparaît plusieurs fois : `ambiguous_image_reference`, revue humaine.

## Reprise après interruption

Chaque phase se relance telle quelle. `load` ne recharge pas une image déjà présente et vérifiée. Un fichier
`raw-qualification-*` sans `qualification-consolidated.json` est un reste inoffensif. `register` interrompu après publication
constate et vérifie l'entrée (`already_registered: true`) sans la réécrire. Après un SIGKILL peuvent rester
`/etc/dsig-rec/admission/.load-*` ou `.register-*`, un conteneur `dsig-pra-*`, `dsig-admission-suite-*` ou
`dsig-isolated-rehearsal-*`, ou une image `dsig-rec-admission-suite:*` : les retirer par nom/ID exact après revue.

Une preuve déjà publiée n'est jamais refaite (`already_exists`). Un commit mal qualifié se corrige par un **nouveau commit**.

## Limites

- Les preuves sont hachées et privées à root, non signées ; root et le démon Docker local sont de confiance.
- L'API GitHub authentifie les métadonnées du run, pas l'origine de construction : l'image est liée au run par son ID, présent
  dans l'artefact de qualification vérifié.
- La restauration utilise l'archive fournie : sa provenance B2 relève de `REC_RESTORE_QUALIFICATION.md`.
- Le scénario métier est synthétique, sans antivirus réel ni messagerie.
