# 06 — Plan de tests V2

| ID | Cas | Attendu |
|---|---|---|
| T01 | Connexion user avec identifiants corrects | 200, jeton opaque, rôle user |
| T02 | Mauvais email, mot de passe ou compte désactivé | 401 générique, pas de divulgation |
| T03 | GET catalogue sans jeton | 401 |
| T04 | User POST Film | 403, aucun film créé |
| T05 | Admin POST Film valide avec support | 201, film visible de tous |
| T06 | Admin PATCH et DELETE Film | 200 puis 204 |
| T07 | User ajoute ou supprime un support | 403 |
| T08 | GET films avec filtres et pagination | 200, résultats déterministes |
| T09 | User A marque un film vu et note 5 | 200, mon_suivi A = true/5 |
| T10 | User B consulte le même film | mon_suivi B = false/null |
| T11 | User B tente de renseigner utilisateur_id de A | 422, aucun changement de A |
| T12 | User A repasse vu=false | 200, note devient null |
| T13 | Noter sans vu=true | 422 |
| T14 | Admin crée utilisateur | 201, rôle user, password_hash jamais retourné |
| T15 | User crée utilisateur | 403 |
| T16 | Admin crée email déjà présent | 409 |
| T17 | Admin désactive utilisateur A | l'accès suivant de A renvoie 401 |
| T18 | User déconnexion, réutilisation du jeton | 204 puis 401 |
| T19 | Deux suivis simultanés même paire utilisateur+film | un seul document (index unique) |
| T20 | Admin supprime film avec suivis | film et suivis supprimés |
| T21 | Retrait du dernier support | 409, document inchangé |
| T22 | MongoDB arrêté, GET /health | 503 contrôlé |
| T23 | Redémarrage Compose backend, sans `down -v` | comptes/films/suivis conservés |
| T24 | POST HTML sans token CSRF | 400/403 et aucun effet |
| T25 | Port API depuis frontend / PC | autorisé / refusé après filtrage |
| T26 | Flux API ne divulgue jamais password_hash ou jetons | aucune fuite |
| T27 | Anonyme GET profil/fiche | 401 et redirection côté frontend |
| T28 | Expiration réelle d'une session | 401 même si entrée TTL existe |

## Stratégie
- Tests unitaires : validations, permissions, sérialisation BSON → JSON.
- Tests d'intégration : Flask test client, MongoDB de test isolée, index uniques.
- Tests end-to-end : deux comptes et un admin à travers pages Jinja2.
- Tests réseau et sauvegarde : `curl` depuis VM1, persistance volume et sauvegarde.
- Documenter résultats, captures des erreurs contrôlées, et démonstration <= 10 min.

## Définition de terminé
La V2 est prête quand les comptes et rôles fonctionnent, que chaque utilisateur a un suivi
**privé**, que le CRUD catalogue est restreint aux admins, que les tests passent,
que l'application est déployée sur deux VM avec trois conteneurs et que les flux sont documentés.
