# V174 — Service de contact PROD (issue #156, étape 1/2)

Service minimal qui recevra les demandes du formulaire public. **Livré fermé** : il refuse toute demande (503) tant que l'opérateur n'a pas positionné `DSIG_CONTACT_ENABLED=1`, ce qui n'est autorisé qu'après les validations V161 et les approbations humaines.

## Architecture (décision technique)

```
Visiteur ──HTTPS──> Caddy partagé (inchangé) ──> conteneur vitrine (Caddy interne de l'image)
                                                     ├─ fichiers statiques
                                                     └─ POST /api/contact ──réseau edge──> dsig-contact:8090
```

- **Aucune modification du proxy partagé** : la route sera ajoutée au Caddyfile *interne* de l'image publique (étape 2, uniquement si le formulaire est activé à la construction).
- **Aucun lien avec la REC** : image séparée (`Dockerfile.contact`) contenant uniquement `contact_service.py` et `contact_form.py` ; base séparée (volume `dsig-contact-data`) ; aucune API d'administration exposée.
- Validation identique à la REC (module partagé `contact_form.py`), restreinte aux types publics : devis, démonstration, partenariat, conseil & expertise, formation, autre.

## Sécurité et données

| Exigence #156 | Mise en œuvre |
|---|---|
| Validation serveur | `contact_form.validate`, JSON uniquement, 8 Ko max, champs connus seulement |
| Anti-spam / abus | Pot de miel (réponse neutre, rien stocké), 5 demandes / visiteur / 10 min, 60 / heure au total, doublon (même e-mail + message sous 10 min → même référence) |
| Vrai client derrière proxy de confiance | `X-Forwarded-For` lu à `DSIG_TRUSTED_HOPS` (2 = proxy partagé + vitrine) depuis la droite ; valeur falsifiée en tête ignorée |
| CSRF / origine | `Origin` exactement égale à `DSIG_CONTACT_ORIGIN`, refus `Sec-Fetch-Site: cross-site` |
| Stockage chiffré | Données personnelles chiffrées (Fernet, `DSIG_CONTACT_KEY`) ; en clair : type, date, langue, statut |
| Journaux sans PII | Méthode et code de réponse uniquement (ni IP, ni corps, ni paramètres) |
| Indisponibilité mail | Demande enregistrée d'abord ; notification en file, réessais exponentiels (8 tentatives) ; le visiteur reçoit toujours sa référence |
| Notification interne | Aucune donnée personnelle (type, date, référence) |
| Traçabilité | Table `contact_audit` : réception, consultation, statut, effacement |
| Saturation / connexions lentes (V178-V179) | 32 requêtes simultanées au plus (au-delà : fermeture immédiate) ; **budget de 10 s par connexion** quoi que fasse le client ; côté Caddy de la vitrine : `read_header 5s`, `read_body 10s` et corps entièrement lu avant transmission (`request_buffers 8KB`) ; erreurs journalisées sans adresse IP |
| Clé Resend (V178) | Aucune redirection suivie : la clé n'est jamais renvoyée vers une autre adresse |
| Conservation / effacement | `--purge [--apply]` (`DSIG_CONTACT_RETENTION_DAYS`, défaut 1095, à valider), `--erase ID` |

## Exploitation (dans le conteneur, sans exposition réseau)

```bash
python contact_service.py --list                    # sans donnée personnelle
python contact_service.py --show ID                 # déchiffré, consultation tracée
python contact_service.py --set-status ID REPONDUE  # NOUVELLE | EN_COURS | REPONDUE | CLOSE
python contact_service.py --erase ID
python contact_service.py --purge [--apply]
python contact_service.py --notify < config.json    # {"api_key","sender","recipients":[...]} (max 5)
```

## Transfert vers le CRM (V273)

> **V365.** Le formulaire de la page Contact du nouveau design (`/contact.html`, `/contact-us.html`) suit ce parcours.
> Il est vérifié de bout en bout par `scripts/test-public-collection-crm-browser.py` : saisie dans un vrai navigateur,
> vrai service de contact, notification vers une boîte de test, lot chiffré, import dans un CRM jetable, accusé,
> rejeu sans doublon. Répétition locale : `python scripts/preview_public_contact.py --collection`.

Aucun lien réseau, base ou clé de stockage n'est partagé avec le CRM. Un opérateur transporte un lot chiffré puis rapporte l'accusé :

```bash
python contact_service.py --export-crm > lot           # service public
python contact_import.py < lot                         # CRM : contrôle seul, aucune écriture, aucun accusé
python contact_import.py --apply < lot > accuse        # CRM : enregistrement
python contact_service.py --confirm-crm < accuse       # service public : seul ce retour marque TRANSFERRED
```

- Clé dédiée `DSIG_CONTACT_TRANSFER_KEY` (Fernet), présente des deux côtés et obligatoirement différente de `DSIG_CONTACT_KEY`. Sans elle, les commandes refusent de s'exécuter. Lots et accusés expirent après 24 h.
- Idempotent : la référence publique est la clé de la demande CRM. Lot rejoué, import interrompu ou accusé perdu : relancer `--export-crm` puis l'import, sans doublon de demande ni de prospect.
- Une demande refusée par le CRM reste `REJECTED`, visible et réexportable ; elle ne bloque pas les autres.
- Aucun e-mail n'est mis en file par l'import. La qualification reste humaine.
- Effacement : `--erase` avertit si la demande a déjà été exportée ; la copie CRM s'efface séparément (même référence). Une donnée anonymisée dans le CRM n'est jamais restaurée par un nouvel import.
- Schéma : table additive `contact_transfers` dans la base du service public ; aucun changement de schéma du CRM.

`python contact_service.py --metrics` donne des compteurs anonymes par étape : demandes enregistrées, notifications acceptées par le prestataire, transferts confirmés. La délivrance des notifications, la qualification commerciale et les visites y valent `null` : ce service ne les mesure pas.

## Mise en service (plus tard, avec approbation explicite)

1. Générer la clé Fernet hors Git ; la **sauvegarder séparément** de la base (sans elle, les demandes sont illisibles).
2. Fichier d'environnement privé (mode 0600) : `DSIG_CONTACT_KEY`, `DSIG_CONTACT_ORIGIN=https://dsig-consulting.com`, `DSIG_TRUSTED_HOPS=2`, `DSIG_CONTACT_ENABLED=0`.
3. Construire l'image depuis le SHA approuvé, puis `docker compose -f compose.contact.yaml up -d` (réseau `edge`, alias `dsig-contact`).
4. Étape 2 (PR suivante) : vitrine construite avec le formulaire activé — impossible tant que `node scripts/legal-content.mjs` signale des champs manquants.
5. Après preuve d'un envoi et d'une notification réels : `DSIG_CONTACT_ENABLED=1`.
6. Planifier `--notify` (toutes les 2 min) et `--purge --apply` (mensuel), sauvegarde chiffrée du volume.

## Essai local du parcours (données fictives)

```bash
python scripts/preview_public_contact.py      # http://127.0.0.1:8095/offres-saas.html, Ctrl+C efface tout
```

Écoute sur la boucle locale uniquement, avec le vrai code du service, une clé et une base jetables et une boîte de test. Aucun prestataire d'e-mail ni CRM n'est appelé. Les mentions juridiques y sont fictives et marquées comme telles : cet aperçu n'est pas publiable, et l'export public refuse toujours le formulaire tant qu'un champ juridique manque.

Les pages d'offres mènent au formulaire prérempli (`/?offre=saas&demande=devis#request`) et gardent le lien e-mail. Le sujet est transmis dans le champ existant `solution`. Le formulaire public ne demande pas de numéro de téléphone ; le service garde ce champ facultatif, partagé avec l'application.

## Vérification

```bash
python -m unittest test_contact_service test_contact_import
```
CI : construction de l'image, absence du code REC, santé, refus 503 tant que fermé, 404 hors `/api/contact`, composition validée.

## Formulaire à 4 champs (V362) — fermé par défaut

Organisation, e-mail, sujet, message. Refusé (400) tant que `DSIG_CONTACT_SHORT_FORM=1` n'est pas positionné, en plus de `DSIG_CONTACT_ENABLED=1`. Même antispam, chiffrement, limites et détection de doublons. Le sujet est rangé dans `solution`, le type vaut « Autre demande », et le nom reste vide.

Avant toute activation publique : valider l'absence de nom et de case de confidentialité avec l'avis juridique, compléter la notice, et adapter `contact_import.py`, qui refuse aujourd'hui une demande sans nom.

Aperçu local, données fictives et base effacée à l'arrêt : `python3 scripts/preview_public_signature.py`

## Accusé de réception au visiteur (21/12/2026)

Demande du propriétaire : un e-mail adapté au type de demande, avec signature, lien du site, coordonnées et LinkedIn.

- Modèles : `contact_reply.py` (français et anglais, un message par type, charte violet et or). Aucun texte saisi par le visiteur n'y est recopié (ni nom, ni message, ni identifiant) : le formulaire ne peut pas servir à envoyer un contenu choisi à un tiers. `Reply-To` vers l'adresse de contact.
- Désactivé tant que la configuration privée (`resend.json`, lue par `--notify`) ne contient pas `"acknowledgement": true` et un bloc `signature` validé : `name`, `title` (facultatif), `email`, `phone` ou `phones` (facultatifs), `linkedin` (`https://www.linkedin.com/company/…`). Aucune coordonnée n'est écrite dans le code.
- Garde-fous : un seul accusé par adresse et par 24 h, 50 par jour au total, aucune demande de plus de 24 h (activation sans rattrapage), demande effacée ignorée, reprises espacées en cas de panne.
- La politique de confidentialité (formulaire actif) nomme Resend pour cet envoi.
