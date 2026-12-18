# Propositions de l'équipe Sécurité pour contracts/CHANGES.md

À recopier dans `contracts/CHANGES.md` et à valider avec l'équipe Backend. Rien n'est appliqué tant que ce n'est pas accepté.

## CP-SEC-01 — Corps de `POST /api/auth/login` — **intégré** dans `contracts/openapi.yaml`

Le §4.3 donne la réponse `{access_token, role}` mais pas la requête.
Proposition : `{"username": "string", "password": "string"}`, en JSON.
Réponse d'échec identique pour un compte inconnu et un mauvais mot de passe : `401 {"error": {"code": "invalid_credentials", "message": "Identifiants invalides"}}`.

## CP-SEC-02 — Contenu du JWT

- Algorithme : HS256 uniquement, liste blanche au décodage (`alg=none` refusé).
- Claims : `sub` (nom du compte), `role` (`viewer` | `analyst` | `admin`), `iat`, `exp`.
- Durée de vie : 30 minutes.
- Le rôle est lu uniquement dans le jeton signé, jamais dans la requête.

## CP-SEC-03 — Codes d'erreur d'autorisation

- `401 unauthenticated` : jeton absent, invalide ou expiré.
- `403 forbidden` : rôle insuffisant. Le rôle est vérifié **avant** la recherche de l'objet, pour qu'un viewer ne puisse pas savoir si une décision existe.
- `429 rate_limited` : limitation de débit sur `/auth/login` et `/sim/*`.

## CP-SEC-04 — Principe des quatre yeux (SEC-03)

`RuleProposal` reçoit deux champs optionnels : `proposed_by` (agent ou compte auteur de la proposition ou du dernier changement) et `approved_by` (analyste qui a validé). `/rules/{id}/approve` refuse (`403 self_approval`) quand l'utilisateur est l'auteur. L'événement `rule.deployed` porte `approved_by`, donc le journal dit qui a déployé.

## CP-SEC-05 — Isolation de la vérité terrain

`ground_truth` dans un fichier SQLite séparé (`GROUND_TRUTH_DB_PATH=data/ground_truth.db` dans `.env.example`), ouvert seulement par `backend/sim/` et le calcul des métriques.

## CP-SEC-06 — Journal à clé et ancre externe (SEC-02)

Ajouter à `.env.example` : `LEDGER_KEY=` (≥ 32 octets aléatoires, obligatoire hors dev) et `LEDGER_ANCHOR_PATH=data/ledger_head.json`. Le hash devient `HMAC-SHA-256(LEDGER_KEY, prev_hash || ts || type || payload)`. `/ledger/verify` garde la même réponse `{valid, length, broken_at?}` et ajoute `broken_at = length + 1` quand la chaîne est plus courte que l'ancre.

## CP-SEC-07 — Routes de simulation réservées à dev et demo (SEC-07)

Le §4.3 garde `/sim/*`, mais le serveur ne les monte que si `APP_ENV ∈ {dev, demo}`. Ailleurs : 404. Chaque `/sim/reset` est journalisé avant de vider les tables.

## CP-SEC-08 — Garde-fous de configuration (SEC-11, SEC-14)

Hors `APP_ENV=dev`, l'API refuse de démarrer si `JWT_SECRET` vaut `change-me` ou fait moins de 32 caractères. `FRONTEND_ORIGIN=*` est toujours refusé.
