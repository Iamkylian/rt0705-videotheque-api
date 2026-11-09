# 03 — Contrat REST — V2 multi-utilisateur

Base : `/api/v1` ; JSON (UTF-8). Tous les endpoints métier sont authentifiés ;
les endpoints d'administration sont autorisés uniquement au rôle `admin`.
Identifiants films et comptes = ObjectId représentés par chaînes de 24 hexadécimaux.
Identifiants supports = UUID v4 texte.

## Authentification
| Méthode | Route | Accès | Requête → Réponse |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Anonyme | `email`, `mot_de_passe` → 200 `access_token`, `expire_le`, `utilisateur` |
| GET | `/api/v1/auth/me` | Connecté | 200 utilisateur public |
| POST | `/api/v1/auth/logout` | Connecté | 204 et révocation du jeton courant |

Toutes les autres requêtes présentent `Authorization: Bearer <access_token>`.
Le frontend conserve ce jeton dans une **session serveur**, pas dans
localStorage ni un champ HTML ; le navigateur reçoit seulement un cookie d'ID de session.
Un login erroné ou compte désactivé → `401 INVALID_CREDENTIALS` sans révéler si l'email existe.

**Exemple de connexion** :
```http
POST /api/v1/auth/login
Content-Type: application/json

{"email":"user@example.test","mot_de_passe":"mot de passe de démonstration"}
```
Réponse 200 (jeton factice non utilisable) :
```json
{"access_token":"EXEMPLE_JETON_ALEATOIRE_NON_VALIDE","token_type":"Bearer",
 "expire_le":"2026-11-09T18:00:00Z",
 "utilisateur":{"id":"507f191e810c19729de860ea","email":"user@example.test","nom_affiche":"Alex","role":"user","actif":true}}
```

## Catalogue commun
| Méthode | Route | Rôle | Résultat |
|---|---|---|---|
| GET | `/api/v1/films` | `user` / `admin` | 200 `{items,pagination}` |
| GET | `/api/v1/films/{film_id}` | `user` / `admin` | 200 `Film` avec `mon_suivi` propre au demandeur |
| POST | `/api/v1/films` | `admin` | 201 `Film` + `Location` |
| PATCH | `/api/v1/films/{film_id}` | `admin` | 200 `Film` actualisé |
| DELETE | `/api/v1/films/{film_id}` | `admin` | 204, suppression des suivis associés |

Filtrage pour GET : `q`, `genre`, `annee_min`, `annee_max`, `type_support`,
`vu=true|false` (le suivi **du demandeur**), `sort`, `page` (défaut 1),
`limit` (défaut 20, max 100). Combinaison AND.
`sort` : `titre_asc`, `titre_desc`, `annee_asc`, `annee_desc`, `cree_le_desc` (défaut).
`items` est un tableau de films comportant `mon_suivi` ; 
`pagination` : `{ "page": 1, "limit": 20, "total": 0, "pages": 0 }`.

La création demande `titre`, `annee` et `supports` non vide ; **aucun champ `vu`
ni `note` n'est accepté** dans FilmCreate et FilmPatch.

## Supports du catalogue
| Méthode | Route | Rôle | Résultat |
|---|---|---|---|
| GET | `/api/v1/films/{film_id}/supports/{support_id}` | `user` / `admin` | 200 Support |
| POST | `/api/v1/films/{film_id}/supports` | `admin` | 201 Support |
| PATCH | `/api/v1/films/{film_id}/supports/{support_id}` | `admin` | 200 Support |
| DELETE | `/api/v1/films/{film_id}/supports/{support_id}` | `admin` | 204 ; dernier support → 409 |

## Suivi personnel
| Méthode | Route | Rôle | Résultat |
|---|---|---|---|
| GET | `/api/v1/films/{film_id}/mon-suivi` | `user` / `admin` | 200 `{vu,note}` |
| PATCH | `/api/v1/films/{film_id}/mon-suivi` | `user` / `admin` | 200 `{vu,note}` |

PATCH accepte **uniquement** `vu` et `note`, au moins un champ.
Exemple `{"vu":true,"note":4}` puis `{"vu":false}` (qui remet `note` à null).
Le compte est déterminé par le jeton, jamais par un `user_id` fourni par le client.

## Gestion des comptes
| Méthode | Route | Rôle | Résultat |
|---|---|---|---|
| GET | `/api/v1/admin/utilisateurs` | `admin` | 200 `{items}` sans secrets |
| POST | `/api/v1/admin/utilisateurs` | `admin` | 201 nouvel utilisateur (`role=user`) |
| PATCH | `/api/v1/admin/utilisateurs/{user_id}` | `admin` | 200 modifie `nom_affiche` ou `actif` |

La création requiert `email`, `nom_affiche`, `mot_de_passe` (au moins 12 caractères).
Aucun endpoint web ne permet de donner le rôle `admin` ou de lire le hash du mot de passe.
Les comptes désactivés perdent accès dès la vérification suivante.

## Technique et erreurs
`GET /health` : 200 si API et MongoDB sont disponibles, 503 autrement ; réponse minimale.
Erreur JSON uniforme :
```json
{"error":{"code":"FORBIDDEN","message":"Accès refusé","details":[]}}
```
- 400 : identifiant / paramètres incorrects ou JSON mal formé ; 401 : absence de session,
  jeton inconnu, expiré ou désactivé ; 403 : rôle insuffisant ; 404 : ressource absente ;
  409 : conflit métier (email existant, dernier support) ; 415 : type non JSON ;
  422 : validation ; 503 : dépendance indisponible.
- Jamais de mot de passe, hash ou jeton dans les logs, les films, les messages d'erreur
  ou les réponses autres que celle de connexion.
- Les POST/PATCH/DELETE HTML passent par des formulaires protégés CSRF côté frontend.
