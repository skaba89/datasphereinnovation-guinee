# V175 — Formulaire de contact public (issue #156, étape 2/2)

Le formulaire public est **prêt mais verrouillé**. Il n'apparaît sur la vitrine que si l'image publique est construite avec `DSIG_PUBLIC_FORM=enabled`, **et** cette construction échoue tant qu'une des 17 informations juridiques (V161) n'est pas validée.

> **V365 (refonte DSIG Software Collection).** En mode `enabled`, l'image est construite avec le nouveau design
> (`--form --without-blog --signature --design --collection`). Le formulaire est placé **uniquement sur les pages
> Contact** (`/contact.html`, `/contact-us.html`). Les accueils FR/EN gardent le contact par e-mail (marqueur
> `sig-by-mail` vérifié par la CI) et renvoient vers la page Contact. Les pages d'offres gardent leurs liens e-mail.
> Le verrou juridique est inchangé : la construction échoue tant qu'un des 17 champs n'est pas validé
> (2 manquants au 15/12/2026 : cadre juridique applicable, autorité de contrôle). Le service de contact reçoit
> le formulaire complet V175 par sa route par défaut (`DSIG_CONTACT_SHORT_FORM` n'est pas nécessaire).
> Les demandes rejoignent le CRM DSIG par le transfert chiffré V273 (voir `CONTACT_SERVICE_V174.md`), testé de bout en bout.

> **V366 (15/12/2026).** Le propriétaire a décidé d'ouvrir le formulaire avant l'avis juridique externe. La construction
> `enabled` accepte `--build-arg DSIG_PUBLIC_LEGAL_WAIVER=owner` (`--owner-legal-waiver`), qui ne couvre que le cadre
> juridique applicable et l'autorité de contrôle : tout autre champ manquant fait toujours échouer la construction.
> Les deux champs restent affichés « Non publié » ; l'image porte l'étiquette `com.dsig.public.legal_waiver=owner`,
> et `public-release-gate.mjs` exige toujours la dérogation nominative dans le registre privé. Ce n'est pas un avis juridique.

## Construction

```bash
# Par défaut (inchangé) : lien e-mail, aucune route API, connect-src 'none'
docker build -f Dockerfile.public --build-arg DSIG_PUBLIC_EMAIL=contact@dsig-consulting.com -t dsig-public:<sha> .

# Formulaire activé (échoue aujourd'hui : "legal information is incomplete (17 missing)")
docker build -f Dockerfile.public --build-arg DSIG_PUBLIC_EMAIL=contact@dsig-consulting.com \
  --build-arg DSIG_PUBLIC_FORM=enabled -t dsig-public:<sha>-form .
```

L'étiquette `com.dsig.public.form` de l'image indique le mode (`disabled` / `enabled`).

## Ce que change le mode `enabled`

| Élément | Désactivé (défaut) | Activé |
|---|---|---|
| Accueil FR/EN | Lien e-mail | Formulaire (nom, organisation, e-mail, téléphone/WhatsApp facultatif, type, message, notice, case, pot de miel) |
| Types proposés | — | Devis, démonstration SaaS, partenariat, conseil et expertise, formation, autre |
| Script | — | `public-contact.js` (même origine, anti-double envoi, messages accessibles, repli e-mail en cas de panne) |
| Notice de confidentialité | « aucun formulaire » | Section « Formulaire de contact » : données, finalité, chiffrement, durée (`email_retention`), responsable (`data_controller`) |
| Caddy interne de l'image | Inchangé | `POST /api/contact` → `dsig-contact:8090` (8 Ko max), `connect-src 'self'`, proxys privés de confiance (IP réelle pour la limitation de débit) |
| Proxy partagé | Inchangé | **Inchangé** |

Source unique du Caddyfile : `deploy/public/Caddyfile`, transformé par `scripts/public-caddyfile.mjs`.

## Ordre de mise en service (avec approbations explicites)

1. Renseigner et valider les 17 champs de `scripts/legal-content.mjs` (pièces officielles, validateur nommé).
2. Déployer le service de contact fermé (`CONTACT_SERVICE_V174.md`) sur le réseau `edge`.
3. Construire la vitrine en mode `enabled` depuis le SHA approuvé, puis la qualifier en isolation.
4. Remplir le registre `public-release-gate` (7 approbations) ; preuve d'un envoi et d'une notification réels.
5. Ouvrir le service : `DSIG_CONTACT_ENABLED=1`. Retour arrière : remettre l'image vitrine `disabled` et/ou `DSIG_CONTACT_ENABLED=0`.

## Vérification

```bash
node scripts/test-public-form.mjs      # refus sans données juridiques, rendu FR/EN, notice, Caddyfile
python -m pytest browser_e2e.py -k public_form_submission   # validation, envoi, double clic, erreurs, panne, CSP, mobile
```
CI : la construction `enabled` doit **échouer** avec le message juridique ; un mode inconnu est refusé ; l'image par défaut porte l'étiquette `disabled`.
