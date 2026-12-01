# Runbook de déploiement REC

Périmètre : le seul service `dsig` du projet Compose `dsig-rec`. **Aucune commande ici ne concerne la production.**
Le remplacement d'un conteneur unique **interrompt** le service (mesuré en labo : quelques secondes d'arrêt plus le temps
de healthcheck ; l'intervalle réel est de 30 s, prévoir 1 à 3 minutes).

Les étapes 1 à 5 ne modifient ni le conteneur, ni le volume, ni le pointeur : elles produisent les preuves du gate. Le GO
(18/18) est exigé **avant l'étape 5** ; l'étape 6 exige en plus l'accord explicite de l'opérateur.

## 0. Règles

- Une phase `BLOCKED` s'arrête là. Ne jamais relancer `activate` ou `rollback` : un marqueur durable l'interdit.
- Ne jamais modifier l'horloge, un registre anti-rejeu, un journal ou `active.json` à la main.
- Ne plus lancer `/etc/dsig-rec/operations.py` ni `/etc/dsig-rec/release-manager.py` (anciens outils de l'hôte, même verrou) :
  ils pourraient agir entre deux phases. L'ancienne répétition `/etc/dsig-rec/transactions` est une preuve : ne pas y toucher.
- Interdits : `docker compose down -v`, `docker system prune`, `docker volume prune`.
- Signatures valables 10 minutes au plus, archive de transaction de moins de 2 heures : préparer l'opérateur signataire.

## 1. Préparation unique de l'hôte

1. Code : clone root du commit approuvé, par exemple `/opt/dsig-release/<sha>`, propriétaire root, non modifiable par autrui.
2. Autorités, révocations, registres : `docs/REC_AUTHORITIES.md`. Noter **hors du VPS** les trois empreintes et `revocation_head`.
3. Répertoires (créés seulement s'ils sont absents, jamais écrasés) :

```bash
for d in /etc/dsig-rec/qualification /etc/dsig-rec/envelopes /var/lib/dsig-rec-transaction \
         /var/lib/dsig-rec-transaction/rehearsal /var/lib/dsig-rec-transaction/operational \
         /var/lib/dsig-rec-transaction/archive /var/lib/dsig-rec-transaction/backups; do
  sudo test -e "$d" && echo "EXISTE DEJA : $d" || sudo install -d -m 700 "$d"
done
sudo stat -c '%U %a %n' /etc/dsig-rec /etc/dsig-rec/authority /etc/dsig-rec/releases /etc/dsig-rec/evidence /run/dsig-deployment
```

Les cinq lignes de `stat` doivent afficher `root 700`. Sinon, s'arrêter et analyser : ne pas corriger à l'aveugle.

## 2. Admission du candidat

`docs/REC_CANDIDATE_ADMISSION.md` : chargement de l'image CI, preuves, inscription inactive au registre.

## 3. Fonctions de session (root)

```bash
sudo -i
set -u
cd /opt/dsig-release/SHA_CIBLE
TARGET=SHA_CIBLE
tx() { /root/dsig-admission-venv/bin/python -B rec_operational_cli.py --authorities /etc/dsig-rec/authorities/gen-0001 \
  --rehearsal-pin PIN_REPETITION --operational-pin PIN_OPERATIONNEL --business-pin PIN_METIER \
  --revocation-head TETE_REVOCATION "$@"; }
E=/etc/dsig-rec/envelopes
tx status
```

Les empreintes et la tête de révocation sont saisies depuis le relevé tenu hors du VPS, jamais copiées depuis le VPS.

## 4. Préparation

```bash
df -h /var/lib/docker; free -m; docker ps -a --format '{{.ID}} {{.Names}} {{.Image}} {{.Status}}' | tee /root/avant.txt
tx prepare "$TARGET"
tx backup
tx export-backup /root/dsig-exports     # répertoire root 0700 existant
```

L'outil B2 lit le répertoire de `ubuntu` : y déposer une copie de l'archive exportée (hors 02:00–04:30 UTC).

```bash
A=NOM_AFFICHE_PAR_EXPORT_BACKUP
test -e /home/ubuntu/dsig-backups/$A && echo 'EXISTE DEJA' || install -o ubuntu -g ubuntu -m 600 /root/dsig-exports/$A /home/ubuntu/dsig-backups/$A
sudo -u ubuntu HOME=/home/ubuntu python3 -B /home/ubuntu/datasphereinnovation-guinee/scripts/export-rec-b2.py --manual --archive $A
```

La preuve `supervision` expire en 1 h et l'archive en 2 h : relever la supervision **en dernier**, juste avant de signer.

Puis, sans écriture REC entre l'archive et l'instantané : export B2, retéléchargement indépendant et qualification selon
`docs/REC_RESTORE_QUALIFICATION.md`, avec **cette** archive exportée. Puis Release Gate : `docs/RELEASE_GATE.md`.
Déposer les deux preuves :

```bash
test -e /etc/dsig-rec/qualification/$TARGET && echo 'EXISTE DEJA' || install -d -m 700 /etc/dsig-rec/qualification/$TARGET
install -m 600 EVIDENCE_RESTAURATION.json /etc/dsig-rec/qualification/$TARGET/restore-evidence.json
install -m 600 RAPPORT_GATE.json         /etc/dsig-rec/qualification/$TARGET/release-gate.json
```

## 5. Autorisations (poste hors ligne)

Les phases `*-bindings` affichent l'objet `bindings` à transférer et à signer sur le poste hors ligne, après relecture.

```bash
tx rehearsal-bindings          # signer : --type rehearsal   -> $E/rehearsal.json (root 0600)
tx approve $E/rehearsal.json
tx operational-bindings $E/rehearsal.json   # signer : --type operational -> $E/operational.json
```

## 6. Activation — uniquement après accord explicite de l'opérateur

```bash
tx authorize $E/rehearsal.json $E/operational.json && tx activate $E/rehearsal.json $E/operational.json
```

| Résultat | Suite |
|---|---|
| `PASS`, `VERIFYING` | étape 7 |
| `BLOCKED`, aucune mutation, état `AUTHORIZED` | rien n'a changé ; `tx abort` puis `tx archive`, recommencer avec une nouvelle transaction |
| `ROLLBACK_REQUIRED` | `docs/ROLLBACK_RUNBOOK.md` |
| `MANUAL_REQUIRED` | `docs/ROLLBACK_RUNBOOK.md`, section intervention manuelle |

## 7. Validation métier et clôture

Produire le rapport par de vraies requêtes (`scripts/rec_business_acceptance.py`) avec `transaction_id`, `release_id`,
`journal_head` et `generation_sha256` affichés par `activate`, sur l'organisation synthétique. Signer `--type business`.

```bash
tx commit $E/business.json
docker ps -a --format '{{.ID}} {{.Names}} {{.Image}} {{.Status}}' | diff /root/avant.txt - || true   # seul dsig-rec-dsig-1 change
tx archive
```

Processus interrompu entre le pointeur et la clôture (`status` : `VERIFYING`, release active = cible) :
`tx finalize $E/business.json` avec une attestation en cours de validité.

## 8. Observation (cible 72 h)

`/etc/dsig-rec/drift-monitor.py` (hôte seul) attend l'image et le commit `a30df6c5` en dur : il alertera pendant et après
l'activation. Annoncer ces alertes ; le mettre à jour n'est permis qu'après `COMMITTED`, avec sauvegarde du fichier. Les
minuteurs `dsig-rec-contact` et `dsig-rec-invitations` échouent pendant l'interruption puis reprennent.

`docs/REC_SUPERVISION.md`. Consigner toute interruption. Aucune production sans procédure et accord séparés.
