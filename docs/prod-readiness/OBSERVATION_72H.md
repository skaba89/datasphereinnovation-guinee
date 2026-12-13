# Observation REC de 72 heures — plan

**Non commencée.** Elle débute seulement après une activation REC approuvée, avec un gate complet. Aucun résultat ne peut être écrit d'avance.

## Préalables

Supervision entièrement verte, image et configuration identiques au registre, sauvegarde et restauration prouvées, retour arrière prêt, personne d'astreinte désignée.

## Critères

| Mesure | Source | Réussite |
|---|---|---|
| Disponibilité | `service_health`, `service_readiness` | aucune interruption non planifiée de plus de 2 minutes |
| Dérive | contrôles `drift.*` | 0 |
| Redémarrages, mémoire | `docker inspect`, `docker stats` | 0 redémarrage non planifié, 0 arrêt par manque de mémoire |
| Sauvegardes | cycles local, B2 et audit | 3 cycles complets sur 3 |
| Alertes | incidents et file d'envoi | chaque ouverture a sa notification et son rétablissement ; file vide à la fin |
| Continuité de la supervision | battement | aucun trou de plus de 10 minutes |
| Base | `integrity_check`, `foreign_key_check` sur copie restaurée | `ok`, 0 anomalie |

Relevés à T0, T+24, T+48 et T+72 h, datés et signés, avec commit et image.

## Issue

- Une dérive, une perte de données ou une sauvegarde manquée : échec, retour arrière selon la procédure, puis 72 h complètes à reprendre.
- Changement d'image ou de configuration : le compteur repart à zéro.
- Une réussite qualifie la REC. Elle n'autorise pas la PROD.
