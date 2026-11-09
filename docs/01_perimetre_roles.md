# 01 — Périmètre, acteurs, rôles et fonctionnalités

## Objet
Une collection commune de films physiques et numériques consultable par plusieurs comptes.
L'**administrateur** enrichit le catalogue (films et exemplaires) et gère les comptes.
Les **utilisateurs** consultent et recherchent, puis renseignent **leur propre** statut
`vu` et leur note de 1 à 5. L'administrateur peut également suivre les films à titre personnel.

Le système n'héberge ni ne lit les vidéos. Un support numérique ne contient qu'une référence
textuelle vers l'emplacement du fichier. Aucune inscription publique ni récupération de mot de
passe par email en V2 de ce TP : les comptes sont créés par l'administrateur.

## Acteurs
- `admin` : utilisateur authentifié avec droits de gestion du catalogue et des comptes.
- `user` : utilisateur authentifié avec droit de consultation et de suivi personnel.
- Navigateur, serveur Flask/Jinja2, API REST Flask et MongoDB : **composants techniques**,
  non acteurs humains.

## Matrice d'autorisation
| Fonction | Non connecté | user | admin |
|---|:---:|:---:|:---:|
| Page de connexion / ouverture de session | Oui | Oui | Oui |
| Parcourir, rechercher et afficher les films | Non | Oui | Oui |
| Voir / modifier **son** statut vu et sa note | Non | Oui | Oui |
| Voir / modifier la note d'un autre compte | Non | Non | Non |
| Créer / modifier / supprimer un film | Non | Non | Oui |
| Créer / modifier / retirer un support | Non | Non | Oui |
| Lister, créer, désactiver des comptes `user` | Non | Non | Oui |
| Créer un administrateur depuis le web | Non | Non | Non |
| `GET /health` (diagnostic minimal) | Oui* | Oui* | Oui* |

`*` Route technique accessible seulement dans le réseau du laboratoire filtré.
Le compte administrateur initial est créé depuis une commande d'initialisation sécurisée.

## Fonctionnalités
| ID | Fonction | Priorité |
|---|---|---|
| F01 | Connexion, identification du rôle, déconnexion | P0 |
| F02 | Catalogue paginé, fiche détaillée | P0 |
| F03 | Création et édition des films par admin | P0 |
| F04 | Suppression de film par admin | P0 |
| F05 | Ajouter, modifier, retirer des supports par admin | P0 |
| F06 | Suivi personnel `vu` et `note` par compte | P0 |
| F07 | Recherche, filtres, tri | P1 |
| F08 | Admin : lister, créer et désactiver un compte utilisateur | P1 |
| F09 | Statistiques du catalogue et du suivi individuel | Bonus |
| F10 | Import/export contrôlé du catalogue JSON | Bonus |

`P0` = indispensable ; `P1` = objectif V2 ; bonus après mise au point et tests.

## Décisions explicitement exclues
- Pas d'inscription libre ni de rôles configurables par un formulaire non autorisé.
- Pas de catalogue personnel par utilisateur : **les films sont partagés**.
- Pas de partage de notes ni de classement social ; les notes demeurent privées.
- Pas de fichier vidéo, streaming, historique de visionnage, prêt ou réservation.
