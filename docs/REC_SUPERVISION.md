# Supervision consolidée de la REC

Un seul cycle (`rec_monitor_cycle.py --supervise`) observe la REC et alerte. Il ne redémarre, ne corrige et ne supprime
rien, et ne prend jamais le verrou de déploiement : il constate sa détention dans `/proc/locks`, avant et après la mesure.
Un contrôle impossible à évaluer vaut `unknown` et alerte. Les unités sont livrées, **jamais activées par le code**.

## État constaté avant ce lot

| Élément | Situation dans le dépôt |
|---|---|
| `monitor-rec.py`, `notify-rec.py` | câblés : `dsig-rec-monitor`, `dsig-rec-alert@` (aucun `OnFailure` dans l'unité monitor) |
| `rec_alert_outbox.py`, `rec_incident_state.py` | câblés : `dsig-rec-outbox-{observe,deliver}` |
| `monitor-public.py`, `notify-public.py` | câblés : `dsig-public-{monitor,alert}` |
| `rec_monitor_cycle` et modules `rec_dynamic_*`, `rec_telegram_transport` | unité `dsig-rec-dynamic-monitor`, en dry-run uniquement |
| `rec_operations_health`, `rec_monitor_readiness_summary`, `rec_temp_residue_audit` | hors de toute unité ; désormais appelés par le cycle |
| `rec_monitor_parity_gate` | revue ponctuelle de preuves hôte ; volontairement hors cycle (exige le rapport des 25 contrôles du VPS) |

La présence d'une unité dans le dépôt ne prouve pas son activation sur le VPS : vérifier avec `systemctl list-timers --all 'dsig-*'`.

## Catalogue d'alertes

Format : `contrôle:niveau`, niveaux `warn`, `fail`, `unknown`. Période : 60 s après la fin du cycle précédent.

| Contrôle | warn | fail | Procédure |
|---|---|---|---|
| `service_health` | — | `/api/health` sur 127.0.0.1:8300 ≠ 200/`ok` | A |
| `service_readiness` | — | `/api/ready` ≠ 200/`ready` | A |
| `cpu_load` | charge 5 min ≥ 1,5 par CPU | ≥ 3 par CPU | A |
| `memory` | RAM disponible < 15 % | < 7 % | A |
| `disk_space` | libre < 15 % (`/`, `/var/lib/docker`, `/home/ubuntu`) | < 8 % | B |
| `disk_inodes` | libres < 15 % | < 8 % | B |
| `tls_certificate` | < 21 jours | < 7 jours, expiré, nom ou chaîne invalide | C |
| `backup_local` | — | aucune archive privée de moins de 26 h | D |
| `backup_remote_receipt` | — | preuve d'export B2 planifiée du jour absente, hors fenêtre ou empreinte différente | D |
| `backup_units` | — | un timer backup/b2/backup-audit inactif, ou dernier résultat en échec | D |
| `backup_residue` | fichier temporaire suspect de plus d'une heure | — | D |
| `drift.*` | — | image, conteneur, Compose, limites, réseaux, montages, port ou environnement ≠ release approuvée du registre | E |
| `transaction` | transaction en attente, ou close mais non archivée | ACTIVATING, VERIFYING, ROLLBACK_REQUIRED, MANUAL_REQUIRED, ou marqueur de tentative non conclu | F |
| `deployment_lock` | — | verrou détenu pendant 5 minutes ou plus | F |
| `observation` | — | — (`unknown` : registre, verrou ou Docker illisible) | E |
| `supervision_gap` | plus de 10 min depuis le cycle précédent | — | G |

`drift.candidate_prod_locked` : la PROD ne doit pas pouvoir servir. Le contrôle réussit si aucun conteneur du projet
`dsig-prod` (ni du nom réservé `dsig-prod-app-1`) n'existe, absence confirmée par Docker avant et après la mesure, ou si
tous sont approuvés et jamais démarrés. Une erreur de lecture, un conteneur démarré, arrêté ou étranger échoue.

Pendant un déploiement de moins de 5 minutes, service, observation et dérive valent `IN_DEPLOYMENT` : ni nouvelle alerte,
ni faux rétablissement. MANUAL_REQUIRED et les contrôles hôte alertent toujours. Au-delà, tout est de nouveau évalué.

Événements : `OPEN`, `CHANGED`, `REMINDER` (1 h), `RECOVERED`. Un incident inchangé ne produit qu'un message par heure.
Envoi Telegram au moins une fois (doublon possible après coupure), reprise à 5 minutes. Deux échecs suivent une voie
**indépendante**, en SMTP par `dsig-rec-alert@` (une notification par 30 minutes) : cycle cassé ou file bloquée plus de
15 minutes (`dsig-rec-supervision.service`), et absence de heartbeat depuis 10 minutes (`dsig-rec-supervision-deadman`).

## Installation (opérateur, VPS)

Prérequis : commit fusionné et revu dans `/home/ubuntu/datasphereinnovation-guinee` ; `python3 -c 'import cryptography'`
réussit pour root ; `/etc/dsig-rec-alert.env` en place ; les répertoires de l'orchestrateur et le verrou existent.

```bash
set -euo pipefail
cd /home/ubuntu/datasphereinnovation-guinee
git rev-parse HEAD
sudo /usr/bin/python3 -I -c 'import cryptography'
sudo test -f /run/dsig-deployment/global.lock
sudo test -d /var/lib/dsig-rec-transaction/operational
sudo test -d /var/lib/dsig-rec-transaction/rehearsal
# Répertoire commun avec l'unité dynamic-monitor existante : sauvegarder AVANT toute écriture, une seule fois.
if sudo test -d /etc/dsig-rec/dynamic-monitor; then
  sudo test ! -e /root/dynamic-monitor.avant
  sudo cp -a /etc/dsig-rec/dynamic-monitor /root/dynamic-monitor.avant
fi
sudo install -d -o root -g root -m 0700 /etc/dsig-rec/dynamic-monitor /etc/dsig-rec/dynamic-monitor/scripts
git ls-files '*.py' ':!*/*' ':!test_*' | xargs -d '\n' sudo install -o root -g root -m 0600 -t /etc/dsig-rec/dynamic-monitor
sudo install -o root -g root -m 0600 scripts/{rec_alert_outbox.py,rec_incident_state.py,rec_operations_health.py,rec_b2.py,monitor-rec.py} /etc/dsig-rec/dynamic-monitor/scripts/
```

Identifiants Telegram, saisis dans l'éditeur, jamais en argument (`{"token":"…","chat_id":"…"}`) :

```bash
sudo test -e /etc/dsig-rec/dynamic-telegram.json || sudo install -o root -g root -m 0600 /dev/null /etc/dsig-rec/dynamic-telegram.json
sudoedit /etc/dsig-rec/dynamic-telegram.json
```

Essai à blanc, sans état ni envoi (0 sain, 1 anomalie, 75 déploiement) :

```bash
sudo /usr/bin/python3 -I -B -c "import sys; sys.path.insert(0, '/etc/dsig-rec/dynamic-monitor'); from rec_monitor_cycle import main; raise SystemExit(main())" --supervise | python3 -m json.tool
```

Unités, puis premier cycle manuel :

```bash
sudo install -o root -g root -m 0644 deploy/systemd/dsig-rec-supervision{,-deadman}.{service,timer} /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/dsig-rec-supervision{,-deadman}.{service,timer}
sudo systemctl daemon-reload
sudo systemctl start dsig-rec-supervision.service
sudo journalctl -t dsig-rec-supervision -n 1 -o cat --no-pager | python3 -m json.tool
sudo systemctl start dsig-rec-supervision-deadman.service
sudo systemctl start 'dsig-rec-alert@dsig-rec-supervision-deadman.service.service'
```

La dernière commande envoie un vrai courriel : confirmer sa réception. L'instance porte le nom complet de l'unité
(`%n`, donc `.service.service`), comme l'envoie `OnFailure` ; `notify-rec.py` refuse toute autre forme. Il lit la liste
des unités dans `/home/ubuntu/datasphereinnovation-guinee` : ce checkout doit contenir les deux unités de supervision. Activation, seulement après validation humaine :

```bash
sudo systemctl enable --now dsig-rec-supervision.timer dsig-rec-supervision-deadman.timer
```

Retour arrière (l'état et les autres unités sont conservés) :

```bash
sudo systemctl disable --now dsig-rec-supervision.timer dsig-rec-supervision-deadman.timer
```

## Procédures d'incident

Toujours commencer par lire le dernier rapport et l'historique :

```bash
sudo journalctl -t dsig-rec-supervision -n 1 -o cat --no-pager | python3 -m json.tool
sudo journalctl -t dsig-rec-supervision --since '-2h' -o cat --no-pager | grep '^{' | jq -c '{observed_utc,status,event,failed}'
```

**A. Service indisponible ou saturé**

```bash
docker inspect --format '{{.State.Status}} {{.State.Health.Status}} {{.State.OOMKilled}} {{.RestartCount}} {{.State.StartedAt}}' dsig-rec-dsig-1
docker logs --tail 100 dsig-rec-dsig-1
curl -sS -m 5 http://127.0.0.1:8300/api/ready
uptime; free -m; docker stats --no-stream
```

Vérifier F d'abord : ne jamais redémarrer pendant une transaction ouverte. Sinon, décision humaine et application du
runbook de déploiement. Conserver les journaux avant toute action.

**B. Disque ou inodes**

```bash
df -h / /var/lib/docker /home/ubuntu; df -i / /var/lib/docker /home/ubuntu
docker system df
sudo du -xh --max-depth=2 /var /home/ubuntu 2>/dev/null | sort -h | tail -20
```

Interdits : `docker system prune`, `docker volume prune`, `compose down -v`. Supprimer uniquement des fichiers identifiés
un à un, jamais une archive sans copie distante vérifiée, jamais une image de retour arrière.

**C. Certificat TLS**

```bash
echo | openssl s_client -connect rec.dsig-consulting.com:443 -servername rec.dsig-consulting.com 2>/dev/null | openssl x509 -noout -subject -issuer -dates
```

`fail` : renouveler sur le proxy partagé selon sa procédure. `unknown` : DNS, réseau ou proxy injoignable.

**D. Sauvegarde**

```bash
systemctl list-timers --all 'dsig-rec-*'
systemctl show -p Result -p ExecMainStatus dsig-rec-backup.service dsig-rec-b2.service dsig-rec-backup-audit.service
sudo journalctl -u dsig-rec-backup.service -u dsig-rec-b2.service -u dsig-rec-backup-audit.service --since '-26h' --no-pager
sudo ls -la /home/ubuntu/dsig-backups /home/ubuntu/dsig-b2-automation
```

Corriger la cause, puis lancer la sauvegarde manuellement. Une preuve manuelle ne remplace pas la preuve planifiée :
l'alerte persiste jusqu'au cycle suivant. Le reçu est une preuve locale ; seul `dsig-rec-backup-audit` relit l'objet distant.

**E. Dérive ou observation impossible**

```bash
sudo python3 -B /etc/dsig-rec/dynamic-monitor/rec_registry_cli.py status
docker inspect --format '{{.Id}} {{.Image}} {{.State.StartedAt}}' dsig-rec-dsig-1
sudo sha256sum /etc/dsig-rec/compose.rec.approved.json /etc/dsig-rec/releases/*/compose.approved.json
sudo stat /run/dsig-deployment/global.lock
```

`rec_registry_cli` prend brièvement le verrou : ne pas l'exécuter pendant un déploiement. Une dérive non expliquée est un
incident de sécurité : geler les déploiements, relever les preuves, décider. Ne pas modifier le registre à la main.

**F. Transaction bloquée ou verrou prolongé**

```bash
sudo ls -la /var/lib/dsig-rec-transaction/operational /var/lib/dsig-rec-transaction/rehearsal
sudo jq '{transaction_id,source,target,state:.events[-1].state}' /var/lib/dsig-rec-transaction/operational/operational-contract.json
sudo fuser -v /run/dsig-deployment/global.lock
```

Appliquer `ROLLBACK_RUNBOOK.md` avec l'orchestrateur. Ne jamais éditer un journal, effacer un marqueur
`activation-attempt.json` / `rollback-attempt.json`, ni supprimer le verrou. `transaction:warn` : poursuivre, annuler
ou archiver la transaction selon le runbook.

**G. Supervision interrompue** (courriel deadman ou `supervision_gap`)

```bash
systemctl status dsig-rec-supervision.timer dsig-rec-supervision.service --no-pager
sudo cat /var/lib/dsig-rec-supervision/heartbeat.json; date +%s
sudo journalctl -u dsig-rec-supervision.service -n 20 --no-pager
timedatectl
```

`error: ValueError` avec une horloge reculée : corriger l'heure. Ne pas supprimer la base d'état, la conserver pour analyse.

## Observation de 72 heures

Noter l'heure de début (`date -u +%FT%TZ`). À T0, T+24 h, T+48 h et T+72 h :

- [ ] `systemctl list-timers --all 'dsig-rec-supervision*'` : deux timers actifs.
- [ ] `sudo journalctl -t dsig-rec-supervision --since '-24h' -o cat --no-pager | grep -c '"cycle_completed": true'` : environ 1 200 ou plus (un cycle dure moins de 10 s).
- [ ] `sudo journalctl -t dsig-rec-supervision --since '-24h' -o cat --no-pager | grep -c '"cycle_completed": false'` : 0.
- [ ] `sudo journalctl -t dsig-rec-supervision --since '-24h' -o cat --no-pager | grep '^{' | jq -r '.failed[]' | sort | uniq -c` : chaque alerte expliquée.
- [ ] `sudo journalctl -t dsig-rec-supervision-deadman --since '-24h' -o cat --no-pager | grep -c '"status": "FAIL"'` : 0.
- [ ] `sudo journalctl -t dsig-rec-supervision --since '-24h' -o cat --no-pager | grep -ciE 'token|password|@'` : 0.
- [ ] `docker inspect --format '{{.RestartCount}} {{.State.OOMKilled}} {{.State.StartedAt}}' dsig-rec-dsig-1` : `0 false`, date inchangée hors déploiement.
- [ ] Après 04:20 UTC, dernier rapport : `backup_local`, `backup_remote_receipt` et `backup_units` à PASS, chaque jour.

Une fois pendant la période : `sudo systemctl stop dsig-rec-supervision.timer`, attendre 16 minutes, constater le courriel
deadman, puis `sudo systemctl start dsig-rec-supervision.timer` et constater `supervision_gap:warn` puis `RECOVERED` sur
Telegram. Aucune panne ne doit être provoquée sur le service lui-même. Toute case non vérifiée vaut non conforme.

## Limites

- Le deadman est sur le même VPS : un hôte arrêté ou sans réseau n'alerte pas. Une sonde externe reste nécessaire.
- `/proc/locks` n'est fiable que si le déploiement s'exécute sur l'hôte (même espace de noms PID), ce qui est le cas prévu.
- L'accès root au socket Docker reste un privilège fort malgré le durcissement systemd.
- Le rapport est limité aux identifiants, statuts et horodatages : ni secret, ni donnée personnelle, ni corps de réponse.
- Le moniteur public `monitor-public.py` reste distinct ; il couvre `dsig-consulting.com`.
