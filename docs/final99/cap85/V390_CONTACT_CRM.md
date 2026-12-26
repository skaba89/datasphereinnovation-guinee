# V390 — Parcours contact → CRM (22/12/2026)

## Essai de bout en bout sur les images réelles

- Service public : image `dsig-contact:9f048ac` (celle de la production) ; CRM : image du candidat REC `d14a05e`.
  Le code CRM concerné (`contact_import.py`, `lead_automation.py`, `request_workflow.py`, `server.py`, `crm.py`,
  `contact_form.py`) est identique entre `d14a05e` et `9f048ac`.
- Deux conteneurs isolés (`--network none`, système de fichiers en lecture seule, aucune capacité), clés Fernet jetables,
  données fictives (`example.invalid`). Aucun envoi d'e-mail, aucune donnée réelle, aucun accès à la REC ni à la PROD.

| Étape | Résultat |
|---|---|
| 4 demandes HTTP (devis, démonstration, partenariat en anglais, formation avec un e-mail déjà connu) | 201 ×4 |
| Origine étrangère / pot de miel | 403 / 201 simulé, rien stocké |
| Lot d'export | chiffré, aucune adresse en clair |
| Validation à blanc, puis import | 4 importables, puis 4 importées |
| Rejeu du même lot | 0 importée, 4 déjà importées (idempotent) |
| Accusé de retour | 4 transférées ; un nouvel export est vide |
| CRM | 4 demandes, 3 prospects `PROSPECT`, 1 rattachement au prospect existant (même e-mail), priorité HAUTE pour la démonstration, suivi à J+2, 4 événements `DEMANDE_IMPORTEE` |
| API d'administration (mode REC, jeton fictif) | 200, total 4 |

## Écart trouvé et corrigé

La langue du visiteur (fr/en) était transmise dans le lot mais pas enregistrée par le CRM : un commercial aurait répondu
en français à un prospect anglophone. Correction : colonne `requests.language` (ajout seul, `fr` par défaut, les anciennes
images l'ignorent), contrôlée de nouveau à l'import, et mention « Répondre en anglais » dans la liste des demandes.

Le message JSON renvoyé au navigateur garde la référence : la page publique s'en sert pour vérifier que le circuit a accepté
la demande avant d'afficher sa confirmation, qui ne montre jamais l'UUID (#940).

## Reste à faire

- Le CRM n'a encore aucun commercial actif : les demandes importées restent sans attribution (comportement prévu, signalé
  dans la note d'attribution). À créer lors de l'ouverture de la REC.
- Le transfert réel (service public PROD → REC) attend l'activation de la REC (V386, étapes 8–9).
