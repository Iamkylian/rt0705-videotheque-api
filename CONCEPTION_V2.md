# RT0705 — Vidéothèque : conception V2 multi-utilisateur

**Décisions validées** : rôles `admin` et `user`, catalogue de films partagé,
référencement des supports physiques et numériques sans hébergement de fichiers vidéo,
suivi de visionnage et note propres à chaque compte. Pas d'historique des visionnages.

## Documents
- [`docs/01_perimetre_roles.md`](docs/01_perimetre_roles.md) : acteurs, cas d'utilisation, matrice des permissions.
- [`docs/02_modele_mongodb.md`](docs/02_modele_mongodb.md) : collections, documents, exemples et index.
- [`docs/03_contrat_rest.md`](docs/03_contrat_rest.md) : API versionnée, paramètres, corps et erreurs.
- [`docs/04_regles_metier_securite.md`](docs/04_regles_metier_securite.md) : invariants, autorisation et sessions.
- [`docs/05_architecture_sequences.md`](docs/05_architecture_sequences.md) : déploiement, diagrammes de séquence.
- [`docs/06_plan_tests.md`](docs/06_plan_tests.md) : tests d'acceptation et sécurité.
- [`docs/07_tracabilite.md`](docs/07_tracabilite.md) : correspondance avec le sujet.
- [`docs/openapi.yaml`](docs/openapi.yaml) : contrat machine-readable OpenAPI 3.1.
- [`schemas/film_create.schema.json`](schemas/film_create.schema.json) : schéma JSON pour création.
- [`schemas/suivi_patch.schema.json`](schemas/suivi_patch.schema.json) : schéma JSON pour suivi personnel.
- [`data/films.sample.json`](data/films.sample.json) : données de démonstration sans secrets.

Ces fichiers définissent un **contrat**, pas encore une application exécutable. L'enseignant a
validé l'emploi de MongoDB à la place du fichier JSON comme stockage principal.
