# 04 — Règles métier, permissions, sécurité

## Film et Support
- M01 : création Film = `titre` non vide, `annee` entier 1888..année courante+2,
  et de 1 à 20 supports ; le serveur génère les dates et IDs.
- M02 : `titre` 1..200, `realisateur` <=120 ou null, 0..8 genres uniques 1..40,
  durée 1..600 ou null, synopsis <=2000 ou null, affiche HTTPS ou null.
- M03 : Support : type physique/numérique et format cohérent ; emplacement 1..255.
- M04 : supprimer le dernier support séparément est interdit (`409 LAST_SUPPORT`).
- M05 : Film, ses supports et tous les suivis associés sont supprimés lors de DELETE Film.
- M06 : `vu` et `note` **n'appartiennent pas** au Film ; ils n'existent que dans `suivis`.
- M07 : `mon_suivi` vaut `vu=false,note=null` si aucun suivi enregistré.
- M08 : noter requiert `vu=true` ; `vu=false` efface automatiquement la note.
- M09 : patch sur Film n'accepte pas `supports`, `vu`, `note` ni champs techniques.
- M10 : toutes les règles sont revalidées après fusion du PATCH avec l'existant.

## Comptes, confidentialité, sessions
- A01 : compte unique par email normalisé en minuscules (index unique MongoDB).
- A02 : `admin` provisionné par CLI ; création web réservée aux admins et crée `user`.
- A03 : seulement admin crée/modifie/supprime des fiches et supports.
- A04 : `user` et `admin` lisent le catalogue et modifient uniquement **leur** suivi.
- A05 : API refuse tout `utilisateur_id` fourni dans le payload de suivi ;
  résout l'identité à partir du jeton serveur.
- A06 : pas d'accès aux suivis d'autres comptes via endpoints ou réponses.
- A07 : les mots de passe sont hashés avec **Argon2id** (sel inclus dans le hash),
  jamais en clair ni avec un hash rapide non conçu pour les mots de passe.
- A08 : l'API valide un jeton opaque aléatoire par empreinte SHA-256,
  expiration (8 h) et compte actif. Logout = suppression de session MongoDB.
- A09 : cookies frontend `HttpOnly`, `SameSite=Lax` et `Secure` dès que HTTPS est
  activé. La couche frontend utilise sessions serveur, jeton API non accessible au JS.
- A10 : protection CSRF sur les formulaires HTML ; vérification des droits
  **dans l'API** même si le bouton admin est caché côté frontend.
- A11 : refus par défaut : anonyme → 401 ; authentifié non autorisé → 403.
- A12 : connexion : erreurs identiques pour email absent, mot de passe faux et compte désactivé.
- A13 : jamais de mot de passe, jeton, hash dans les logs, documents JSON publics ou Git.
- A15 : empêcher la désactivation du compte administrateur depuis le formulaire de gestion des `user` ; aucune élévation de rôle depuis l’API publique.
- A14 : limiter les tentatives de connexion (rate limiting persistant si exposition hors lab) ;
  le réseau du laboratoire et le filtrage ne dispensent pas des contrôles applicatifs.

## MongoDB et Docker
- MongoDB port `27017` non publié sur l'hôte ; uniquement réseau Compose interne.
- Compte MongoDB applicatif à privilèges minimaux, mot de passe dans `.env` non versionné.
- API accessible depuis le frontend uniquement (filtrage réseau Docker-compatible à tester).
- Données dans volume Docker nommé ; backup/restore à documenter.
- Sans HTTPS, le mot de passe et les jetons transitent en HTTP **sans confidentialité**.
  Pour un déploiement réel, activer HTTPS pour navigateur→frontend ET TLS pour
  frontend→API (ou un canal privé chiffré). Limiter l'usage HTTP à la maquette VPN.
- Ne pas ajouter `kylian` au groupe docker sans considérer ses privilèges root.

## Validation
- JSON strict et liste blanche de champs ; refuser inconnus et valeurs hors bornes.
- ObjectId / UUID vérifiés avant la requête MongoDB ; regex recherche échappées.
- Messages d'erreur contrôlés ; aucune trace d'exception ni secret exposé au navigateur.
- Opérations sensibles au concurrence : retrait du dernier support, index unique des suivis.
- Une transaction MongoDB multi-documents exige un replica set ; à défaut,
  définir explicitement une stratégie de nettoyage des suivis avec tests de panne
  (ou configurer un replica set mono-nœud dans le laboratoire si souhaité).
