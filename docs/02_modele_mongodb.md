# 02 — MongoDB : modèle logique, documents et index

Base : `videotheque`. **Quatre collections** : `films`, `utilisateurs`,
`suivis`, `sessions`. Les identifiants de document sont des ObjectId MongoDB,
transformés en chaînes dans les réponses JSON. Les secrets ne sont jamais sérialisés.

## Relations
```mermaid
erDiagram
  UTILISATEUR ||--o{ SUIVI : renseigne
  FILM ||--o{ SUIVI : concerne
  FILM ||--|{ SUPPORT : contient
  UTILISATEUR ||--o{ SESSION : ouvre
```
Le support est **intégré** au document Film. Une paire
`(utilisateur_id, film_id)` possède **au plus un** document Suivi.
Un même Film peut donc avoir des suivis différents selon les comptes.

## Film : collection `films`
| Champ | Type | Règles |
|---|---|---|
| `_id` | ObjectId | Généré, exposé en `id` string |
| `titre` | String | 1..200 caractères, obligatoire |
| `realisateur` | String/null | null ou 1..120 caractères |
| `annee` | Integer | 1888..année UTC actuelle + 2 |
| `genres` | Array[String] | 0..8 genres uniques, non vides (max 40 caractères) |
| `duree_minutes` | Integer/null | null ou 1..600 |
| `synopsis` | String/null | null ou max 2000 caractères |
| `affiche_url` | String/null | null ou URL HTTPS, max 2048 |
| `supports` | Array[Support] | 1..20 supports, obligatoire |
| `cree_le`, `modifie_le` | DateTime UTC | Générés serveur |

**Attention : `vu` et `note` n'appartiennent plus au Film.** En réponse à un client
authentifié, l'API peut enrichir les films avec `mon_suivi` (voir plus bas),
mais ces données ne sont pas stockées dans la collection `films`.

## Support : sous-document dans Film
| Champ | Type | Règles |
|---|---|---|
| `id` | String UUID v4 | Généré serveur |
| `type` | Enum | `physique` / `numerique` |
| `format` | Enum | Physique : DVD, Blu-ray, Blu-ray 4K, VHS, Autre ; numérique : MP4, MKV, AVI, Autre |
| `emplacement` | String | 1..255 caractères, référence textuelle |

## Utilisateur : collection `utilisateurs`
| Champ | Type | Règles |
|---|---|---|
| `_id` | ObjectId | Généré serveur |
| `email` | String | Obligatoire, normalisé en minuscules, **index unique** |
| `nom_affiche` | String | 1..80 caractères |
| `role` | Enum | `admin` ou `user` ; la création web crée uniquement `user` |
| `password_hash` | String | Dérivé Argon2id ; jamais retourné par l'API |
| `actif` | Boolean | true par défaut, false = connexion interdite |
| `cree_le`, `modifie_le` | DateTime UTC | Générés serveur |

La toute première identité `admin` est provisionnée par un script CLI sécurisé
avec secret fourni hors Git. Une désactivation de compte invalide ses accès,
même si une session n'a pas encore expiré.

## Suivi : collection `suivis`
| Champ | Type | Règles |
|---|---|---|
| `_id` | ObjectId | Généré serveur |
| `utilisateur_id` | ObjectId | Référence à `utilisateurs._id` |
| `film_id` | ObjectId | Référence à `films._id` |
| `vu` | Boolean | false par défaut si aucun suivi n'existe |
| `note` | Integer/null | null ou 1..5 ; note non nulle seulement si vu=true |
| `modifie_le` | DateTime UTC | Généré serveur |

L'absence de document `suivis` pour une paire équivaut à
`{"vu":false,"note":null}`. Au retour de `vu=true` à `vu=false`, la note
est remise à `null`. Les utilisateurs n'envoient **jamais** `utilisateur_id`
dans les routes de suivi : l'API le déduit de la session authentifiée.

## Session : collection `sessions`
| Champ | Type | Règles |
|---|---|---|
| `_id` | ObjectId | Généré serveur |
| `utilisateur_id` | ObjectId | Lien au propriétaire |
| `token_hash` | String | SHA-256 du jeton aléatoire opaque ; **unique**, pas le jeton en clair |
| `expire_le` | DateTime UTC | Expiration à 8 heures, TTL MongoDB |
| `cree_le` | DateTime UTC | Généré serveur |

Au `POST /auth/login`, l'API crée un jeton de session cryptographiquement aléatoire,
stocke seulement son empreinte (`token_hash`) et le renvoie **une seule fois**.
Sur les autres appels, elle vérifie le header `Authorization: Bearer <jeton>`,
la présence du `token_hash`, `expire_le` et l'état `actif` de l'utilisateur.
Au logout, la session est supprimée. Les nettoyages TTL MongoDB pouvant être
asynchrones, la vérification d'expiration est **impérative** à chaque requête.

## Exemple de représentation API (film connecté)
```json
{
  "id": "507f1f77bcf86cd799439011",
  "titre": "Inception",
  "realisateur": "Christopher Nolan",
  "annee": 2010,
  "genres": ["Science-fiction", "Thriller"],
  "duree_minutes": 148,
  "synopsis": "Un spécialiste infiltre les rêves.",
  "affiche_url": null,
  "supports": [
    {"id": "d6dd8f7e-1538-4c49-ae57-c3047c978d95", "type": "physique", "format": "Blu-ray", "emplacement": "Étagère A2"}
  ],
  "cree_le": "2026-11-09T10:00:00Z",
  "modifie_le": "2026-11-09T10:00:00Z",
  "mon_suivi": {"vu": true, "note": 5}
}
```
Pour un autre utilisateur, **le même film** pourrait avoir
`"mon_suivi":{"vu":false,"note":null}`.

## Index et intégrité
- `utilisateurs.email`: unique.
- `suivis`: index composé unique `(utilisateur_id, film_id)`.
- `sessions.token_hash`: unique, `sessions.expire_le`: TTL (`expireAfterSeconds=0`).
- `films`: index `titre`, `annee`, `genres` ; recherche à cadrer avec filtres métier.
- Suppression d'un film : supprimer aussi ses entrées `suivis` ; même stratégie
  transactionnelle ou suppression cohérente documentée avec test de non-régression.
- `utilisateurs` désactivés, pas supprimés en V2 : éviter les références orphelines.
