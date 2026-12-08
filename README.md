# rt0705-videotheque-api

API Flask + MongoDB (tier données) — projet universitaire RT0705.
VM backend : `10.11.14.76`. Le frontend (autre dépôt / VM `10.11.14.77`) est le seul client
HTTP de cette API.

## Vue d’ensemble

- Contrat : [`docs/openapi.yaml`](docs/openapi.yaml)
- Décisions : [`docs/DECISIONS.md`](docs/DECISIONS.md) · Plan : [`docs/PLAN.md`](docs/PLAN.md)
- Documentation détaillée :
  - [01 Périmètre et rôles](docs/01_perimetre_roles.md)
  - [02 Modèle MongoDB](docs/02_modele_mongodb.md)
  - [03 Contrat REST](docs/03_contrat_rest.md)
  - [04 Règles métier et sécurité](docs/04_regles_metier_securite.md)
  - [05 Architecture et séquences](docs/05_architecture_sequences.md)
  - [06 Plan de tests](docs/06_plan_tests.md)
  - [07 Traçabilité](docs/07_tracabilite.md)
  - [Sécurité (synthèse)](docs/SECURITE.md)

## Production (pull GHCR)

```bash
# Une fois : sudo docker login ghcr.io -u <github-user>
sudo ./scripts/deploy.sh <sha-complet>   # ou latest (enregistre quand même le SHA /health)
sudo ./scripts/deploy.sh --rollback      # SHA précédent immuable uniquement
```

`docker-compose.yml` tire `ghcr.io/iamkylian/rt0705-videotheque-api:${IMAGE_TAG:-latest}`
(sans build ni montage de code). `.deployed_tag` / `.previous_tag` stockent des SHA complets.

## Development (build + bind mounts)

`sudo` efface l’environnement précédent — placer `GIT_SHA` **après** `sudo` :

```bash
sudo GIT_SHA=$(git rev-parse HEAD) docker compose \
  -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

## Certificates (lab CA)

| Fichier | Rôle |
|---|---|
| `lab-ca.crt` | Ancre de confiance (`curl --cacert`, navigateurs) |
| `api.crt` / `api.key` | TLS serveur Gunicorn |
| `frontend.crt` / `frontend.key` | Client mTLS (EKU clientAuth) |
| `web.crt` / `web.key` | TLS serveur nginx (côté frontend) |

```bash
./scripts/gen_lab_certs.sh
./scripts/gen_client_cert.sh
./scripts/gen_web_cert.sh
./scripts/copy_certs_to_frontend.sh
./scripts/refresh_ca_trust.sh   # capath + CRL pour mTLS
```

Clés privées hors Git (`.gitignore`). Modes `600` / ajustements lab pour lecture conteneur
non-root : voir scripts.

## Health

```bash
curl -sS --cacert certs/lab-ca.crt --cert certs/frontend.crt --key certs/frontend.key \
  https://127.0.0.1:5000/health
```

Réponse attendue : `status`, `mongodb`, `version` (`GIT_SHA`).

## Smoke test

Parcours live HTTPS + mTLS (`scripts/smoke_api.py`, bibliothèque standard uniquement).
Mot de passe admin via `SMOKE_ADMIN_PASSWORD` ou `getpass` — jamais en argument CLI.

```bash
# VM backend
SMOKE_ADMIN_PASSWORD='…' python3 scripts/smoke_api.py --admin-email admin@example.test

# Depuis la VM frontend (certs du dépôt serveur)
python3 ~/projects/rt0705-videotheque-api/scripts/smoke_api.py \
  --base-url https://10.11.14.76:5000 \
  --cacert certs/lab-ca.crt --cert certs/frontend.crt --key certs/frontend.key \
  --admin-email admin@example.test
```

Options : `--tmdb`, `--no-color`.

## Documentation API (Swagger)

Swagger UI est **hébergé par le frontend** (`/admin/api-docs`). L’API sert uniquement la
spécification :

```bash
curl -sS --cacert certs/lab-ca.crt --cert certs/frontend.crt --key certs/frontend.key \
  -H "Authorization: Bearer $TOKEN" \
  https://127.0.0.1:5000/api/v1/openapi.yaml | head
```

Après modification du contrat, recopier `docs/openapi.yaml` vers
`rt0705-videotheque-serveur/docs/contract/openapi.yaml` (fichier local, non poussé).

## Tests et qualité

```bash
sudo docker build --target test -t rt0705-api-test . && sudo docker run --rm rt0705-api-test
sudo docker run --rm -v "$PWD":/src -w /src python:3.12-slim sh -c \
  "pip install -q ruff && ruff check ."
```

## Admin bootstrap

```bash
# Mot de passe : getpass, ou ADMIN_PASSWORD=… (jamais --password)
sudo docker compose exec api python -m app.cli_create_admin --email admin@example.test
```
