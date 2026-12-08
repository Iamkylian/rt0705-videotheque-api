# 01 — Périmètre, acteurs et rôles

## Objet

API REST multi-utilisateur d’une vidéothèque partagée (films physiques et numériques
**référencés**, sans stockage ni lecture de fichiers vidéo). Ce dépôt constitue le **tier
données** (Flask + MongoDB) sur la VM `rt0705-backend` (`10.11.14.76`). Le navigateur ne
joint jamais l’API : seul le frontend (`10.11.14.77`) l’appelle en HTTPS JSON + Bearer
(éventuellement mTLS).

Source de vérité du contrat HTTP : `docs/openapi.yaml`.

## Acteurs et rôles

| Rôle | Création | Droits principaux |
|---|---|---|
| Anonyme | — | `/health`, `GET /api/v1`, `POST /auth/login`, `POST /auth/totp` |
| `user` | Créé par un admin via `POST /api/v1/admin/utilisateurs` | Consulter le catalogue, gérer son suivi et son compte (`/moi/...`) |
| `admin` | Premier compte via CLI ; pas de création d’admin par l’API web | Tout le périmètre `user` + catalogue, comptes, stats, journal, TMDB, OpenAPI |

Règles vérifiées dans le code :

1. **Désactivation d’admin interdite** : `PATCH /api/v1/admin/utilisateurs/{id}` avec
   `actif: false` sur un compte `role=admin` → `403 FORBIDDEN`
   (`app/routes/admin_users.py`, règle A15).
2. **Dernier admin actif** : `DELETE /api/v1/moi` → `409 CONFLICT` si le demandeur est le
   dernier administrateur actif (`app/routes/moi.py`).
3. **Premier admin** : `python -m app.cli_create_admin` ; le mot de passe n’est **jamais**
   passé en argument CLI (`getpass` ou variable d’environnement `ADMIN_PASSWORD`) —
   `app/cli_create_admin.py`.
4. L’API de création de compte n’émet que des rôles `user`
   (`app/routes/admin_users.py`).

## Outils CLI

| Module | Rôle |
|---|---|
| `python -m app.cli_create_admin` | Crée le premier (ou un) administrateur |
| `python -m app.cli_seed_films` | Importe un catalogue JSON d’exemple dans MongoDB |
| `python -m app.cli_reset_totp --email …` | Réinitialise l’enrôlement TOTP d’un admin (secours) |

## Matrice des droits (endpoints)

Légende : **A** = anonyme ; **U** = authentifié (`user` ou `admin`) ; **Ad** = `admin` seul.
Les cases vides indiquent un refus attendu (`401` si non authentifié, `403` si mauvais rôle).

| Méthode | Chemin | A | U | Ad |
|---|---|---|---|---|
| GET | `/health` | oui | oui | oui |
| GET | `/api/v1` | oui | oui | oui |
| GET | `/api/v1/openapi.yaml` | | | oui |
| POST | `/api/v1/auth/login` | oui | oui | oui |
| POST | `/api/v1/auth/totp` | oui | oui | oui |
| GET | `/api/v1/auth/me` | | oui | oui |
| POST | `/api/v1/auth/logout` | | oui | oui |
| GET | `/api/v1/films` (+ détail, supports GET, mon-suivi) | | oui | oui |
| POST/PATCH/DELETE | `/api/v1/films…` (écriture catalogue) | | | oui |
| GET/POST/PATCH | `/api/v1/admin/…` | | | oui |
| GET/POST/DELETE | `/api/v1/moi/…` (sauf TOTP) | | oui | oui |
| POST | `/api/v1/moi/totp/enrolement` et `/activation` | | | oui |
| GET | `/api/v1/tmdb/…` | | | oui |

Détail exhaustif des codes HTTP : `docs/03_contrat_rest.md` et `docs/openapi.yaml`.

## Fonctionnalités couvertes

- Authentification Bearer (session opaque 8 h) et MFA TOTP pour les admins enrôlés.
- Catalogue films / supports ; suivi personnel `vu` / `note`.
- Espace personnel : statistiques, export RGPD, changement de mot de passe, suppression de compte.
- Administration : utilisateurs, stats agrégées, export catalogue, journal d’audit, reset MDP.
- Enrichissement TMDB (pré-remplissage, clé côté API uniquement).
- Exposition de la spécification OpenAPI pour Swagger UI hébergé par le frontend.
- TLS (≥ 1.2), mTLS optionnel + CRL, pare-feu UFW + `DOCKER-USER`, déploiement GHCR.

## Hors périmètre

D’après `docs/PLAN.md` et `docs/DECISIONS.md` :

- lecture / streaming vidéo, séries ;
- troisième VM ; MongoDB exposé ou en TLS (réseau Docker privé sur le même hôte) ;
- rôle « contributeur » ; inscription libre publique ;
- exposition de l’API Docker ; self-hosted runner GitHub vers RemoteLabz.
