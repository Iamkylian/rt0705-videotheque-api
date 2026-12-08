# 02 — MongoDB : modèle logique, documents et index

Base applicative : `videotheque` (variable `MONGO_DB_NAME`). Identifiants de document :
ObjectId MongoDB, exposés en chaînes hexadécimales 24 caractères dans le JSON public
(`app/serializers.py`). Les secrets (`password_hash`, secrets TOTP, jetons bruts) ne sont
jamais sérialisés.

**Six collections** : `utilisateurs`, `films`, `suivis`, `sessions`, `mfa_challenges`, `audit`.

## Accès et exposition réseau

- Utilisateur applicatif créé à l’init (`mongo/init/01_create_app_user.sh`) avec le rôle
  MongoDB `readWrite` sur la base `videotheque` (variables `MONGO_APP_USERNAME` /
  `MONGO_APP_PASSWORD`).
- Le service Compose `mongodb` **ne publie pas** le port `27017` sur l’hôte
  (`docker-compose.yml`, commentaire explicite) : accès uniquement via le réseau Docker
  `rt0705-backend-net`.

## Justification embedding vs référence

| Entité | Modélisation | Justification (code / DECISIONS) |
|---|---|---|
| Supports | Sous-documents du film (`supports[]`) | Pas d’existence autonome ; au moins un support par film (D12) |
| Suivis | Collection `suivis` séparée | Suivi **privé** par utilisateur ; unique `(utilisateur_id, film_id)` (D11) |
| Sessions / MFA / audit | Collections dédiées | TTL et cycle de vie distincts du catalogue |

---

## Collection `utilisateurs`

| Champ | Type | Contraintes / notes | Origine |
|---|---|---|---|
| `_id` | ObjectId | Généré MongoDB | insert |
| `email` | string | Normalisé lower ; unique | validation create |
| `nom_affiche` | string | 1–80 caractères | validation |
| `role` | string | `admin` ou `user` | CLI / create (toujours `user` via API) |
| `password_hash` | string | Argon2id ; jamais exposé | `app/security.py` |
| `actif` | bool | Défaut `true` | patch utilisateurs |
| `cree_le` / `modifie_le` | datetime UTC | | routes |
| `totp_actif` | bool | Défaut `false` ; exposé en JSON | serializers |
| `totp_secret_enc` | string | Fernet ; jamais exposé | totp activation |
| `totp_pending_secret_enc` | string | Enrôlement en cours | totp enrôlement |
| `totp_last_window` | int | Anti-rejeu TOTP | auth/totp |

Exemple (sans secret réel) :

```json
{
  "_id": "ObjectId(\"…\")",
  "email": "user@example.test",
  "nom_affiche": "Alice",
  "role": "user",
  "password_hash": "<argon2id-hash>",
  "actif": true,
  "totp_actif": false,
  "cree_le": "2026-12-06T10:00:00Z",
  "modifie_le": "2026-12-06T10:00:00Z"
}
```

## Collection `films`

| Champ | Type | Contraintes | Origine |
|---|---|---|---|
| `titre` | string | 1–200 | validation film |
| `annee` | int | 1888 … année UTC + 2 | validation |
| `realisateur` | string\|null | 1–120 si présent | validation |
| `genres` | string[] | ≤ 8, uniques, 1–40 car. | validation |
| `duree_minutes` | int\|null | 1–600 | validation |
| `synopsis` | string\|null | ≤ 2000 | validation |
| `affiche_url` / `backdrop_url` | string\|null | `https://`, ≤ 2048 | validation |
| `tmdb_id` | int\|null | ≥ 1 | validation / TMDB |
| `bande_annonce_youtube` | string\|null | 11 car. YouTube | validation |
| `supports` | object[] | 1–20 ; voir ci-dessous | validation |
| `cree_le` / `modifie_le` | datetime UTC | | routes |

### Supports embarqués

| Champ | Contraintes |
|---|---|
| `id` | UUID v4 (string), généré serveur |
| `type` | `physique` \| `numerique` |
| `format` | physique : `DVD`, `Blu-ray`, `Blu-ray 4K`, `VHS`, `Autre` ; numérique : `MP4`, `MKV`, `AVI`, `Autre` |
| `emplacement` | string 1–255 |

Exemple film (extrait) :

```json
{
  "titre": "Inception",
  "annee": 2010,
  "genres": ["Science-fiction"],
  "supports": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "type": "physique",
      "format": "Blu-ray",
      "emplacement": "Étagère A2"
    }
  ],
  "tmdb_id": 27205,
  "cree_le": "2026-12-06T10:00:00Z",
  "modifie_le": "2026-12-06T10:00:00Z"
}
```

## Collection `suivis`

| Champ | Type | Notes |
|---|---|---|
| `utilisateur_id` | ObjectId | |
| `film_id` | ObjectId | |
| `vu` | bool | |
| `note` | int\|null | 1–5 ; exige `vu=true` |
| `modifie_le` | datetime UTC | |

Unique composé `(utilisateur_id, film_id)`.

```json
{
  "utilisateur_id": "ObjectId(\"…\")",
  "film_id": "ObjectId(\"…\")",
  "vu": true,
  "note": 4,
  "modifie_le": "2026-12-06T11:00:00Z"
}
```

## Collection `sessions`

| Champ | Type | Notes |
|---|---|---|
| `utilisateur_id` | ObjectId | |
| `token_hash` | string | SHA-256 du jeton opaque ; unique |
| `expire_le` | datetime | TTL MongoDB `expireAfterSeconds=0` ; durée applicative 8 h (`SESSION_TTL`) |
| `cree_le` | datetime | |

```json
{
  "utilisateur_id": "ObjectId(\"…\")",
  "token_hash": "<sha256-hex>",
  "expire_le": "2026-12-06T18:00:00Z",
  "cree_le": "2026-12-06T10:00:00Z"
}
```

## Collection `mfa_challenges`

| Champ | Type | Notes |
|---|---|---|
| `jeton_hash` | string | SHA-256 du `mfa_jeton` ; unique |
| `utilisateur_id` | ObjectId | |
| `expire_le` | datetime | TTL ; durée applicative 5 min (`MFA_TTL`) |
| `echecs` | int | Invalidation du jeton à ≥ 5 (`MFA_MAX_FAILURES`) |
| `cree_le` | datetime | |

```json
{
  "jeton_hash": "<sha256-hex>",
  "utilisateur_id": "ObjectId(\"…\")",
  "expire_le": "2026-12-06T10:05:00Z",
  "echecs": 0,
  "cree_le": "2026-12-06T10:00:00Z"
}
```

## Collection `audit`

| Champ | Type | Notes |
|---|---|---|
| `date` | datetime | TTL 180 jours (`AUDIT_TTL_SECONDS`) ; CNIL n° 2021-122 |
| `evenement` | string | Codes anglais (`login_success`, `user_create`, …) — `app/audit.py` |
| `acteur_id` | string\|null | Identifiant acteur (sérialisé) |
| `cible` | object\|null | Métadonnées sans secret (email, film_id, …) |
| `ip_source` | string\|null | `X-Forwarded-For` ou `remote_addr` |
| `resultat` | string | `success` \| `failure` |

Événements connus : `login_success`, `login_failure`, `logout`, `totp_failure`,
`password_change`, `user_create`, `user_update`, `user_deactivate`, `film_create`,
`film_delete`.

```json
{
  "date": "2026-12-06T10:00:00Z",
  "evenement": "login_success",
  "acteur_id": "…",
  "cible": {"email": "admin@example.test"},
  "ip_source": "10.11.14.77",
  "resultat": "success"
}
```

---

## Index (`app/db.py`)

| Collection | Nom | Clés | Particularité |
|---|---|---|---|
| `utilisateurs` | `uniq_email` | `email` | unique |
| `suivis` | `uniq_utilisateur_film` | `(utilisateur_id, film_id)` | unique |
| `sessions` | `uniq_token_hash` | `token_hash` | unique |
| `sessions` | `ttl_expire_le` | `expire_le` | TTL `expireAfterSeconds=0` (purge à date) |
| `films` | `idx_titre`, `idx_annee`, `idx_genres` | champs homonymes | |
| `audit` | `idx_audit_evenement` | `evenement` | |
| `audit` | `ttl_audit_date` | `date` | TTL **180 jours** (`15552000` s) ; `collMod` si déjà créé |
| `mfa_challenges` | `uniq_mfa_jeton_hash` | `jeton_hash` | unique |
| `mfa_challenges` | `ttl_mfa_expire_le` | `expire_le` | TTL `expireAfterSeconds=0` |

Sous mongomock / sans support TTL, le code retombe sur des index non TTL (`idx_expire_le`,
`idx_audit_date`, `idx_mfa_expire_le`).
