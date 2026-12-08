# 07 — Traçabilité sujet → implémentation → preuve

Exigences dérivées de `docs/PLAN.md`, `AGENTS.md` et `docs/DECISIONS.md`, confrontées au
code actuel. Les preuves renvoient à des tests automatisés et/ou à des entrées du
`docs/JOURNAL.md` lorsqu’une sortie y figure.

| Exigence | Implémentation | Preuve |
|---|---|---|
| Architecture 2 VM / 3 conteneurs ; Mongo non publié | `docker-compose.yml`, D01–D04 | Inspect Compose ; J-009 (healthcheck sans secret) |
| API REST versionnée, contrat OpenAPI | `docs/openapi.yaml`, blueprints `app/routes/` | `test_openapi_spec` (dérive) ; J-084 |
| RBAC admin / user ; contrôle dans l’API | `app/auth.py`, routes | `test_films` T04/T07 ; `test_users` T15 |
| Premier admin par CLI sans MDP en argv | `app/cli_create_admin.py` | `test_cli_create_admin` |
| Argon2id + jetons opaques SHA-256, session 8 h | `app/security.py` | `test_auth` T01/T28 |
| Anti-énumération timing login | `app/routes/auth.py` | `test_auth` T02 ; J-002/J-003 |
| Suivi privé `suivis` | `app/routes/films.py` mon-suivi | `test_suivi` T09–T13 |
| Supports embarqués ; dernier support protégé | `validation` + `delete_support` | `test_films` T21 |
| TMDB côté API uniquement | `app/tmdb.py`, routes tmdb | `test_tmdb` ; D30 |
| Espace personnel / RGPD | `app/routes/moi.py` | `test_moi` ; D35 |
| Stats admin agrégées | `app/routes/admin.py` | `test_admin` ; D14 |
| Journal d’audit TTL 180 j (CNIL 2021-122) | `app/audit.py`, `app/db.py` | `test_audit`, `test_audit_ttl` ; J-058 |
| TOTP admins (Fernet, QR, anti-rejeu) | `app/totp_service.py`, auth/moi | `test_totp` ; J-041 |
| TLS ≥ 1.2, mTLS optionnel, CRL | `gunicorn_tls_conf.py`, scripts certs | J-045, J-051, J-056 |
| Pare-feu UFW + DOCKER-USER (`.77` seul) | `scripts/*firewall*` | J-047, J-048 |
| Image non-root + GIT_SHA /health | `Dockerfile`, `app/__init__.py` | `test_health` ; J-005 |
| CI qualité + gitleaks historique + trivy + GHCR | `.github/workflows/ci.yml` | J-037, J-076 |
| Deploy pull immuable + rollback SHA | `scripts/deploy.sh` | `test_image_tag` ; J-070, J-084 |
| Tester l’API (script / curl) | `scripts/smoke_api.py` | `test_smoke_api` ; J-080 |
| Swagger via frontend | `GET /api/v1/openapi.yaml` | `test_openapi_spec` ; J-084 |
| Conteneur / secrets hors dépôt | `.gitignore`, `.env.example` | CI block keys ; gitleaks |

## Points signalés « à vérifier »

1. Nombre exact de tests collectés (`pytest --collect-only -q`) — non relancé ici ; journal
   J-082 indique **100 passed**.
2. Couverture explicite des anciens cas **T19, T23–T25, T27** sous ces identifiants : absents
   des noms de tests actuels.
3. Preuve `nmap` du filtrage port 5000 : non présente dans le journal (timeout curl PC documenté
   en J-048).
