# 07 — Traçabilité : sujet RT0705 → livrables

| Consigne du sujet | Modélisation / preuve prévue |
|---|---|
| Définir les fonctionnalités | `01_perimetre_roles.md`, F01–F10 et droits par rôle |
| Identifier acteurs et interactions | `01_perimetre_roles.md`, `05_architecture_sequences.md` |
| Définir objets / types | `02_modele_mongodb.md`, `schemas/*.json` |
| Modèle d'exécution et échanges | `05_architecture_sequences.md`, diagrammes Mermaid |
| Trois tiers web | PC navigateur, VM1 présentation, VM2 API+MongoDB |
| Architecture d'accès aux données, REST | `03_contrat_rest.md`, `openapi.yaml` |
| Échanges JSON | Contrat, schémas, exemples sans secrets |
| Pages et scripts frontend | Docs du dépôt serveur |
| Deux conteneurs Flask | Un sur VM1, un sur VM2 ; MongoDB ajoute un troisième conteneur |
| Démonstrations de démarrage HTML/Jinja/JSON | À implémenter et tester en première phase frontend |
| Volume partagé hôte pour code Flask | À prévoir pour la phase exercice/developpement |
| Tests REST avec curl/Python | `06_plan_tests.md` et scripts tests à écrire |
| Création coordonnée de deux conteneurs Flask | Script de déploiement SSH à produire après intégration |
| Vidéo de démonstration | Scénario de démonstration à préparer |

**Écarts assumés** : le sujet initial mentionne un fichier JSON ; l'enseignant
a explicitement autorisé MongoDB. L'ajout de comptes `admin` / `user` et du
suivi personnel est un **choix de projet**, pas une exigence littérale du sujet.
Les détails de sécurité et d'OpenAPI sont des améliorations de conception.
