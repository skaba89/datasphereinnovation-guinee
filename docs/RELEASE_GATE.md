# Release Gate REC

Point d'entrée unique : `scripts/rec-release-gate.py` (module `rec_release_gate.py`). Lecture seule : aucune activation, aucune écriture GitHub, aucune option de contournement. Un GO n'est ni un permis opérationnel ni une autorisation PROD.

Les outils antérieurs (`release-gates.py`, `release_evidence.py`, `qualify-release.py`) vérifient seulement des déclarations ; ils ne produisent jamais le GO. La Gate réutilise les vérificateurs `rec_ci_*`, la liste de révocation et les contrôles de supervision existants.

## Décision

| Décision | Code | Règle |
| --- | --- | --- |
| `GO` | 0 | les 18 contrôles sont PASS |
| `NO-GO` | 1 | au moins un contrôle contredit (FAIL) |
| `BLOCKED` | 2 | aucun FAIL, au moins une preuve absente, périmée ou invérifiable (MISSING) |

## Ce qui est vérifié

| Contrôle | Source | Âge maximal |
| --- | --- | --- |
| `git_commit` | API GitHub (commit ancêtre de main) et label de révision de l'image locale | - |
| `immutable_image` | artefact CI téléchargé, empreinte API, ID d'image exact | 30 jours |
| `required_ci` | tous les workflows déclenchés par un push sur main, plus toute exécution sur ce SHA ; 5 jobs `ci.yml` exacts | 30 jours |
| `unit_tests`, `integration_tests`, `browser_tests`, `security_tests` | jobs et étapes du SHA exact (`ci.yml`, et neuf étapes de sécurité individuelles de `cms.yml`) | 30 jours |
| `dependency_audit` | artefact de `dependency-audit.yml`, deux rapports obligatoires (3.10 : exécution et développement ; 3.12 : les mêmes et l'outil média, voir `COVERAGE`), refus de tout `requirements*.txt` non couvert, versions et fichiers comparés au commit | 8 jours |
| `transaction_qualification`, `rollback_capability` | artefact de `rec-transaction.yml`, scénarios obligatoires | 30 jours |
| `local_backup`, `remote_backup` | preuve signée ; les deux archives sont hachées par la Gate | 24 h |
| `independent_restore`, `data_compatibility` | rapport signé, même archive, image candidate démarrée sur les données restaurées | 24 h |
| `business_validation` | recette de la candidate sur infrastructure isolée, signée par l'autorité métier et liée au rapport CI | 7 jours |
| `authorization_readiness` | clés publiques, révocations, registres ; signé par l'autorité opérationnelle | 24 h |
| `supervision` | moniteur dynamique et santé d'exploitation, signés | 1 h |
| `documentation` | fichiers présents dans le commit évalué | - |

Le rapport de transaction utilise des attestations synthétiques : il ne prouve ni le métier ni la restauration. Une signature authentifie le signataire ; elle ne remplace pas le contrôle effectué.

## 1. Ancrer les empreintes publiques

Les pins de confiance sont lus **dans le commit évalué**, fichier `deploy/rec-release-trust.json`, à ajouter par PR relue après l'étape 3 de `docs/REC_AUTHORITIES.md` (aucune valeur fictive n'est livrée) :

```json
{"schema_version":1,"environment":"REC","rehearsal_pin":"PIN_REHEARSAL","operational_pin":"PIN_OPERATIONAL","business_pin":"PIN_BUSINESS"}
```

## 2. Préparer le poste

Linux, `gh auth login` (lecture), Docker local, dépôt complet à jour. L'image candidate doit avoir été chargée selon la procédure de préchargement existante.

```bash
umask 077
cd /chemin/datasphereinnovation-guinee
git fetch origin main
export COMMIT=SHA_COMPLET_40_CARACTERES
export IMAGE=sha256:ID_IMAGE_64_CARACTERES
export DOSSIER="$HOME/dsig-release-$COMMIT"
mkdir -m 700 "$DOSSIER" "$DOSSIER/rapports" "$DOSSIER/sortie"
cp ~/dsig-rec-public/rec-authority-public.raw ~/dsig-rec-public/rec-operational-public.raw ~/dsig-rec-public/rec-business-public.raw "$DOSSIER/"
cp /chemin/copie/rec-authority-revocations.jsonl "$DOSSIER/"
docker image inspect --format '{{.Id}} {{index .Config.Labels "org.opencontainers.image.revision"}}' "$IMAGE"
```

## 3. Rassembler les rapports

Chaque fichier ci-dessous provient d'une exécution réelle. Ne jamais saisir un résultat non observé. Les placer dans `$DOSSIER/rapports/` :

- `local_backup.json` : `archive`, `archive_sha256`, `archive_size`, `encrypted`, `created_at`, `production_authorized` (false).
- `remote_backup.json` : reçu `rec_b2_independent_download` produit par `qualify-rec-restore.py download`.
- `independent_restore.json` : rapport de `qualify-rec-restore.py run`, avec `--image` de la version source puis `--image "$IMAGE"`.
- `business_validation.json` : `scope` = `rec_business_acceptance_isolated`, `status`, `isolated`, `synthetic_data`, `qualification_report_sha256` (champ `controls.immutable_image.facts.report_sha256` d'une première évaluation), `checks` (les huit contrôles de `rec_business_evidence.py`), `production_authorized`. Ne pas l'écrire à la main : `sudo python3 scripts/rec-candidate-business.py SHA sha256:IMAGE --qualification-report report.json --output business_validation.report.json` démarre la candidate sans réseau et mesure chaque contrôle.
- `authorization_readiness.json` : `scope` = `rec_authorization_readiness`, `revocation_head` (sortie `rec_authority_provision.py status`), `operational_ledger_ready`, `rehearsal_ledger_ready`, `private_keys_offline`, `production_authorized`.
- `supervision.json` : objet à deux clés, `monitor` et `health`, produit tel quel par `rec_monitor_cycle.py --gate-report` (lecture seule, aucun envoi), la supervision étant installée et active depuis moins de 15 minutes au dernier cycle (`docs/REC_SUPERVISION.md`) :

```bash
sudo /usr/bin/python3 -I -B -c "import sys; sys.path.insert(0, '/etc/dsig-rec/dynamic-monitor'); from rec_monitor_cycle import main; raise SystemExit(main())" --gate-report > supervision.json
```

  Une transaction `PREPARED` ou `BACKUP_VERIFIED` issue de la version active est admise : le gate se situe après la préparation. Tout autre incident ouvert, et tout état à partir de `AUTHORIZED`, est refusé.

## 4. Signer

`business_validation` est signé avec la clé `business`, les autres avec la clé `operational`. Préparer chaque charge utile, sur le poste de la Gate :

```bash
for c in local_backup remote_backup independent_restore business_validation authorization_readiness supervision; do
  python3 scripts/rec-release-gate.py payload --control "$c" --commit "$COMMIT" --image "$IMAGE" \
    --report "$DOSSIER/rapports/$c.json" --output "$DOSSIER/$c.payload" || break
done
```

Sur le poste hors ligne (OpenSSL 3), relire puis signer les octets exacts ; la phrase secrète est demandée par OpenSSL :

```bash
openssl pkeyutl -sign -rawin -inkey ~/dsig-rec-prive/operational.pem -in local_backup.payload -out local_backup.sig
openssl pkeyutl -sign -rawin -inkey ~/dsig-rec-prive/business.pem -in business_validation.payload -out business_validation.sig
```

Répéter avec la clé `operational` pour `remote_backup`, `independent_restore`, `authorization_readiness` et `supervision`. Ne jamais copier une clé privée sur le poste de la Gate. Replacer les `.sig` dans `$DOSSIER`, puis :

```bash
for c in local_backup remote_backup independent_restore business_validation authorization_readiness supervision; do
  python3 scripts/rec-release-gate.py assemble --payload "$DOSSIER/$c.payload" --signature "$DOSSIER/$c.sig" --output "$DOSSIER/$c.json" || break
done
```

## 5. Évaluer

```bash
python3 scripts/rec-release-gate.py evaluate --commit "$COMMIT" --image "$IMAGE" --evidence "$DOSSIER" \
  --archive /chemin/local/ARCHIVE.dsigbak --remote-copy /chemin/telecharge/ARCHIVE.dsigbak \
  --output-dir "$DOSSIER/sortie"
echo "code=$?"
```

Résultats : `release-gate.json` et `release-gate.md`, jamais écrasés. Pour une nouvelle évaluation, créer un nouveau répertoire de sortie. `release-gate.json` n'est pas signé : le produire et le consommer sur un hôte de confiance, sans transfert non vérifié.

`--offline-ci FICHIER` accepte des réponses API téléchargées (clés : chemins API), marquées `offline_unauthenticated` : les contrôles CI ne peuvent alors jamais être PASS, donc pas de GO.

## Limites

- La Gate fait confiance aux binaires `gh`, `git`, `docker` et `python3` du poste : utiliser un poste maîtrisé.
- Un GO est un constat daté. Toute nouvelle révision, image, archive ou exécution CI impose une nouvelle évaluation.
- Après GO, l'activation exige toujours une approbation signée distincte et les contrôles de l'exécuteur.
