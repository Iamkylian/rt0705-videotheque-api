# 05 — Architecture et séquences

## VM backend (`rt0705-backend`, `10.11.14.76`)

| Élément | Valeur (code / Compose) |
|---|---|
| Conteneur API | `rt0705-api` — image GHCR `ghcr.io/iamkylian/rt0705-videotheque-api:${IMAGE_TAG}` |
| Conteneur MongoDB | `rt0705-mongodb` — `mongo:7.0.21` |
| Réseau Docker | bridge `rt0705-backend-net` |
| Port publié | **5000** (API HTTPS) ; **27017 non publié** |
| Volumes | `mongodb_data` ; `./certs` → `/certs` (ro) ; `./data` (ro) |
| Commande API | `gunicorn_tls.sh` (TLS + hooks mTLS/CRL) |
| Dev | `docker-compose.dev.yml` : build local + bind-mounts `./app`, `./tests` |

Relation avec la VM frontend (`10.11.14.77`) : seul ce host est autorisé vers `:5000`
(UFW + `DOCKER-USER`). Le frontend conserve le Bearer en session serveur et présente le
certificat client mTLS lorsque `TLS_MTLS=1`.

---

## Séquence 1 — Login admin avec TOTP

Prérequis : compte `role=admin`, `totp_actif=true`, secret Fernet valide.

1. Le frontend envoie `POST /api/v1/auth/login` `{email, mot_de_passe}` (mTLS si actif).
2. L’API vérifie Argon2 ; comme TOTP est actif, elle crée un document `mfa_challenges`
   (TTL 5 min) et répond `200` `{mfa_requis: true, mfa_jeton}` **sans** session.
3. L’utilisateur saisit le code TOTP ; le frontend appelle `POST /api/v1/auth/totp`
   `{mfa_jeton, code}`.
4. L’API vérifie le défi, déchiffre le secret, valide le code (anti-rejeu de fenêtre) ;
   en cas de succès : session 8 h + `access_token` ; en cas d’échec : `INVALID_TOTP`
   (invalidation après 5 échecs).
5. Les appels suivants portent `Authorization: Bearer <access_token>`.

Sans TOTP actif, l’étape 2 émet directement la session (chemin testé dans `test_totp.py`).

---

## Séquence 2 — Consultation du catalogue

1. Utilisateur authentifié : `GET /api/v1/films?q=…&page=1&limit=20&sort=cree_le_desc`.
2. L’API applique filtres (regex échappée, genre, années, type de support, `vu` selon le
   suivi de **l’appelant**) et joint `mon_suivi` par film.
3. `GET /api/v1/films/{id}` renvoie le détail ; le suivi d’un autre utilisateur n’apparaît
   jamais (collection `suivis` séparée).

---

## Séquence 3 — Création d’un film pré-rempli via TMDB

1. Admin : `GET /api/v1/tmdb/recherche?q=…` (token `TMDB_API_TOKEN` côté API uniquement).
2. Admin : `GET /api/v1/tmdb/films/{tmdb_id}` → champs de pré-remplissage (titre, année,
   genres, synopsis, URLs, clé YouTube trailer).
3. Admin : `POST /api/v1/films` avec le corps enrichi (+ au moins un support).
4. Réponse `201` + en-tête `Location` ; événement d’audit `film_create`.
5. Indisponibilité TMDB → `503 TMDB_UNAVAILABLE` (aucun appel réseau dans les tests unitaires :
   client mocké).

---

## Séquence 4 — Déploiement par pull GHCR

Sources : `scripts/deploy.sh`, `docker-compose.yml`, décisions D41–D43.

1. La CI sur `main` construit l’image runtime avec `GIT_SHA=<commit>`, scanne (trivy) et
   pousse `ghcr.io/…/rt0705-videotheque-api:<sha>` et `:latest`.
2. Sur la VM backend (après `docker login` manuel une fois) :
   `sudo ./scripts/deploy.sh <SHA>`.
3. Le script tire l’image, relance Compose, attend l’état **healthy**, lit `/health.version`
   et vérifie la cohérence avec le tag.
4. Écrit `.deployed_tag` = SHA complet de `/health` (jamais l’étiquette flottante `latest`) ;
   bascule l’ancien SHA dans `.previous_tag` lorsque pertinent.
5. Rollback : `sudo ./scripts/deploy.sh --rollback` redéploie `.previous_tag` **uniquement**
   s’il s’agit d’un SHA distinct (refus si vide, `latest` ou égal au déploiement courant).

Dev local (build) :

```bash
sudo GIT_SHA=$(git rev-parse HEAD) docker compose \
  -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```
