# Rotation de `DSIG_BACKUP_KEY`

Statut : **protocole préparé, rotation non exécutée.** Les étapes 1 à 5 (rechiffrement des archives)
sont outillées ; l'étape 6 (configuration REC) est **bloquée** par l'absence de transition de
configuration dans le registre (§5, étape 6). Toute exécution réelle exige l'accord explicite
du responsable des clés. Aucune clé n'apparaît dans ce dépôt, une issue, une PR, un journal ou un argument
de commande.

## 1. Pourquoi

La valeur actuelle de `DSIG_BACKUP_KEY` est considérée comme **exposée**. Toute personne qui la détient
et qui obtient une archive `.dsigbak` (locale ou B2) lit la base REC complète : comptes, empreintes de
mots de passe, CRM, devis, factures, documents chiffrés (ceux-ci restent protégés par `DSIG_DOCUMENT_KEY`)
et secrets MFA chiffrés (protégés par `DSIG_MFA_KEY`).

Conséquence : changer la clé protège les **futures** archives. Les archives déjà chiffrées avec l'ancienne
clé restent lisibles par quiconque possède les deux ; seul leur remplacement puis leur retrait (décision
de rétention, §7) supprime ce risque.

## 2. Constats en lecture seule (2 décembre 2026)

| Constat | Valeur |
|---|---|
| Archives locales `/home/ubuntu/dsig-backups/*.dsigbak` | 48 (46 de novembre, 2 de décembre) |
| Source de la clé dans le conteneur REC | `/etc/dsig-rec/compose.rec.approved.json`, en clair, `root:root 0600` |
| Releases enregistrées portant la même valeur | 4 sur 4 (`526175ee`, `6bfe5595`, `99c61834`, `a30df6c5`) |
| Valeurs distinctes de la clé sur l'hôte | 1 |

Chaque `releases/<commit>/manifest.json` scelle `configuration_sha256` de son `compose.approved.json`.
**Changer la clé dans ces fichiers invalide leur empreinte** : la rotation ne peut pas être une simple
édition, elle passe par le registre (§5). Un rollback vers une release dont le fichier contient encore
l'ancienne clé recommencerait à produire des archives sous la clé exposée.

## 3. Outil

`scripts/rotate-backup-key.py`, module `backup_key_rotation.py`, tests `test_backup_key_rotation.py`.

| Phase | Effet | Écrit |
|---|---|---|
| `inventory DIR [--with-previous-key]` | taille, SHA-256, date Fernet authentifiée, dépendance à l'ancienne clé | rien |
| `rewrap SRC DST` | déchiffre avec l'ancienne clé, contrôle SQLite, rechiffre avec la nouvelle, vérifie | rien (essai) |
| `rewrap SRC DST --apply` | idem, puis écrit les copies dans `DST` (nouveau, vide, `0700`) | `DST` uniquement |
| `verify DIR` | chaque archive s'ouvre avec la nouvelle clé seule ; intégrité SQLite | rien |

Garanties testées :

- les clés viennent de `DSIG_BACKUP_PREVIOUS_KEY` et `DSIG_BACKUP_KEY` (retirées de l'environnement dès
  leur lecture) ou d'une saisie masquée ; aucun argument de clé n'est accepté ; aucune n'est affichée ;
- `SRC` n'est jamais modifié ; `DST` doit être neuf ou vide, hors de `SRC` et hors du répertoire public ;
- tout ou rien : une seule archive illisible, corrompue ou non Fernet bloque avant la première écriture ;
- la date Fernet d'origine est conservée (la qualification de restauration s'en sert pour démasquer
  une archive ancienne renommée) ;
- chaque copie se déchiffre avec la nouvelle clé, plus avec l'ancienne, et redonne exactement le même
  contenu (SHA-256 du clair identique) ;
- restauration réelle par `operations.restore_isolated` avec la nouvelle clé, refusée avec l'ancienne.

Résultat : JSON `PASS` ou `BLOCKED` avec un code stable (`keys_identical`, `previous_key_refused:<nom>`,
`target_not_empty`…), code de sortie 0 ou 1.

## 4. Rôles

| Rôle | Responsabilité |
|---|---|
| Responsable des clés (direction DSIG) | génère la nouvelle clé, la dépose au coffre, conserve l'ancienne, approuve chaque étape |
| Opérateur VPS | exécute les phases, joint les sorties JSON au dossier, n'a jamais la clé hors de la session |
| Relecteur | vérifie les sorties et la PR de configuration ; ne détient pas la clé |

Coffre : gestionnaire de secrets hors VPS (par exemple coffre chiffré du responsable), deux entrées
distinctes « backup-key-previous » et « backup-key-current », avec date de création. L'ancienne clé est
conservée **tant qu'une archive chiffrée avec elle existe**, y compris sur B2.

## 5. Procédure (après accord explicite)

Prérequis : aucune transaction REC en cours (`docs/DEPLOYMENT_RUNBOOK.md`), sauvegarde du jour présente,
supervision active.

1. **Générer** la nouvelle clé sur le poste du responsable, jamais sur le VPS ni dans un terminal
   journalisé : `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
   directement vers le coffre. Déposer l'ancienne clé dans le coffre si ce n'est pas déjà fait.
2. **Inventorier** (session root, clé saisie masquée) :
   `python3 scripts/rotate-backup-key.py inventory /home/ubuntu/dsig-backups --with-previous-key`.
   Attendu : `depend_on_previous_key` = nombre d'archives, `unreadable_with_previous_key` = 0. Sinon,
   arrêter : une archive ne dépend pas de la clé connue.
3. **Essai** : `rewrap /home/ubuntu/dsig-backups /home/ubuntu/dsig-backups-k2` sans `--apply`.
4. **Rechiffrement** : la même commande avec `--apply`. Les 48 originaux restent en place.
5. **Vérifier** : `verify /home/ubuntu/dsig-backups-k2`, puis une restauration isolée complète d'une
   archive récente par `scripts/qualify-rec-restore.py` avec la nouvelle clé (lignes, intégrité,
   clés étrangères, documents, MFA).
6. **Configuration — chemin officiel absent aujourd'hui.** Le registre n'accepte que des transitions
   où **seule l'image change** : `rec_candidate_admission.candidate_config` recopie à l'octet près la
   configuration de la release active, et `rec_config_transition_review.review` refuse toute autre
   différence (`only_image_changed`). Rejouer `register` ne change donc pas la clé. Une transition
   « configuration seule » (même image, environnement modifié) doit d'abord être conçue, testée et
   fusionnée avec les mêmes garanties : journal, comparaison-échange sur le fichier installé, rollback
   signé, Release Gate. Ne jamais éditer à la main `compose.rec.approved.json` ni un
   `compose.approved.json` scellé.
   Préparation : §5 bis. Bascule : §5 ter.
7. **Première sauvegarde sous la nouvelle clé** : `scripts/backup-rec.sh`, puis `verify` sur l'archive
   produite ; elle doit être refusée par l'ancienne clé.
8. **Hors site** : exporter les copies rechiffrées vers B2 sous un préfixe distinct
   (`scripts/export-rec-b2.py`), retélécharger une copie et la restaurer de façon isolée.
9. **Invalider les sessions** REC existantes (les archives exposées en contiennent les empreintes),
   et constater qu'aucun compte n'a été créé ou modifié de façon inattendue depuis l'exposition.

## 5 bis. Préparer le registre sous la nouvelle clé (étape 6, première moitié)

`scripts/rec-key-generation.py` (module `rec_key_generation.py`) construit un **registre complet** scellé avec la nouvelle
clé, dans `/etc/dsig-rec/key-generations/gen-000001/`. Chaque release enregistrée y est reprise à l'identique, seule la
valeur de `DSIG_BACKUP_KEY` et l'empreinte de configuration changent. Un rollback résolu dans ce registre garde donc la
nouvelle clé ; aucune release ne peut y ramener la clé exposée.

Rien n'est activé : le registre en service, `active.json`, le Compose installé, les conteneurs et les archives sont
seulement lus. Après l'accord du responsable des clés, en root, depuis un checkout du commit approuvé :

```bash
for d in key-generations key-generations-retired; do
  test -e /etc/dsig-rec/$d || install -d -m 700 /etc/dsig-rec/$d
done
python3 -B scripts/rec-key-generation.py prepare      # nouvelle clé saisie deux fois, sans écho
python3 -B scripts/rec-key-generation.py verify 1 --anchor ANCHOR_SHA256 --revision REVISION_ID
```

Noter `anchor_sha256` et `revision_id` **hors du VPS** dès la sortie de `prepare` : `verify` les exige.

| Refus | Signification |
|---|---|
| `transaction_not_archived` | une transaction REC n'est pas close : `docs/ROLLBACK_RUNBOOK.md` |
| `installed_configuration_differs` | le Compose installé n'est pas celui de la release active |
| `mixed_key_generation` | une release enregistrée porte une autre clé |
| `ambiguous_key_reference` | la clé apparaît ailleurs dans la configuration (ancienne ou nouvelle) |
| `generation_already_prepared` | une génération existe déjà ; elle n'est jamais remplacée |
| `key_already_retired` | cette clé a déjà été en service : en générer une autre |
| `registry_changed`, `pointer_differs`, `release_differs` | le registre a changé, ou la génération a été modifiée |

Limites : une seule génération en attente ; tout nouvel enregistrement de release après `prepare` rend `verify` bloquant,
et la génération est à refaire après revue et retrait par nom exact. Le répertoire contient la nouvelle clé en clair, en
`root 0600`, comme le registre actuel. Un `PASS` n'est ni une autorisation, ni une preuve d'exécution.

## 5 ter. Basculer sur la nouvelle clé (étape 6, seconde moitié)

`rec_key_rotation_cli.py` (module `rec_key_rotation.py`) met en service le registre préparé : même release, même image,
même volume. Le conteneur REC est recréé, donc **l'application REC est interrompue** le temps du redémarrage. Chaque
commande est une étape distincte, sous le verrou global ; rien n'est repris, relancé ni annulé automatiquement.

Prérequis : accord du responsable, fenêtre calme, aucune transaction REC ouverte, autorités provisionnées, génération
`verify` à `PASS`, ancienne clé **et** nouvelle clé au coffre.

```bash
rot() { /root/dsig-admission-venv/bin/python -B rec_key_rotation_cli.py --authorities /etc/dsig-rec/authorities/gen-0001 \
  --rehearsal-pin PIN --operational-pin PIN --business-pin PIN --revocation-head HEAD "$@"; }
rot prepare 1 --anchor ANCHOR_SHA256 --revision REVISION_ID   # sauvegarde fraîche vérifiée, journal ; rien ne change
rot bindings                                                  # valeurs à signer
rot activate /root/CHEMIN/activation.json                     # fichier Compose, registre, conteneur, contrôles
rot commit /root/CHEMIN/business.json                         # sauvegarde sous la nouvelle clé, puis clôture
rot archive                                                   # ancien registre déplacé dans key-generations-retired
```

Signatures, **sur le poste hors ligne**, à partir du champ `bindings` : `rec_authority_offline.py sign --type key_rotation`
pour `activate`, `--type key_rotation_rollback` pour `rollback`, `--type business` pour `commit`. Validité : 10 minutes au
plus. Une signature de changement d'image n'est jamais acceptée ici, ni l'inverse. Toute mutation change la tête du
journal, qui est signée : une signature ne sert qu'une fois.

`commit` n'aboutit que si le conteneur en service produit une sauvegarde lisible avec la nouvelle clé et **refusée par
l'ancienne**. Tant que `archive` n'est pas passé, aucune transaction d'image ni nouvelle génération ne peut commencer.

`commit` ne remplace aucun conteneur : il revérifie la REC elle-même (identité, volume de données, réseaux, données,
disponibilité), mais pas les conteneurs des autres applications du serveur partagé, qui peuvent avoir été redéployées
entre l'activation et la clôture sans lien avec la transaction. La comparaison complète des voisins reste exigée par
`activate` et `rollback`, qui remplacent le conteneur.

| État (`rot status`) | Suite |
|---|---|
| `PREPARED` | `activate`, ou `abort` puis `archive` |
| `ACTIVATING` (processus interrompu) | `request-rollback MOTIF`, puis retour arrière |
| `VERIFYING` | `commit`, ou `request-rollback MOTIF` |
| `ROLLBACK_REQUIRED` | `rollback-bindings`, signature, `rollback`, `archive` ; une nouvelle tentative reste possible |
| `ROLLING_BACK` (interrompu) | `manual`, puis réparation humaine |
| `MANUAL_REQUIRED` | remettre le registre, le fichier Compose et le conteneur du même côté, puis `archive` |

`status` donne dans `position` le côté (`SOURCE` ancienne clé, `TARGET` nouvelle) de chacun des trois éléments. Le retour
arrière ne touche pas aux données et n'existe plus après `commit` : revenir à la clé exposée n'est pas prévu. Une sauvegarde
faite sous la nouvelle clé avant un retour arrière reste dans `backups/`, lisible avec la nouvelle clé seulement.

Limites :
- `dsig-rec-monitor` ne lit pas ce journal : une rotation oubliée ouverte n'y est pas signalée. Vérifier `rot status`.
- L'ancien registre retiré contient toujours la clé exposée, en `root 0600`. Son effacement relève du §7.
- Étapes 7 à 9 (copies rechiffrées, hors site, sessions) : inchangées et toujours nécessaires.

Qualification : `test_rec_key_rotation.py`, et les scénarios `key_*` de `scripts/rec_transaction_lab.py` sur un Docker
privé jetable. La bascule n'a **jamais été exécutée sur la REC**.

## 6. Rollback de la rotation

| Étape atteinte | Retour arrière |
|---|---|
| 1 à 5 | supprimer `dsig-backups-k2` ; rien d'autre n'a changé |
| 6, avant `commit` | `rollback` signé du §5 ter ; l'ancienne clé reste au coffre |
| 6 après `commit`, 7 et suivantes | pas de retour à l'ancienne clé ; conserver les deux clés ; les archives des deux générations restent restaurables, chacune avec sa clé |

Aucune étape ne supprime d'archive. L'ancienne clé n'est détruite qu'après la décision du §7.

## 7. Décisions laissées au responsable

- **Retrait des archives sous l'ancienne clé** (locales et B2) une fois les copies rechiffrées vérifiées
  et restaurées : tant qu'elles existent, l'exposition persiste. Aucune rétention n'est automatisée
  aujourd'hui ; ce retrait n'est pas fait par l'outil.
- Rotation conjointe de `DSIG_MFA_KEY` et `DSIG_DOCUMENT_KEY` si elles ont pu être exposées par le même
  canal (le mécanisme `DSIG_DOCUMENT_PREVIOUS_KEY` et `server.py --rotate-documents` existent déjà pour
  les documents).
- Sortie de la clé des fichiers `compose.approved.json` vers un fichier d'environnement root dédié : réduit
  le nombre de copies, mais change le format de configuration scellée et demande sa propre PR qualifiée.
