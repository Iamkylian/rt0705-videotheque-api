# rt0705-videotheque-api

API Flask + MongoDB (tier données) — RT0705.

## Production (pull GHCR)

```bash
# Once: sudo docker login ghcr.io -u <github-user>
sudo ./scripts/deploy.sh latest          # or a full/short Git SHA
sudo ./scripts/deploy.sh --rollback      # previous tag
```

`docker-compose.yml` uses `ghcr.io/iamkylian/rt0705-videotheque-api:${IMAGE_TAG:-latest}` (no local build, no `./app` mount).

## Development (build + bind mounts)

`sudo` clears prior env vars — put `GIT_SHA` **after** `sudo`:

```bash
sudo GIT_SHA=$(git rev-parse HEAD) docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

## Health (HTTPS + mTLS)

```bash
curl -sS --cacert certs/lab-ca.crt --cert certs/frontend.crt --key certs/frontend.key \
  https://127.0.0.1:5000/health
```
