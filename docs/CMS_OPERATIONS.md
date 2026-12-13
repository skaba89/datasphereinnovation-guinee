# CMS privé : mode d'emploi

Le CMS sert à rédiger, relire et approuver les articles du site en français et en anglais. Il tourne sur une seule machine et n'écoute que sur `https://127.0.0.1`.

**« Publier localement » ne met rien en ligne.** Les pages sont écrites dans `output_dir`, sur la même machine. Le CMS ne modifie ni `dist/`, ni la vitrine, ni les approbations de produits, ni le verrou juridique (`scripts/public-release-gate.mjs`).

## Démarrer

Il faut Node 22 et un certificat TLS valable pour l'adresse IP 127.0.0.1. Pour un essai sur votre poste :

```bash
mkdir -m 700 ~/cms-dsig && cd ~/cms-dsig
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj /CN=127.0.0.1 \
  -addext subjectAltName=IP:127.0.0.1 -keyout tls.key -out tls.crt
chmod 600 tls.key
```

Le navigateur signale ce certificat tant que l'opérateur ne l'a pas ajouté à ses autorités de confiance.

Créez ensuite `cms.json`. Tous les champs sont obligatoires, les chemins sont absolus et hors du dépôt :

```json
{
  "port": 8443,
  "state_dir": "/home/OPERATEUR/cms-dsig/state",
  "output_dir": "/home/OPERATEUR/cms-dsig/output",
  "tls_key_file": "/home/OPERATEUR/cms-dsig/tls.key",
  "tls_cert_file": "/home/OPERATEUR/cms-dsig/tls.crt",
  "mfa_key_file": "/home/OPERATEUR/cms-dsig/mfa.key",
  "mfa_key_id": "v1"
}
```

Depuis le dépôt :

```bash
cms() { node scripts/cms-server.mjs "$@" --config ~/cms-dsig/cms.json; }
cms init      # crée l'état privé et la clé MFA
```

## Créer les comptes

```bash
cms add-account --id alice --role editor
cms enroll-mfa --id alice
```

Le mot de passe et le code sont saisis au clavier, jamais en argument. `enroll-mfa` affiche une fois l'adresse `otpauth://` à saisir dans l'application d'authentification. Effacez ensuite l'écran.

Le cycle complet demande au moins trois comptes :

| Rôle | Peut |
|---|---|
| `editor` | écrire, prévisualiser, envoyer en revue |
| `reviewer` | prévisualiser, approuver ou demander une correction |
| `administrator` | publier localement, revenir en arrière, retirer, lire l'audit |
| `viewer` | lire |

Personne ne peut approuver une version qu'il a écrite ou envoyée, même après un changement de rôle.

Puis `cms start` et ouvrez `https://127.0.0.1:8443/cms/login`. `Ctrl+C` arrête le CMS.

Les autres commandes demandent un CMS arrêté : `set-password`, `set-active --active yes|no`, `reset-mfa` (téléphone perdu, puis `enroll-mfa`), `check`.

## Du brouillon à la publication locale

1. L'auteur enregistre. Chaque enregistrement crée une version ; aucune n'est modifiée ni supprimée.
2. Si quelqu'un a enregistré entre-temps, l'écran le signale et garde le texte en cours.
3. L'auteur envoie la dernière version en revue.
4. Le relecteur approuve, ou demande une correction avec un motif. Une version refusée le reste : l'auteur en enregistre une nouvelle.
5. L'administrateur publie localement. Le résultat est dans `output_dir/current` : `pages/` (HTML, `noindex`) et `articles/` (JSON).

Pour mettre un article en ligne, une personne reprend le JSON approuvé dans `scripts/blog-content.mjs` par une PR, puis suit la procédure de publication du site.

## Revenir en arrière

« Revenir à cette version » rétablit localement une version déjà publiée ; « Retirer » enlève l'article. Un motif est obligatoire. Chaque action ajoute une publication numérotée dans `output_dir/releases` ; les anciennes restent.

## Sauvegarder et restaurer

Arrêtez le CMS, puis :

```bash
cms check
tar -C ~/cms-dsig -czf cms-AAAAMMJJ.tar.gz state output
```

Gardez `mfa.key` dans un coffre séparé : sans elle, chaque compte doit refaire sa MFA. Conservez aussi une copie de `state/audit-checkpoint.json` hors de la machine : c'est elle qui permet de détecter une réécriture complète du journal.

Pour restaurer, extrayez l'archive avec ses permissions (`tar -xpzf`), remettez `mfa.key` en mode 600, puis lancez `cms check` avant `cms start`.

`cms check` échoue si un article, le journal ou une publication locale a été modifié hors du CMS.

## Limites

- Une machine, un seul processus. Pas d'accès distant, et ce n'est pas prévu.
- Articles nouveaux seulement, en texte brut : pas d'image, de lien ni de mise en forme. Les articles déjà dans `scripts/blog-content.mjs`, les pages, les produits, les expertises et les médias ne sont pas gérés.
- Les sessions et les limites de connexion sont en mémoire : un redémarrage les remet à zéro.
- Les créations et modifications de comptes ne sont pas dans le journal d'audit. Une personne qui a accès au compte système de l'opérateur peut tout changer.
- Chaque événement d'audit réécrit le journal complet dans un nouveau fichier : environ 175 Mo au total pour 1 000 événements, 700 Mo pour 2 000 (calcul, non mesuré). Surveillez l'espace disque.
- Essayé avec quelques versions seulement, pas avec un grand nombre d'articles.
- Les codes de secours MFA existent dans le code mais ne sont pas raccordés : utilisez `reset-mfa`.
- Aucune mise en service réelle n'a eu lieu.
