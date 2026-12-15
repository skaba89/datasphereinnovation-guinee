# V365 — Design system « DSIG Software Collection »

Source des valeurs : `scripts/public-collection.css` (bloc `body.cx`) et `scripts/catalogue-pdf.css` (PDF).
Les rapports de contraste sont vérifiés par `scripts/test-public-collection.mjs` (fonction `contrastRatio`
de `public-palettes.mjs`, déjà utilisée par le CMS) et, au rendu, par `scripts/test-public-collection-browser.py`.

## Couleurs

| Jeton | Valeur | Usage | Contraste mesuré |
|---|---|---|---|
| `--cx-night` | `#180B35` | Header, bandeau d'appel à l'action, titres | 18,45 sur blanc |
| `--cx-primary` | `#7025B5` | Boutons, liens, sur-titres, icônes | 8,01 sur blanc · 7,34 sur `#F6F4FA` |
| `--cx-primary-dark` | `#5A1A96` | Survol des boutons | blanc dessus : 10,38 |
| `--cx-lavender` | `#A78BFA` | Accents sur fond sombre, liseré, soulignement de navigation | 6,78 sur `#180B35` · **2,72 sur blanc : jamais pour du texte sur fond clair** |
| `--cx-lavender-soft` | `#EDE7FD` | Fonds d'icônes, survols | décoratif |
| `--cx-surface` | `#F6F4FA` | Sections alternées, en-têtes de pages | — |
| `--cx-white` | `#FFFFFF` | Fond principal | — |
| `--cx-text` | `#2A2238` | Texte courant | 15,17 sur blanc |
| `--cx-muted` | `#5A5068` | Texte secondaire | 7,55 sur blanc |
| `--cx-gold` | `#E5AC32` | Or du logo officiel, liseré uniquement | décoratif |

Les jetons de la couche V363 (`--ink`, `--violet`, `--pale`, `--text`, `--muted`, `--rule`, `--side`) sont
réaffectés sur ces valeurs : les sections déplacées (À propos, Expertises) adoptent la nouvelle identité sans
copie de leur balisage.

Le logo officiel `dsig-mark.svg` (blanc et or) est utilisé tel quel sur fond violet profond. Aucune variante
recolorée n'est produite ; la variante A le conserve aussi sur header sombre.

## Typographie

| Rôle | Police | Graisse | Taille |
|---|---|---|---|
| Titres (h1–h4) | Manrope, variable 200–800 | 700 | h1 accueil `clamp(38px,5vw,68px)` ; h1 pages `clamp(34px,4.4vw,56px)` ; h2 `clamp(28px,3.2vw,44px)` ; h3 19–22 px |
| Texte | Inter, variable 100–900 | 400 / 500 / 650 | 17 px, interligne 1,65 ; chapeau 17–20 px |
| Sur-titres | Inter | 700, capitales, interlettrage 0,14 em | 13 px |

Polices auto-hébergées (`deploy/public/assets/fonts/`, sous-ensemble latin, licence SIL OFL 1.1 jointe),
copiées à la racine de l'export (`manrope.woff2` 24 Kio, `inter.woff2` 47 Kio), préchargées, `font-display:swap`.
Aucune requête vers un fournisseur tiers (CSP `font-src 'self'` inchangée).

## Espacements, grille, formes

- Largeur utile 1240 px ; marges latérales `max(20px, (100vw − 1240px)/2)`.
- Sections : `clamp(64px, 8vw, 120px)` ; gouttière : `clamp(16px, 2vw, 28px)`.
- Grilles : 4 colonnes (expertises) → 2 sous 1100 px → 1 sous 640 px ; 3 colonnes (catalogue) → 2 sous 1020 px → 1 sous 640 px.
- Rayons : cartes 16 px, champs 10 px, boutons en pilule (999 px).
- Ombres : `0 1px 2px` + `0 8px 24px` à 6 % du violet profond ; au survol `0 16px 40px` à 10 %.
- Bordures : `#E4DEEE` 1 px.

## Composants

| Composant | Classe | Notes |
|---|---|---|
| Header | `.cx-top` | Sticky, sombre ; sous-menus `<details>` (sans JS, fermeture Échap/clic extérieur via `public-menu.js`) ; menu mobile sous 1100 px |
| Bouton principal / secondaire / clair | `.cx-btn`, `.cx-btn-ghost`, `.cx-btn-light` | Hauteur ≥ 52 px (44 px dans le header) |
| Lien d'action | `.cx-link` | Flèche animée, toute la carte cliquable (`::after`) |
| Carte | `.cx-card` | Expertise, famille de solutions, produit |
| Pastille secteur | `.cx-chip` | |
| Statut produit | `.cx-status` / `.is-pending` | Libellé issu de `availabilityLabels` uniquement |
| Bandeau interne | `.cx-internal`, `.cx-internal-banner` | Aperçu privé uniquement |
| Filtres catalogue | `.cx-filters` | `<div role="search">`, aucun `<form>`, aucune donnée envoyée |
| Fiche produit | `.cx-sheet-*` | Modèle A–H |
| Appel à l'action | `.cx-cta` | |
| Pied de page | `.cx-end` | |

## Icônes

Jeu unique dessiné pour le site (grille 24 px, trait 1,7, extrémités arrondies, `currentColor`) dans
`public-collection.mjs` : data, stratégie, code, appel d'offres, technologie, local, proximité, flèche,
recherche, grille, opérations, finance, administration, commerce, services publics, courrier.
SVG en ligne, `aria-hidden`, aucun emoji.

## Mouvement

Transitions 0,2–0,25 s (survol de carte −2 px, flèche +3 px). `prefers-reduced-motion: reduce` supprime
transitions et déplacements (vérifié au rendu).

## Variantes

Le même balisage reçoit l'une des quatre feuilles (`collectionVariant`) :

| Variante | Intention |
|---|---|
| A — Corporate Minimal | Surfaces blanches, violet en accent, angles carrés, sans ombre |
| B — Purple Premium | Hero violet immersif, accents lavande |
| C — African Tech Premium | Accents or du logo, fond sable, motif tissé dessiné pour DSIG |
| **Finale** | Structure de A, identité violette de B, ancrage guinéen (photo de Conakry) et liseré tissé discret de C |

## CMS et générateur

La couche est une étape du générateur (`--collection`, après `--design`) : elle ne crée aucun schéma
concurrent. Les jetons de couleur restent compatibles avec `public-palettes.mjs` (`contrastRatio`) ; le
contenu éditorial bilingue est isolé dans `public-collection-content.mjs` pour une future exposition dans
l'éditeur de design, sur le modèle de `public-hero-content.mjs` (non branché à ce stade).
