# 06 — Plan de tests

Les tests unitaires / d’intégration API utilisent **pytest + mongomock** (aucune MongoDB
réelle, aucun appel TMDB réseau). Commande image CI / locale :

```bash
sudo docker build --target test -t rt0705-api-test . && sudo docker run --rm rt0705-api-test
```

Compte exact de cas collectés : à vérifier avec
`sudo docker run --rm rt0705-api-test pytest --collect-only -q`
(non exécuté dans la session de rédaction de ce document).

Résultat observé en journal (**J-082**, 2026-12-08) après ajout OpenAPI :

```text
100 passed, 627 warnings in 36.12s
```

Smoke live (**J-080**) : `36 PASS / 0 FAIL`.

## Suites pytest par fichier

| Fichier | Ce qu’il prouve (aperçu) | Identifiants Txx présents |
|---|---|---|
| `test_auth.py` | Login OK, échecs génériques + Argon2 factice, catalogue sans jeton, logout, session expirée | T01, T02, T03, T18, T28 |
| `test_health.py` | `/health` + `version` ; 503 si ping Mongo échoue | T22 |
| `test_films.py` | Droits film/support, pagination, cascade suivis, dernier support | T04–T08, T20, T21 |
| `test_suivi.py` | Suivi privé, rejet `utilisateur_id`, `vu`/`note` | T09–T13 |
| `test_users.py` | CRUD comptes, email dupliqué, désactivation, A15 admin | T14–T17, T26, A15 |
| `test_cli_create_admin.py` | Pas de `--password` ; `ADMIN_PASSWORD` / getpass | — |
| `test_tmdb.py` | Recherche / détail mockés, 403/401/503, champs film TMDB | — |
| `test_moi.py` | Suivis, stats, MDP, export RGPD, suppression, dernier admin | — |
| `test_admin.py` | Stats agrégées, export, reset MDP + révocation sessions | — |
| `test_audit.py` | Événements login/logout/films/users + journal filtré | — |
| `test_audit_ttl.py` | Constante TTL = 180 jours | — |
| `test_totp.py` | Enrôlement, MFA, anti-rejeu, 5 échecs, expiration | — |
| `test_cli_reset_totp.py` | Reset TOTP CLI | — |
| `test_image_tag.py` | Validation tags deploy + gardes rollback | — |
| `test_openapi_spec.py` | Spec admin/user/anonyme/503 + dérive contrat ↔ Flask | — |
| `test_smoke_api.py` | Parse CLI ; pas d’option password/insecure ; rédaction secrets | — |

Les anciens identifiants **T19, T23–T25, T27** de la conception V2 ne figurent plus sous ces
noms dans `tests/` (à vérifier si une couverture équivalente existe sous un autre nom).

## Contrôles CI

Job `quality` : ruff, bandit, pip-audit, gitleaks (historique complet), blocage fichiers clé.
Job `test` : image stage `test`.
Job `build` : image runtime + trivy CRITICAL ; push GHCR sur `main` seulement.

## Smoke test (API réelle)

`scripts/smoke_api.py` : stdlib only, TLS strict + mTLS, parcours admin/user/nettoyage.
Documenté dans le README. Journal **J-080** : `36 PASS / 0 FAIL` sur l’API en service.

## Tests manuels (preuves journal)

| Scénario | Preuve journal |
|---|---|
| PC VPN bloqué sur `:5000` ; frontend OK | J-047, J-048 |
| mTLS : sans cert échoue ; avec cert OK | J-051 |
| Certificat client révoqué (CRL) refusé | J-056, J-071 |
| Rollback SHA immuable (`deploy.sh --rollback`) | J-070, J-073 |
| Gitleaks historique complet | J-076 (18 commits, no leaks) |
| Spec OpenAPI live après deploy | J-084 (`openapi: 3.1.0`) |

`nmap` : mentionné comme test manuel souhaitable dans le sujet / ancienne doc ; **sortie
réelle absente** du journal actuel → à vérifier / capturer si requis pour le rendu.
