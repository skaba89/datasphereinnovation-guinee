# Autorités cryptographiques REC

Trois autorités Ed25519 distinctes. Aucune n'autorise la PROD ; une signature ne remplace jamais les contrôles sous-jacents.

| Rôle | Signe (`--type`) | Fichiers publics |
| --- | --- | --- |
| `rehearsal` | `rehearsal` | `rec-authority-public.raw`, `rec-authority-pin.sha256` |
| `operational` | `operational`, `rollback`, `key_rotation`, `key_rotation_rollback` | `rec-operational-public.raw`, `rec-operational-pin.sha256` |
| `business` | `business` | `rec-business-public.raw`, `rec-business-pin.sha256` |

Règles permanentes :

- `rec_authority_offline.py` ne s'exécute **jamais** sur le VPS. Clé privée, phrase secrète et fichier `.nonces` n'y sont jamais copiés.
- Un fichier public fait 32 octets bruts ; l'empreinte (pin) est le SHA-256 de ces 32 octets.
- Aucun registre de nonces n'est réinitialisé. Une approbation expirée n'est jamais réutilisée ni re-datée : nouvelle transaction, nouvelle requête.
- Toute interruption laisse un état partiel refusé par les outils : revue manuelle, jamais d'effacement automatique.

## 1. Préparer le poste hors ligne

Utiliser une copie vérifiée du dépôt, au commit approuvé. Installer `cryptography` **avant** de couper le réseau. Vérifier que l'horloge est juste : une signature datée du futur est refusée par le VPS.

Windows PowerShell :

```powershell
cd C:\dsig\datasphereinnovation-guinee
git rev-parse HEAD
python -m pip install -r requirements.txt
w32tm /query /status
New-Item -ItemType Directory C:\dsig-rec-prive, C:\dsig-rec-public, C:\dsig-rec-requetes
icacls C:\dsig-rec-prive /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F"
icacls C:\dsig-rec-prive
```

Ubuntu :

```bash
cd ~/datasphereinnovation-guinee
git rev-parse HEAD
python3 -m venv ~/dsig-venv && . ~/dsig-venv/bin/activate
python3 -m pip install -r requirements.txt
timedatectl
mkdir -m 700 ~/dsig-rec-prive
mkdir ~/dsig-rec-public ~/dsig-rec-requetes
```

Sous Windows, l'outil ne contrôle pas les ACL : la sortie de `icacls` ne doit montrer que votre compte. Employer un volume chiffré (BitLocker ou LUKS) et, si possible, un poste et un opérateur distincts par rôle.

## 2. Générer et chiffrer

Phrase secrète : 20 octets et 8 caractères distincts au minimum, différente pour chaque rôle, saisie deux fois et masquée. Elle n'est acceptée ni en argument, ni par variable d'environnement, ni par redirection. Sous Windows, utiliser PowerShell (et non le terminal mintty de Git Bash). La clé est écrite uniquement en PKCS8 chiffré (PBES2, PBKDF2-HMAC-SHA256 à 1 000 000 itérations, AES-256-CBC).

Windows PowerShell :

```powershell
foreach ($role in 'rehearsal','operational','business') {
  python rec_authority_offline.py keygen --role $role --key "C:\dsig-rec-prive\$role.pem" --public-dir C:\dsig-rec-public
  if ($LASTEXITCODE -ne 0) { break }
}
```

Ubuntu :

```bash
for role in rehearsal operational business; do
  python3 rec_authority_offline.py keygen --role "$role" --key ~/dsig-rec-prive/"$role".pem --public-dir ~/dsig-rec-public || break
done
```

Sauvegarder ensemble chaque `.pem` et son `.pem.nonces` sur un support chiffré hors ligne. Ne jamais restaurer un `.nonces` plus ancien que le dernier usage de la clé : dans ce cas, révoquer et effectuer une rotation.

## 3. Vérifier les empreintes par un canal indépendant

L'opérateur dicte les trois empreintes affichées par `keygen` de vive voix (ou sur papier). Le destinataire les recalcule sur la copie reçue avec un outil différent :

```powershell
Get-FileHash -Algorithm SHA256 C:\dsig-rec-public\*.raw | Format-List Path,Hash
python rec_authority_offline.py fingerprint --public C:\dsig-rec-public\rec-operational-public.raw --expect EMPREINTE_DICTEE
```

```bash
sha256sum ~/dsig-rec-public/*.raw
python3 rec_authority_offline.py fingerprint --public ~/dsig-rec-public/rec-operational-public.raw --expect EMPREINTE_DICTEE
```

`Get-FileHash` affiche en majuscules ; `--expect` attend des minuscules. Le fichier `*-pin.sha256` transféré avec la clé ne constitue pas un canal indépendant. Au moindre écart : arrêt.

## 4. Transférer la partie publique

Remplacer `UTILISATEUR@HOTE` par l'accès d'administration REC habituel. Le répertoire ne doit contenir que les six fichiers.

```powershell
Get-ChildItem C:\dsig-rec-public
ssh UTILISATEUR@HOTE "mkdir -m 700 /tmp/dsig-autorites"
scp C:\dsig-rec-public\rec-*.raw C:\dsig-rec-public\rec-*.sha256 UTILISATEUR@HOTE:/tmp/dsig-autorites/
```

```bash
ls -l ~/dsig-rec-public
ssh UTILISATEUR@HOTE "mkdir -m 700 /tmp/dsig-autorites"
scp ~/dsig-rec-public/rec-*.raw ~/dsig-rec-public/rec-*.sha256 UTILISATEUR@HOTE:/tmp/dsig-autorites/
```

## 5. Provisionner sur le VPS (root, une seule fois)

`REVISION` est le commit approuvé, sur 40 caractères. Le code exécuté par root est extrait dans un répertoire appartenant à root. `python3-cryptography` doit être disponible pour `/usr/bin/python3`.

```bash
sudo /usr/bin/python3 -c 'import cryptography; print(cryptography.__version__)'
sudo install -d -m 700 /root/dsig-code-REVISION
git -C /home/ubuntu/datasphereinnovation-guinee archive REVISION | sudo tar -x --no-same-owner -C /root/dsig-code-REVISION
sudo test -d /etc/dsig-rec || sudo install -d -m 700 /etc/dsig-rec
for d in /etc/dsig-rec/authorities /etc/dsig-rec/revocations /etc/dsig-rec/ledgers; do sudo test -e "$d" && echo "EXISTE DEJA : $d" || sudo install -d -m 700 "$d"; done
```

Si un répertoire existe déjà, l'examiner avant de poursuivre. Les ancêtres doivent appartenir à root et n'être modifiables ni par le groupe ni par les autres. Les commandes suivantes refusent tout écrasement :

```bash
P="sudo /usr/bin/python3 -B /root/dsig-code-REVISION/rec_authority_provision.py"
$P init-revocations --directory /etc/dsig-rec/revocations
$P install --source /tmp/dsig-autorites --destination /etc/dsig-rec/authorities/gen-0001 \
  --revocations /etc/dsig-rec/revocations \
  --rehearsal-pin PIN_REHEARSAL --operational-pin PIN_OPERATIONAL --business-pin PIN_BUSINESS
$P init-ledger --kind operational --directory /etc/dsig-rec/ledgers --revocations /etc/dsig-rec/revocations
sudo chattr +a /etc/dsig-rec/revocations/rec-authority-revocations.jsonl
sudo chattr +i /etc/dsig-rec/revocations/ledger-operational.initialized
$P status --directory /etc/dsig-rec/authorities/gen-0001 --revocations /etc/dsig-rec/revocations \
  --rehearsal-pin PIN_REHEARSAL --operational-pin PIN_OPERATIONAL --business-pin PIN_BUSINESS
```

Le registre anti-rejeu de répétition existe déjà sur la REC (`/etc/dsig-rec/authority/rec-rehearsal-ledger.sqlite3`) :
l'exécuteur continue à l'utiliser et `init-ledger --kind rehearsal` refuse d'en créer un second. Il n'est ni déplacé, ni
copié, ni vidé. La clé publique de répétition historique du même répertoire est révoquée **avant** `install`, qui doit
recevoir une nouvelle clé :

```bash
OLD=$(sudo sha256sum /etc/dsig-rec/authority/rec-authority-public.raw | cut -c1-64)
$P revoke --directory /etc/dsig-rec/revocations --role rehearsal --pin "$OLD" --reason rotation
```

Saisir les pins notés à l'étape 3, jamais ceux lus dans `/tmp/dsig-autorites`. Toute sortie autre que `"status": "PASS"` impose l'arrêt. Si un registre existe déjà, ne pas exécuter `init-ledger` pour ce type : conserver le registre. Noter `revocation_head` **hors du VPS**. Le marqueur `ledger-*.initialized` interdit une seconde initialisation même si le registre a disparu : c'est un incident, pas une raison de recréer le registre.

## 6. Signer

La requête JSON contient exactement les liaisons mesurées sur le VPS, sans `schema`, `purpose`, `environment`, `issued_at` ni `expires_at` :

- `rehearsal` : `transaction_id, source, target, image_id, config_sha256, backup_sha256, evidence_sha256, journal_head`.
- `operational` : les champs précédents plus `rehearsal_approval_sha256, protected_inventory_sha256, qualification_sha256, source_container_id, source_generation_sha256`.
- `rollback` : `transaction_id, source, target, source_image_id, target_image_id, journal_head, container_id, source_config_sha256, target_config_sha256, volume_sha256`.
- `business` : le rapport métier complet (`environment`, `transaction_id`, `release_id`, `journal_head`, `generation_sha256`, les huit `checks`, `production_authorized` à `false`).

Le nonce est une **liaison attendue** : si l'exécuteur en a émis un, le placer dans `nonce`, il est signé tel quel ; sinon l'outil en tire un de 256 bits, affiché et à transmettre à l'exécuteur comme nonce attendu. Un nonce est consommé localement avant la signature et n'est jamais signé deux fois par la même clé, même après un échec. Le type `business` n'en définit pas.

Copier dans le répertoire public la liste de révocation lue sur le VPS (`rec-authority-revocations.jsonl`) permet à l'outil de refuser un pin révoqué ; la retirer avant tout transfert de provisionnement.

```powershell
python rec_authority_offline.py sign --type operational --request C:\dsig-rec-requetes\requete.json --key C:\dsig-rec-prive\operational.pem --public-dir C:\dsig-rec-public --output C:\dsig-rec-requetes\enveloppe.json --minutes 10
```

```bash
python3 rec_authority_offline.py sign --type operational --request ~/dsig-rec-requetes/requete.json --key ~/dsig-rec-prive/operational.pem --public-dir ~/dsig-rec-public --output ~/dsig-rec-requetes/enveloppe.json --minutes 10
```

Comparer chaque valeur affichée à la source indépendante, puis taper la phrase de confirmation exacte. La validité (1 à 10 minutes) commence après la saisie de la phrase secrète ; préparer le transfert avant de signer. Une enveloppe expirée est archivée, jamais réutilisée. Enregistrer la requête en UTF-8 **sans BOM** (dans PowerShell 5, éviter `Out-File -Encoding utf8`).

## 7. Révoquer

La liste est un fichier JSONL chaîné par empreinte, en ajout seul. Un fichier absent, vide, tronqué en milieu de ligne, modifié ou mal protégé bloque **toutes** les autorités. Une révocation est définitive. Motifs : `rotation`, `compromise`, `loss`, `provisioning-error`.

```bash
$P revoke --directory /etc/dsig-rec/revocations --role operational --pin ANCIEN_PIN --reason compromise
sudo tail -n 1 /etc/dsig-rec/revocations/rec-authority-revocations.jsonl
```

Noter le nouveau `revocation_head` hors du VPS. Limite explicite : un compte root malveillant peut retirer les dernières lignes ou supprimer les marqueurs ; seule la comparaison avec la tête notée hors du VPS (`status --revocation-head TETE_NOTEE`) détecte le retrait de lignes.

Intégration de l'exécuteur : appeler `rec_authority_revocation.review(directory, pins, owner=0, expected_head=...)` sous le verrou de déploiement, avant la consommation et de nouveau juste avant toute mutation ; exiger `status == 'PASS'`. Charger les clés par `rec_operational_authority_loader.load_all(...)`.

## 8. Rotation

1. Ouvrir la fenêtre de maintenance ; vérifier qu'aucune transaction n'est en cours. Une transaction préparée avec l'ancienne clé est abandonnée par la procédure existante, jamais re-signée.
2. Hors ligne, générer la clé du rôle concerné dans un **nouveau** répertoire privé ; placer dans un nouveau répertoire public les quatre fichiers inchangés des deux autres rôles. Windows PowerShell :

```powershell
New-Item -ItemType Directory C:\dsig-rec-prive-2, C:\dsig-rec-public-2
icacls C:\dsig-rec-prive-2 /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F"
Copy-Item C:\dsig-rec-public\rec-authority-*, C:\dsig-rec-public\rec-business-* C:\dsig-rec-public-2
python rec_authority_offline.py keygen --role operational --key C:\dsig-rec-prive-2\operational.pem --public-dir C:\dsig-rec-public-2
```

Ubuntu :

```bash
mkdir -m 700 ~/dsig-rec-prive-2
mkdir ~/dsig-rec-public-2
cp ~/dsig-rec-public/rec-authority-{public.raw,pin.sha256} ~/dsig-rec-public/rec-business-{public.raw,pin.sha256} ~/dsig-rec-public-2/
python3 rec_authority_offline.py keygen --role operational --key ~/dsig-rec-prive-2/operational.pem --public-dir ~/dsig-rec-public-2
```

3. Vérifier les empreintes par le canal indépendant (étape 3) et transférer dans un nouveau répertoire `/tmp/dsig-autorites-2` (étape 4).
4. Sur le VPS, révoquer d'abord l'ancien pin, puis installer une **nouvelle génération** :

```bash
$P revoke --directory /etc/dsig-rec/revocations --role operational --pin ANCIEN_PIN --reason rotation
$P install --source /tmp/dsig-autorites-2 --destination /etc/dsig-rec/authorities/gen-0002 \
  --revocations /etc/dsig-rec/revocations \
  --rehearsal-pin PIN_REHEARSAL --operational-pin NOUVEAU_PIN --business-pin PIN_BUSINESS
```

5. Fournir à l'exécuteur `gen-0002` et les nouveaux pins. Conserver `gen-0001` et les registres : ne jamais exécuter `init-ledger` lors d'une rotation.
6. Démarrer une **nouvelle** transaction avec de nouvelles preuves, une nouvelle requête et une nouvelle signature. Les anciennes enveloppes restent des preuves historiques. Après rotation de `rehearsal`, la répétition doit elle aussi être refaite.
7. Détruire l'ancienne clé privée et ses sauvegardes selon la procédure de support, une fois la rotation confirmée.

Les empreintes de confiance du Release Gate sont dans `deploy/rec-release-trust.json`, lu **dans le commit évalué**. Toute rotation, même
d'un seul rôle, exige donc une PR sur ce fichier, puis un **nouveau candidat** : un commit antérieur garde les anciennes empreintes et
n'obtient plus de GO. Ordre : clés hors ligne, PR et fusion, nouveau candidat, puis révocation et installation sur le VPS.
