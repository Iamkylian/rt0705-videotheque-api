# 03 — Contrat REST

Base URL (lab) : `https://10.11.14.76:5000`. Préfixe métier : `/api/v1`. JSON UTF-8 sauf
`GET /api/v1/openapi.yaml` (`application/yaml`). Authentification : Bearer opaque
(`Authorization: Bearer …`), schéma `bearerAuth` dans OpenAPI.

**Source de vérité** : `docs/openapi.yaml`. Consultation interactive : page Swagger du
frontend `/admin/api-docs` (le navigateur ne joint pas l’API ; le frontend proxyfie la
spec admin).

## Format d’erreur

Uniforme via `app/errors.error_response` :

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation échouée",
    "details": [{"field": "annee", "issue": "invalid"}]
  }
}
```

## Codes d’erreur métier (principaux)

| Code | HTTP typique | Signification |
|---|---|---|
| `UNAUTHORIZED` | 401 | Jeton absent / invalide / expiré |
| `INVALID_CREDENTIALS` | 401 | Login ou mot de passe incorrect (corps uniforme) |
| `INVALID_MFA` | 401 | Défi MFA invalide ou expiré |
| `INVALID_TOTP` | 401 | Code TOTP incorrect |
| `FORBIDDEN` | 403 | Rôle insuffisant (ou désactivation d’admin) |
| `NOT_FOUND` | 404 | Ressource absente |
| `EMAIL_EXISTS` | 409 | E-mail déjà utilisé |
| `LAST_SUPPORT` | 409 | Suppression du dernier support d’un film |
| `CONFLICT` | 409 | Ex. dernier admin, enrôlement TOTP absent |
| `VALIDATION_ERROR` | 422 | Liste blanche / bornes / règles métier |
| `UNSUPPORTED_MEDIA_TYPE` | 415 | `Content-Type` non JSON |
| `BAD_REQUEST` | 400 | Paramètres ou identifiant invalide |
| `TMDB_UNAVAILABLE` | 503 | Service TMDB injoignable / timeout |
| `TOTP_UNAVAILABLE` | 503 | Clé Fernet / config TOTP manquante |
| `SPEC_UNAVAILABLE` | 503 | Fichier OpenAPI illisible |

## Pagination, filtres et tri (films)

`GET /api/v1/films` (`app/routes/films.py`) :

| Paramètre | Défaut / bornes |
|---|---|
| `page` | 1 (≥ 1) |
| `limit` | 20 (1–**100**) |
| `q` | recherche regex **échappée** sur titre, réalisateur, synopsis (≤ 100 car.) |
| `genre` | égalité exacte |
| `annee_min` / `annee_max` | entiers |
| `type_support` | `physique` \| `numerique` |
| `vu` | booléen ; filtre sur le suivi **de l’appelant** |
| `sort` | `titre_asc`, `titre_desc`, `annee_asc`, `annee_desc`, `cree_le_desc` (défaut) |

Réponse : `{ items, pagination: { page, limit, total, pages } }`.

Journal admin : `GET /api/v1/admin/journal?evenement=&page=` ; taille de page fixe
`JOURNAL_PAGE_SIZE = 20` (`app/audit.py`).

## Tableau des endpoints

Rôle : **A** anonyme · **U** authentifié · **Ad** admin.

| Méthode | Chemin | Rôle | Codes de retour principaux |
|---|---|---|---|
| GET | `/health` | A | 200, 503 (Mongo down, schéma `HealthStatus`) |
| GET | `/api/v1` | A | 200 `{name, version, status}` |
| GET | `/api/v1/openapi.yaml` | Ad | 200 YAML, 401, 403, 503 `SPEC_UNAVAILABLE` |
| POST | `/api/v1/auth/login` | A | 200 session ou `{mfa_requis, mfa_jeton}` ; 401 `INVALID_CREDENTIALS` ; 422 |
| POST | `/api/v1/auth/totp` | A | 200 session ; 401 `INVALID_MFA` / `INVALID_TOTP` ; 503 `TOTP_UNAVAILABLE` |
| GET | `/api/v1/auth/me` | U | 200, 401 |
| POST | `/api/v1/auth/logout` | U | 204, 401 |
| GET | `/api/v1/films` | U | 200, 400, 401 |
| POST | `/api/v1/films` | Ad | 201 + `Location`, 401, 403, 422 |
| GET | `/api/v1/films/{film_id}` | U | 200, 400, 401, 404 |
| PATCH | `/api/v1/films/{film_id}` | Ad | 200, 400, 401, 403, 404, 422 |
| DELETE | `/api/v1/films/{film_id}` | Ad | 204, 400, 401, 403, 404 |
| POST | `/api/v1/films/{film_id}/supports` | Ad | 201, 401, 403, 404, 422 |
| GET | `/api/v1/films/{film_id}/supports/{support_id}` | U | 200, 401, 404 |
| PATCH | `/api/v1/films/{film_id}/supports/{support_id}` | Ad | 200, 401, 403, 404, 422 |
| DELETE | `/api/v1/films/{film_id}/supports/{support_id}` | Ad | 204, 401, 403, 404, 409 `LAST_SUPPORT` |
| GET | `/api/v1/films/{film_id}/mon-suivi` | U | 200, 401, 404 |
| PATCH | `/api/v1/films/{film_id}/mon-suivi` | U | 200, 401, 404, 422 (`requires_vu_true`) |
| GET | `/api/v1/admin/statistiques` | Ad | 200, 401, 403 |
| GET | `/api/v1/admin/journal` | Ad | 200, 400, 401, 403 |
| GET | `/api/v1/admin/export/films` | Ad | 200, 401, 403 |
| GET | `/api/v1/admin/utilisateurs` | Ad | 200, 401, 403 |
| POST | `/api/v1/admin/utilisateurs` | Ad | 201, 401, 403, 409 `EMAIL_EXISTS`, 422 |
| PATCH | `/api/v1/admin/utilisateurs/{user_id}` | Ad | 200, 401, 403, 404, 422 |
| POST | `/api/v1/admin/utilisateurs/{user_id}/mot-de-passe` | Ad | 204, 401, 403, 404, 422 |
| GET | `/api/v1/moi/suivis` | U | 200, 401 |
| GET | `/api/v1/moi/statistiques` | U | 200, 401 |
| POST | `/api/v1/moi/mot-de-passe` | U | 204, 401, 422 |
| GET | `/api/v1/moi/export` | U | 200, 401 |
| DELETE | `/api/v1/moi` | U | 204, 401, 409, 422 |
| POST | `/api/v1/moi/totp/enrolement` | Ad | 200, 401, 403, 503 |
| POST | `/api/v1/moi/totp/activation` | Ad | 204, 401, 403, 409, 422, 503 |
| GET | `/api/v1/tmdb/recherche` | Ad | 200, 400, 401, 403, 503 `TMDB_UNAVAILABLE` |
| GET | `/api/v1/tmdb/films/{tmdb_id}` | Ad | 200, 401, 403, 404, 503 |

Toute divergence détectée doit faire échouer
`tests/test_openapi_spec.py::test_contract_matches_flask_routes`.
