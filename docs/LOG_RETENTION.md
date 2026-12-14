# Conservation des journaux techniques (12 mois)

Engagement publié dans les mentions légales (`log_retention` : 12 mois). Il est tenu par deux mécanismes.

| Mécanisme | Effet | Où |
|---|---|---|
| Rotation Docker `json-file` (`max-size 10m`, `max-file 5`) | Borne le **volume** (50 Mo par conteneur) | `compose.public.yaml` (#747) ; `vps-proxy/compose.yml` (commit local `f5c56d3`, 3 déc. 2026) |
| Purge quotidienne `container_log_retention.py --days 365 --apply` | Borne l'**âge** : supprime les lignes de plus de 365 jours | `/etc/cron.d/dsig-log-retention` sur le VPS |

Aucune des deux couches Caddy n'enregistre de journal d'accès HTTP : les journaux concernés sont les messages d'erreur et de démarrage des conteneurs. Les messages d'erreur du proxy contiennent l'adresse IP, l'adresse demandée et les en-têtes de la requête : ce sont des données personnelles, couvertes par la purge et décrites dans la notice de confidentialité.

## Purge

```bash
# Simulation (par défaut) : compte les lignes trop anciennes, n'écrit rien
sudo python3 /usr/local/sbin/dsig-container-log-retention.py --days 365 dsig-public-vitrine-1 vps-proxy-caddy-1
# Application
sudo python3 /usr/local/sbin/dsig-container-log-retention.py --days 365 --apply dsig-public-vitrine-1 vps-proxy-caddy-1
```

- Le script n'affiche que des nombres de lignes, jamais le contenu des journaux.
- Il refuse un nom de conteneur invalide et tout chemin hors de `/var/lib/docker/containers/<id>/<id>-json.log`.
- Les lignes dont la date est illisible sont conservées.
- Fichier actif : réécrit sur place, pour que Docker garde le même descripteur. Une ligne écrite pendant la réécriture peut être perdue ; c'est pourquoi la purge tourne à 03:17 UTC.
- Résultat de chaque exécution : `journalctl -t dsig-log-retention`.

## Installation sur le VPS (faite le 3 décembre 2026, avec accord de la direction)

```bash
git show <sha>:container_log_retention.py | sudo install -m 0755 -o root -g root /dev/stdin /usr/local/sbin/dsig-container-log-retention.py
echo '17 3 * * * root /usr/bin/python3 /usr/local/sbin/dsig-container-log-retention.py --days 365 --apply dsig-public-vitrine-1 vps-proxy-caddy-1 2>&1 | /usr/bin/logger -t dsig-log-retention' | sudo tee /etc/cron.d/dsig-log-retention
```

Retrait : `sudo rm /etc/cron.d/dsig-log-retention /usr/local/sbin/dsig-container-log-retention.py`.
