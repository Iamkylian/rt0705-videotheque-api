# 05 — Architecture trois tiers et séquences

## Hôtes, conteneurs et frontières
- Navigateur sur PC Linux via VPN RemoteLabz : consommateur de HTML.
- Frontend `rt0705-frontend` `10.11.14.77`, conteneur Flask/Jinja2
  (port hôte 8080 **proposé**, non encore configuré).
- Backend `rt0705-backend` `10.11.14.76`, conteneur Flask REST
  (port hôte 5000 **proposé**, limité à la VM frontend) + MongoDB sur réseau Docker privé.
- Pas de nouvelle VM requise ; les **sessions frontend** sont stockées sur la VM frontend,
  sans Redis ; la vérité des sessions API et des comptes reste dans MongoDB.

```mermaid
flowchart TD
    B[Navigateur utilisateur via VPN] -->|HTML / POST formulaire| F[VM1 Flask Jinja2 / session serveur]
    F -->|HTTP JSON + Bearer token / réseau filtré| A[VM2 API REST Flask]
    A -->|Réseau Docker interne| M[(MongoDB)]
    M --> V[(Volume persistant)]
```

## Connexion
```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant W as Frontend Flask
    participant A as API Flask
    participant DB as MongoDB
    U->>W: POST /connexion email + mot_de_passe
    W->>A: POST /api/v1/auth/login JSON
    A->>DB: rechercher utilisateur + vérifier Argon2id
    alt compte actif et identifiants valides
      A->>DB: stocker hash du jeton et expiration
      A-->>W: 200 jeton + rôle + profil
      W->>W: session serveur, cookie HttpOnly
      W-->>U: 303 vers /films
    else échec
      A-->>W: 401 INVALID_CREDENTIALS
      W-->>U: formulaire avec erreur générique
    end
```

## Modification du suivi personnel
```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant W as Frontend Flask
    participant A as API Flask
    participant DB as MongoDB
    U->>W: POST /films/id/mon-suivi avec CSRF
    W->>A: PATCH /api/v1/films/id/mon-suivi + jeton
    A->>A: résout utilisateur_id depuis jeton
    A->>DB: upsert unique (utilisateur_id, film_id)
    DB-->>A: document suivi
    A-->>W: 200 {vu,note}
    W-->>U: 303 vers /films/id
```

## Création de film, autorisation
```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant W as Frontend Flask
    participant A as API Flask
    participant DB as MongoDB
    U->>W: POST /admin/films/nouveau
    W->>A: POST /api/v1/films + jeton
    A->>A: authentification + rôle admin ?
    alt admin et corps valide
      A->>DB: insert_one film
      DB-->>A: _id
      A-->>W: 201 film + Location
    else rôle user
      A-->>W: 403 FORBIDDEN
    end
```

## Déploiement coordonné
Deux projets GitHub et deux fichiers Compose distincts. Le backend Compose
instancie **API + MongoDB**, le frontend Compose instancie Flask/Jinja2.
Démarrer backend d'abord, vérifier `/health`, puis démarrer frontend ; fournir
un script Bash de coordination par SSH dans une étape ultérieure.
`depends_on` ne synchronise pas deux projets sur des hôtes différents.

## Limites et risques explicités
- Le navigateur ne parle pas directement à l'API.
- Port MongoDB non publié ; frontend n'a aucun accès direct à MongoDB.
- L'authentification via HTTP doit rester une démonstration confinée au VPN ;
  la confidentialité des mots de passe/jetons requiert HTTPS/TLS.
- Contrôles d'autorisation côté API obligatoires, même avec pare-feu.
- La route `/health` ne révèle pas les identifiants ou les secrets.
