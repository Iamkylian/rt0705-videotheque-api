# 04 — Règles métier et sécurité

## Règles métier (validation et routes)

Sources principales : `app/validation.py`, `app/routes/films.py`, `app/routes/moi.py`,
`app/routes/admin_users.py`.

| Règle | Comportement |
|---|---|
| Liste blanche | Champ inconnu → `422 VALIDATION_ERROR` (`issue: unknown`) |
| Mot de passe | Longueur ≥ **12** (création, changement, reset admin) |
| Note et `vu` | Une note non nulle exige `vu=true` (`issue: requires_vu_true`) |
| `vu=false` | Efface automatiquement la note |
| Dernier support | `DELETE` → `409 LAST_SUPPORT` |
| Suppression film | Supprime aussi les documents `suivis` du film |
| Recherche `q` | Motif regex passé par `re.escape` (pas d’injection de motif) |
| Pagination | `limit` ∈ [1, **100**] |
| Admin non désactivable | `PATCH` `actif:false` sur `role=admin` → `403` |
| Dernier admin | `DELETE /moi` → `409` |
| Sessions au changement MDP | `POST /moi/mot-de-passe` révoque les **autres** sessions |
| Reset MDP admin | Révoque **toutes** les sessions du compte cible |
| Stats admin | Agrégats uniquement (pas de notes individuelles) — D14 |

## Sécurité de l’API

### Authentification et mots de passe

- **Argon2id** via `argon2-cffi` (`app/security.py`).
- Jeton de session **opaque** (`secrets.token_urlsafe(32)`), stocké uniquement en
  **SHA-256** (`token_hash`) ; TTL applicatif **8 h**.
- Échec de login **uniforme** (même code / message) pour e-mail inconnu, compte inactif ou
  mauvais mot de passe ; exécution systématique d’Argon2 sur un hash factice module-level
  (anti-énumération par timing — D23, `app/routes/auth.py`).

### MFA TOTP (admins)

- Secret chiffré **Fernet** (`TOTP_ENC_KEY`) ; QR SVG généré localement.
- Login admin avec `totp_actif` : réponse `{mfa_requis: true, mfa_jeton}` (aucun droit) ;
  validation via `POST /auth/totp`.
- Défi MFA : TTL **5 min** ; **5** échecs → invalidation du jeton (`MFA_MAX_FAILURES`).
- Anti-rejeu : mémorisation de `totp_last_window`.

### Autorisation (RBAC)

- `require_auth` / `require_role("admin")` sur chaque route métier (`app/auth.py`).
- Le frontend n’est jamais une source de confiance pour le rôle (D22).

### Audit

- Collection `audit` : événements de sécurité **sans** mot de passe, jeton ni secret TOTP
  (`app/audit.py`, `serialize_audit`).
- Rétention TTL **180 jours** (CNIL n° 2021-122).

### Transport et identité machine

- TLS serveur : Gunicorn + `app/gunicorn_tls_conf.py` ; `minimum_version = TLSv1_2`.
- mTLS optionnel (`TLS_MTLS=1`) : certificat client exigé ; CRL via `capath`
  (`scripts/refresh_ca_trust.sh`, `VERIFY_CRL_CHECK_LEAF`).
- Certificats lab : CA, `api.crt`/`api.key`, client `frontend.*`, serveur web distinct côté FE
  (D29) — générés par `scripts/gen_*.sh`, **hors Git**.

### Pare-feu

- UFW **et** chaîne `DOCKER-USER` : TCP/5000 accepté depuis `10.11.14.77` uniquement
  (`scripts/setup_persistent_firewall.sh`, `scripts/restore_api_firewall.sh`, D06).
- Les ports publiés par Docker contournent UFW seul : d’où la double protection.

### Conteneur et secrets

- Image runtime : utilisateur système non-root `app` (`Dockerfile`).
- Secrets uniquement dans `.env` (non versionné) ; noms documentés dans `.env.example`
  (`MONGO_*`, `TMDB_API_TOKEN`, `TOTP_ENC_KEY`, `TLS_*`, …).
- Healthcheck Mongo **sans** identifiants dans `docker inspect` (ping anonyme).

### CI (`.github/workflows/ci.yml`)

| Contrôle | Détail |
|---|---|
| ruff | `ruff check .` |
| bandit | `bandit -r app -ll` |
| pip-audit | `pip-audit -r requirements.txt` |
| gitleaks | image `gitleaks:v8.24.3`, historique **complet** (`fetch-depth: 0`) |
| Blocage clés | `git ls-files` sur `certs/`, `*.key`, `*.pem`, `*.p12` |
| tests | `docker build --target test` |
| trivy | sévérité CRITICAL sur l’image runtime |
| GHCR | push `<sha>` et `:latest` uniquement sur `push` vers `main` |
