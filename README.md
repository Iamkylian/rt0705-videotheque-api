# rt0705-videotheque-api

API Flask + MongoDB (tier données) — RT0705.

## Production (pull GHCR)

```bash
# Once: sudo docker login ghcr.io -u <github-user>
sudo ./scripts/deploy.sh latest          # or a full/short Git SHA
sudo ./scripts/deploy.sh --rollback      # previous *SHA* (never the floating tag latest)
```

`docker-compose.yml` uses `ghcr.io/iamkylian/rt0705-videotheque-api:${IMAGE_TAG:-latest}` (no local build, no `./app` mount). After a successful deploy, `.deployed_tag` stores the **full GIT_SHA** from `/health` (never `latest`).

## Development (build + bind mounts)

`sudo` clears prior env vars — put `GIT_SHA` **after** `sudo`:

```bash
sudo GIT_SHA=$(git rev-parse HEAD) docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

## Certificates (lab CA)

| File | Role |
|---|---|
| `lab-ca.crt` | Trust store (curl `--cacert`, browsers) |
| `api.crt` / `api.key` | Gunicorn server TLS |
| `frontend.crt` / `frontend.key` | **mTLS client** (EKU clientAuth) — API calls from the web tier |
| `web.crt` / `web.key` | **nginx server** TLS (EKU serverAuth, SAN `10.11.14.77`) — browsers |

```bash
./scripts/gen_lab_certs.sh
./scripts/gen_client_cert.sh
./scripts/gen_web_cert.sh
./scripts/copy_certs_to_frontend.sh
```

Private keys are generated mode `600`. Bind-mounted keys read by non-root containers may need `chmod 644` (lab) or `chown`/`640`+group on the host.

## Health

```bash
# API (mTLS)
curl -sS --cacert certs/lab-ca.crt --cert certs/frontend.crt --key certs/frontend.key \
  https://127.0.0.1:5000/health
# Frontend nginx (server cert web.crt — never use -k)
curl -sS --cacert certs/lab-ca.crt https://10.11.14.77/health
```

## Documentation API (Swagger)

Swagger UI is **hosted by the frontend** at `/admin/api-docs` (the browser never talks to
the API: firewall + mTLS). The API only serves the raw contract:

```bash
# Admin Bearer token required
curl -sS --cacert certs/lab-ca.crt --cert certs/frontend.crt --key certs/frontend.key \
  -H "Authorization: Bearer $TOKEN" \
  https://127.0.0.1:5000/api/v1/openapi.yaml
```

After changing `docs/openapi.yaml`, copy it to the frontend repo as the local (untracked)
contract file: `rt0705-videotheque-serveur/docs/contract/openapi.yaml`.

## Smoke test

Live HTTPS + mTLS check of the **running** API (`scripts/smoke_api.py`, stdlib only).
Never pass the admin password on the CLI (use `SMOKE_ADMIN_PASSWORD` or an interactive prompt).
TLS verification is always on (no `-k` / insecure mode).

```bash
# VM backend (from this repo)
python3 scripts/smoke_api.py --admin-email admin@example.com
# optional: SMOKE_ADMIN_PASSWORD='…' python3 scripts/smoke_api.py --admin-email …

# VM frontend (certs live under the serveur repo)
cd ~/projects/rt0705-videotheque-serveur
python3 ~/projects/rt0705-videotheque-api/scripts/smoke_api.py \
  --base-url https://10.11.14.76:5000 \
  --cacert certs/lab-ca.crt \
  --cert certs/frontend.crt \
  --key certs/frontend.key \
  --admin-email admin@example.com
```

Add `--tmdb` to exercise `GET /api/v1/tmdb/recherche` (external dependency). Use `--no-color` in CI logs.
