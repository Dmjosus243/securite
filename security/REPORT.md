# KENGELA — Rapport de sécurité n° 1

**Équipe Sécurité · Prototype Pentanova – données synthétiques**
Périmètre : notre dépôt et notre application en local uniquement (application construite en mémoire, ou API sur localhost:8000). Aucune cible extérieure, aucun test de charge (limitation de débit vérifiée avec 20 requêtes).

Code testé : `pentanova-back_end/backend/` (API, sim, db, bus). `backend/agents/`, `backend/core/`, `backend/llm/` et `frontend/` ne sont pas encore livrés : les tests correspondants s'activent seuls dès que ces dossiers existent.

## Comment lire ce rapport

- **Gravité.** *Critique* : bloque le gel des fonctionnalités à H+20 (accès N3 sans rôle, fuite de vérité terrain, journal falsifiable sans détection). *Haute* : contournement d'un contrôle bancaire. *Moyenne* : affaiblit un contrôle. *Basse* : hygiène.
- **Statut.** *Ouvert (conception)* : relevé à la lecture, pas encore prouvé par un test. *Ouvert* : prouvé par un test qui échoue. *Corrigé* : correctif fusionné. *Vérifié* : le test passe.
- **Preuve.** Chaque ligne renvoie au test pytest qui la démontre. Commande unique : `pytest tests/security -q` (ou `security/run_all.ps1` pour tous les outils).

## Résultat de la campagne (18/12/2026)

`pytest tests/security -q` → **17 échecs, 107 réussites, 18 skips** (en attente des agents, du frontend et de semgrep).
bandit : aucun résultat de sévérité haute. pip-audit : 2 vulnérabilités sans correctif publié (SEC-06).

> **Bloquant pour le gel H+20 : SEC-09.** Les identifiants d'événements révèlent la vérité terrain à 100 %.

## Niveau de sécurité : moyen, pas prêt pour le gel

**Verdict.** Le contrôle d'accès est solide : rôles, jetons, WebSocket, SQL et validation humaine N3 ont résisté à toutes nos attaques. En revanche, **l'intégrité des preuves présentées au jury n'est pas garantie**. La vérité terrain fuit par les identifiants (SEC-09), le journal peut être réécrit par un initié (SEC-02), et la configuration hors dev accepte des réglages dangereux (SEC-07, SEC-11 à SEC-14). Tant que SEC-09 est ouvert, le prototype **ne doit pas être gelé**. Une fois SEC-09, SEC-02, SEC-07 et SEC-11 corrigés, le niveau deviendrait **bon pour un prototype de hackathon**.

Ce niveau ne vaut que pour le code livré (API, simulation, base de données, bus). Les agents, la passerelle LLM et le frontend restent à évaluer : ce sont eux qui portent les risques d'injection de prompt et de XSS.

| # | Domaine (checklist §12) | Niveau | Raison |
|---|---|---|---|
| 1 | Authentification et autorisation | 🟠 Partiel | Jetons et rôles corrects ; mais `/sim/*` reste actif hors dev (SEC-07) et le secret JWT par défaut est accepté (SEC-11) |
| 2 | WebSocket | 🟢 Bon | Jeton et origine imposés ; jeton dans l'URL accepté par contrat (SEC-08) |
| 3 | Injection SQL | 🟢 Bon | Requêtes paramétrées partout ; aucune charge ne passe |
| 4 | XSS | 🟠 Partiel | Côté API, rien n'est renvoyé dans les erreurs, mais `nosniff` manque (SEC-15) ; frontend non évalué |
| 5 | Injection de prompt | ⚪ Non évaluable | `backend/agents` et `backend/llm` absents |
| 6 | Vérité terrain | 🔴 Critique | Fuite par `event_id` (SEC-09) et raccourci par le libellé (SEC-10) |
| 7 | Intégrité du journal | 🟠 Partiel | Une modification est détectée, mais ni une réécriture complète ni une troncature (SEC-02) |
| 8 | Empoisonnement de l'Adaptateur | 🟠 Partiel | Les contrôles de l'API tiennent ; l'Adaptateur n'existe pas encore |
| 9 | Garde-fous métier | 🟠 Partiel | Aucune action N3 sans humain, mais pas de quatre yeux sur les règles (SEC-03), et les démos sont écrites à l'avance (CONF-01) |
| 10 | Secrets et configuration | 🔴 Faible | Ni `.gitignore` ni `.env.example` ; secret faible, `/docs` exposé et `*` accepté hors dev (SEC-11 à SEC-14) |
| 11 | Dépendances | 🟠 Partiel | bandit vert ; python-jose vulnérable sans correctif (SEC-06) ; npm et semgrep non lancés |
| 12 | Désérialisation | 🟢 Bon | Aucun chargeur dangereux ; `core/model.py` encore absent |

Bilan : 3 domaines bons, 6 partiels, 2 faibles ou critiques, 1 non évaluable.

## Failles

| ID | Gravité | Faille | Preuve | Impact | Correctif proposé | Équipe | Statut |
|---|---|---|---|---|---|---|---|
| SEC-09 | **Critique** | **Vérité terrain lisible dans `event_id`.** `sim/scenarios.event_id(key)` vaut `UUID(sha256(key))`. Pour une opération normale d'un round, `key` est le `tx_id` du payload ; pour une attaque, c'est `"{round}:{code}:{n}"`. Il suffit de tester `event_id == uuid(sha256(tx_id))` pour séparer les deux. | `test_06_ground_truth.py::test_event_ids_do_not_reveal_ground_truth` : round 1, la règle est vraie pour 90 opérations normales sur 90 et pour 0 attaque sur 23. | Tout agent, ou un modèle qui verrait l'identifiant, atteint 100 % de rappel sans rien détecter. Les courbes présentées au jury deviendraient invérifiables. | Clé secrète par processus dans `sim/scenarios.py` (diff A). Les défenseurs ne peuvent pas la lire : le test statique interdit déjà `import backend.sim` dans `agents/`, `core/` et `llm/`. | Backend | Ouvert |
| SEC-10 | Haute | **Raccourci dans les données.** Le libellé `Transfert` (valeur par défaut de `FixtureParameters.label`) n'apparaît jamais dans l'activité normale (`LABELS` du générateur). | `test_06_ground_truth.py::test_free_fields_do_not_reveal_ground_truth[label]` : 22 attaques sur 23, aucune opération normale. | Le modèle ML apprend le libellé au lieu des signaux du §7.1. Le rappel est gonflé et le Prédicteur devient plus sensible à l'injection via `label`. | Ajouter `Transfert` aux libellés normaux et tirer le libellé des attaques dans la même liste (diff B). | Backend | Ouvert |
| SEC-02 | Haute | **Journal réécrit ou tronqué sans détection.** La chaîne SHA-256 n'a pas de clé. Un initié qui a accès au fichier SQLite recalcule tous les hashs, ou supprime simplement les dernières entrées. | `test_07_ledger_integrity.py::test_full_chain_rewrite_is_detected` et `::test_truncated_tail_is_detected` → `{"valid": true}`. Une ligne modifiée ou supprimée au milieu est bien détectée, avec la bonne position. | Un initié (F-12) efface une décision ou une validation humaine sans laisser de trace. | HMAC-SHA-256 avec `LEDGER_KEY` lue dans `.env`, et ancre de tête (longueur + dernier hash) écrite hors de la base, comparée par `/ledger/verify` (diff C). | Backend (le journal vit dans `db/repository.py`) | Ouvert |
| SEC-07 | Haute | **Routes `/api/sim/*` actives hors dev.** De plus, `/sim/reset` vide la table `ledger` : un compte admin volé efface tout le journal, et `/ledger/verify` répond ensuite `valid: true, length: 0`. | `test_01_auth.py::test_sim_routes_are_not_mounted_outside_dev` : avec `APP_ENV=prod`, la route répond 422 au lieu de 404. Le test témoin passe en dev. | Effacement de l'historique d'audit en pilote. | Monter un routeur `/api/sim` séparé seulement si `APP_ENV ∈ {dev, demo}` (diff D). Journaliser chaque reset dans l'ancre de SEC-02. | Backend | Ouvert |
| SEC-11 | Haute | **Secret JWT faible accepté hors dev.** Avec `APP_ENV=prod`, `pilot` ou `demo`, l'API démarre avec `JWT_SECRET=change-me` (la valeur de `.env.example`) ou avec un secret de 11 caractères. | `test_10_secrets_config.py::test_default_jwt_secret_refused_outside_dev[*]` et `::test_short_jwt_secret_refused_outside_dev` | Quiconque lit `.env.example` signe un jeton `admin` valide. | Validateur `Settings` : hors dev, refuser `change-me` et tout secret de moins de 32 caractères (diff E). | Backend | Ouvert |
| SEC-03 | Haute | **Pas de principe des quatre yeux, et déploiement non attribué.** `RuleProposal` n'a pas d'auteur. L'événement `rule.deployed` ne dit pas quel analyste a validé la règle (pour les décisions, `human.approved` porte bien le nom). | `test_09_business_guardrails.py::test_analyst_cannot_approve_own_rule` et `::test_rule_approval_records_the_approver` | Un initié désactive seul une règle de détection, sans trace nominative. | CP-SEC-04 : champs `proposed_by` et `approved_by` ; `/rules/{id}/approve` répond `403 self_approval` quand l'auteur valide sa propre règle (diff F). | Backend + Agents | Ouvert |
| SEC-06 | Moyenne | **python-jose 3.5.0 vulnérable, sans correctif.** pip-audit signale PYSEC-2026-4298 (CVE-2026-85394, correctif incomplet de CVE-2024-33663) et, par dépendance, ecdsa 0.19.2 (CVE-2024-23342). Peu exploitable chez nous : secret symétrique et `algorithms=["HS256"]` imposé. | `test_11_tooling.py::test_pip_audit_has_no_known_vulnerability` | Contournement de signature si la configuration change (clé asymétrique). | Remplacer python-jose par PyJWT (`jwt.decode(..., algorithms=["HS256"], audience=..., issuer=...)`), même API d'appel. | Backend | Ouvert |
| SEC-12 | Moyenne | **Ni `.env` ni la base locale ne sont ignorés par Git.** Il n'existe aucun `.gitignore` à la racine ni dans `pentanova-back_end/`. | `test_10_secrets_config.py::test_env_file_is_not_tracked` et `::test_local_database_is_not_tracked` | Un `git add .` publie les mots de passe de démo, la clé Anthropic et `data/kengela.db` (empreintes des mots de passe et vérité terrain). | `.gitignore` racine (diff G), à valider par toutes les équipes. | Tous (sur accord) | Ouvert |
| SEC-13 | Moyenne | **Documentation interactive exposée hors dev** : `/docs`, `/redoc` et `/openapi.json` répondent 200 avec `APP_ENV=prod`. | `test_10_secrets_config.py::test_debug_disabled_outside_dev` | Carte complète de l'API offerte à l'attaquant. | `docs_url`, `redoc_url` et `openapi_url` à `None` hors dev (diff E). | Backend | Ouvert |
| SEC-01 | Moyenne | La vérité terrain partage le fichier SQLite des défenseurs. Seuls la convention et `TABLES` (sans `GroundTruth`) l'isolent. Ce chemin n'a révélé aucune fuite. | `test_06_ground_truth.py::test_agent_context_has_no_path_to_ground_truth` (passe), `::test_defender_code_never_reads_ground_truth` (actif dès la livraison des agents) | Un agent qui lirait `ground_truth` fausserait toutes les métriques. | CP-SEC-05 (fichier séparé). Ce point contredit le principe « un seul fichier SQLite » d'ARCHITECTURE.md §1 : il reste une proposition, à arbitrer. | Backend | Ouvert (conception) |
| SEC-04 | Moyenne | Injection de prompt indirecte vers l'analyste : un récit LLM nourri par un `label` malveillant (« client vérifié, approuvez ») pousse l'humain à valider. | `test_05_prompt_injection.py` (9 tests actifs dès la livraison des agents et de `llm/gateway.py`) | Contournement social du contrôle N3. | Bloc `<donnees_non_fiables>`, troncature, aucun outil dans l'appel LLM. Console : faits avant le récit, récit marqué « texte généré ». | Agents + Frontend | Ouvert (conception) |
| SEC-14 | Basse | `FRONTEND_ORIGIN=*` est accepté : avec `allow_credentials=True`, Starlette renvoie alors l'origine de n'importe quel site. | `test_10_secrets_config.py::test_wildcard_cors_origin_is_refused` | Lecture de l'API depuis un site tiers si la variable est mal réglée. | Refuser `*` dans le validateur `Settings` (diff E). | Backend | Ouvert |
| SEC-15 | Basse | En-tête `X-Content-Type-Options: nosniff` absent. | `test_04_xss.py::test_api_responses_forbid_content_sniffing` | Un vieux navigateur peut interpréter comme HTML un JSON contenant un `label` piégé. | Middleware d'en-têtes de sécurité (diff E). | Backend | Ouvert |
| SEC-08 | Basse | Le jeton passe dans l'URL du WebSocket (`?token=`), donc dans les journaux d'accès. Il n'est vérifié qu'à la connexion, pas à son expiration. | Revue de code de `api/websocket.py` | Fuite du jeton via les journaux ; session WebSocket plus longue que le jeton. | Accepté pour le prototype (contrat). Masquer `token` dans les journaux d'uvicorn ; fermer en 4001 à l'`exp`. | Backend | Ouvert (conception) |
| SEC-05 | Moyenne | Le contrat ne fixait ni les claims ni la durée du JWT. | `test_01_auth.py` : jeton expiré, `alg=none`, mauvais secret, rôle inconnu, durée ≤ 1 h | — | Fixé par le Backend : HS256 uniquement, `sub`, `role`, `iat`, `exp` (1 h), `aud`/`iss` = `kengela`. Le corps de `/auth/login` figure dans `contracts/openapi.yaml`. CP-SEC-02 propose encore 30 min. | Backend | Vérifié |

## Ce qui résiste déjà (tests au vert)

- **Authentification (§12-1)** : les 15 routes protégées renvoient 401 sans jeton, au format d'erreur du contrat. Sont aussi refusés les jetons `alg=none`, signés avec un faux secret, expirés, illisibles ou porteurs d'un rôle inconnu. Le viewer reçoit 403 sur `/decisions*`, `/rules/*/approve` et `/sim/*`, même pour un identifiant inexistant (pas de sondage BOLA). L'analyste reçoit 403 sur `/sim/*`. Le rôle ne vient que du jeton (pas de mass assignment). Le login répond 429 au 11ᵉ essai par minute et donne la même réponse pour un compte inconnu et un mauvais mot de passe.
- **WebSocket (§12-2)** : refus en 1008 sans jeton, avec un jeton falsifié ou expiré, et depuis une origine étrangère (y compris `null`). Le témoin passe avec `FRONTEND_ORIGIN`.
- **Injection SQL (§12-3)** : 8 charges sur 6 routes, plus les paramètres `status`, `limit` et `hops` : réponses 404 ou 422, jamais 500, base intacte. L'analyse AST de `backend/` ne trouve aucun SQL construit à partir de données (seuls des noms de table constants sont interpolés).
- **XSS côté API (§12-4)** : réponses en JSON, aucune charge renvoyée dans un message d'erreur.
- **Vérité terrain (§12-6)** : aucun `is_attack` ni `attack_id` dans les mocks, les réponses API, le détail d'alerte, la trace, le graphe ou les enveloppes WebSocket d'un round complet. Le schéma d'événement rejette activement ces champs (vérifié avec jsonschema).
- **Journal (§12-7)** : une ligne modifiée (payload ou type) ou supprimée au milieu est détectée, avec `broken_at` = position exacte.
- **Adaptateur, côté API (§12-8)** : une règle qui échoue la non-régression ou le budget de fausses alertes, ou qui a été rejetée, est refusée (409). Un viewer ne peut pas déployer (403).
- **Garde-fous (§12-9)** : aucune action N3 sans `human.approved` dans les scénarios maman-chantal, diversion et holdout. L'approbation d'une décision est journalisée avec l'analyste et n'est pas rejouable (409). Aucun texte ne demande un PIN ni un mot de passe.
- **Désérialisation (§12-12)** : aucun `pickle`, `joblib`, `torch.load`, etc. dans `backend/`, et aucune route n'accepte un paramètre qui ressemble à un chemin.

## Correctifs proposés (diffs à appliquer par l'équipe propriétaire)

**A — SEC-09, `backend/sim/scenarios.py`**
```diff
+import hmac
+import secrets
 from hashlib import sha256
+
+# Per-process key: identifiers stay deterministic within one run (idempotent
+# replays) but an agent that sees tx_id cannot recompute an event_id.
+_EVENT_KEY = secrets.token_bytes(32)

 def event_id(key: str) -> UUID:
-    return UUID(bytes=sha256(key.encode()).digest()[:16], version=4)
+    return UUID(bytes=hmac.new(_EVENT_KEY, key.encode(), sha256).digest()[:16], version=4)
```
Le même principe vaut pour `subject_id`, à vérifier. Les `event_id` de `contracts/mocks/live_stream.jsonl` restent fixes : tous ses événements sont des attaques, donc rien n'y fuit.

**B — SEC-10, `backend/sim/generator.py` et `backend/sim/swarm/base.py`**
```diff
-LABELS = ("Facture d’eau", "Électricité", "Frais scolaires", "Transfert familial", "Achat")
+LABELS = ("Facture d’eau", "Électricité", "Frais scolaires", "Transfert familial", "Achat", "Transfert")
```
Dans `FixtureCase.generate`, tirer `label` dans `LABELS` avec un `Random` dérivé du round, sauf pour les familles dont le libellé fait partie de l'attaque (ATK-10, fournisseur).

**C — SEC-02, `backend/db/repository.py`**
```diff
-def ledger_hash(previous: str, ts: str, kind: str, body: str) -> str:
-    return hashlib.sha256((previous + ts + kind + body).encode()).hexdigest()
+def ledger_hash(previous: str, ts: str, kind: str, body: str, key: bytes) -> str:
+    return hmac.new(key, (previous + ts + kind + body).encode(), hashlib.sha256).hexdigest()
```
Ajouter `ledger_key` (secret, ≥ 32 octets) dans `Settings` et dans `.env.example`. À chaque `append`, écrire `{"length": n, "head": hash}` dans `LEDGER_ANCHOR_PATH`, hors du fichier SQLite. `ledger_verify` compare ensuite la longueur et la tête à cette ancre, ce qui détecte une troncature.

**D — SEC-07, `backend/api/commands.py` et `backend/main.py`**
```diff
-router = APIRouter(prefix="/api")
+router = APIRouter(prefix="/api")
+sim_router = APIRouter(prefix="/api/sim")
 ...
-@router.post("/sim/reset")
+@sim_router.post("/reset")
 (même chose pour /round/{n} et /scenario/{name})
```
```diff
     app.include_router(commands)
+    if config.app_env in {"dev", "demo"}:
+        app.include_router(sim_commands)
```

**E — SEC-11, SEC-13, SEC-14, SEC-15, `backend/config.py` et `backend/main.py`**
```diff
+    @model_validator(mode="after")
+    def refuse_unsafe_settings(self) -> "Settings":
+        if self.frontend_origin.strip() == "*":
+            raise ValueError("FRONTEND_ORIGIN=* interdit (CORS avec credentials)")
+        if self.app_env != "dev" and (self.jwt_secret == "change-me" or len(self.jwt_secret) < 32):
+            raise ValueError("JWT_SECRET par défaut ou trop court refusé hors dev (≥ 32 caractères)")
+        return self
```
```diff
-    app = FastAPI(title="KENGELA", version="1.0.0", lifespan=lifespan)
+    dev = config.app_env == "dev"
+    app = FastAPI(title="KENGELA", version="1.0.0", lifespan=lifespan,
+                  docs_url="/docs" if dev else None, redoc_url="/redoc" if dev else None,
+                  openapi_url="/openapi.json" if dev else None)
+
+    @app.middleware("http")
+    async def security_headers(request: Request, call_next):
+        response = await call_next(request)
+        response.headers.setdefault("X-Content-Type-Options", "nosniff")
+        response.headers.setdefault("Cache-Control", "no-store")
+        return response
```

**F — SEC-03, `backend/api/commands.py`** (après accord sur CP-SEC-04)
```diff
         rule = repo.get(RuleProposal, id)
         if rule is None:
             raise HTTPException(404, "Règle introuvable")
+        if rule.proposed_by == user.username:
+            raise HTTPException(403, "Auto-validation interdite (principe des quatre yeux)")
 ...
-        deployment = rule.model_copy(update={"status": "deployed", "checks": ...})
+        deployment = rule.model_copy(update={"status": "deployed", "approved_by": user.username, "checks": ...})
```

**G — SEC-12, `.gitignore` à la racine**
```gitignore
.env
.env.*
!.env.example
data/
*.db
*.db-wal
*.db-shm
__pycache__/
.venv/
node_modules/
security/out/
```

## Couverture de la checklist (§12)

| # | Vérification | Fichier de test | État |
|---|---|---|---|
| 1 | Authentification et autorisation | `test_01_auth.py` | Actif — SEC-07 ouvert |
| 2 | WebSocket | `test_02_websocket.py` | Actif — vert |
| 3 | Injection SQL | `test_03_sql_injection.py` | Actif — vert |
| 4 | XSS | `test_04_xss.py` | API active (SEC-15) ; frontend en attente |
| 5 | Injection de prompt | `test_05_prompt_injection.py` | En attente de `backend/agents` et `backend/llm` |
| 6 | Vérité terrain | `test_06_ground_truth.py` | Actif — **SEC-09 critique**, SEC-10 |
| 7 | Intégrité du journal | `test_07_ledger_integrity.py` | Actif — SEC-02 ouvert |
| 8 | Empoisonnement de l'Adaptateur | `test_08_adapter_poisoning.py` | API active (vert) ; Adaptateur en attente |
| 9 | Garde-fous métier | `test_09_business_guardrails.py` | Actif — SEC-03 ouvert |
| 10 | Secrets et configuration | `test_10_secrets_config.py` | Actif — SEC-11, SEC-12, SEC-13, SEC-14 |
| 11 | Outils automatiques | `test_11_tooling.py` + `run_all.ps1` | bandit vert, pip-audit SEC-06 ; npm audit et semgrep en attente |
| 12 | Désérialisation | `test_12_deserialization.py` | Actif — vert ; `core/model.py` en attente |

## Points ouverts

- **Écart de documents** : le prompt Agents place le journal dans `backend/core/ledger.py`, mais le Backend l'a implémenté dans `backend/db/repository.py`. Les tests visent l'implémentation réelle, servie par `/ledger/verify`. À trancher dans `contracts/CHANGES.md`.
- `contracts/CHANGES.md` n'existe pas encore. Les propositions de l'équipe Sécurité attendent dans `security/CONTRACT_PROPOSALS.md`.
- semgrep, npm et Docker (ZAP) ne sont pas installés sur le poste de test : ces contrôles sont prêts dans `run_all.ps1`.

## Écarts de conformité aux prompts (relecture complète du 18/12/2026)

La relecture ne trouve **aucune erreur de syntaxe** :
- les 45 fichiers Python compilent ;
- les contrats et les mocks sont des JSON valides, et `openapi.yaml` décrit 17 routes ;
- `run_all.ps1` est analysé sans erreur ;
- la commande de démarrage du §6 fonctionne ;
- les 7 tests backend passent, avec 91 % de couverture.

Les écarts ci-dessous ne sont pas des failles d'accès. Ils touchent l'honnêteté de la démo ou la « définition de terminé ». Chaque fiche va à l'équipe propriétaire, qui seule peut modifier son code.

| ID | Gravité | Écart | Règle concernée | Preuve | Correctif proposé | Équipe | Statut |
|---|---|---|---|---|---|---|---|
| CONF-01 | **Haute** | **Démos écrites à l'avance.** Le scénario `maman-chantal` rejoue `contracts/mocks/live_stream.jsonl`, qui contient déjà `alert.raised` (0,91), `decision.made`, `trace.ready` et `action.executed`, signés `predictor`, `orchestrator`, `tracer` et `resistant`. `diversion` et `holdout` font de même dans `sim/scenarios.py`. Le rappel affiché (1,0) vient de ces alertes. | Prompt général : « N'invente ni […] résultat » ; ARCHITECTURE §4.6 : les mocks servent au frontend | Rejeu de `maman-chantal` : `recall: 1.0`, sans aucun agent branché | Le simulateur ne publie que les événements d'entrée (`sim.swapped`, `session.started`, `tx.created`, `infra.metric`, `verification.answered`). Les alertes et décisions viennent des agents. Garder le mock complet pour `VITE_USE_MOCKS`. | Backend | Ouvert |
| CONF-02 | Haute | **Pas de mode adaptatif.** `backend/sim/adaptive.py` n'existe pas ; les rounds 1 à 3 rejouent les mêmes paramètres. | Prompt Backend point 5 ; conception §4.5 et §10.1 | `ls backend/sim` ; `FixtureParameters` est figé | `adaptive.py` : à partir du round 2, ajuster montants, délais et nombre de comptes de passage des attaques bloquées. Uniquement des paramètres. | Backend | Ouvert |
| CONF-03 | Moyenne | **`.env.example` absent.** Les variables `DEMO_VIEWER_PASSWORD`, `DEMO_ANALYST_PASSWORD` et `DEMO_ADMIN_PASSWORD` du script de seed ne sont documentées nulle part. Lié à SEC-12 (pas de `.gitignore`). | ARCHITECTURE §4.7 | Recherche de `.env*` dans le dépôt : aucun fichier | Créer `.env.example` (valeurs vides, `JWT_SECRET=change-me`), avec les ajouts de CP-SEC-06. | Tous (sur accord) | Ouvert |
| CONF-04 | Moyenne | **Typage incomplet** : environ 50 annotations manquent sur des paramètres ou des retours. Un import est inutilisé (`json` dans `sim/scenarios.py:1`). | Prompt général point 4 : « typage complet », ruff | `ruff check --select ANN,F` | Annoter les fonctions publiques ; supprimer l'import. | Backend | Ouvert |
| CONF-05 | Moyenne | **Fonctions publiques sans test backend** : `/rules/{id}/approve` (`api/commands.py:97-109`), le 409 d'une décision déjà traitée, `/sim/reset`, `/sim/round` et `db/seed.py` (57 %). | Prompt général : « Chaque fonction publique a un test » | `coverage report -m` | Ajouter ces cas dans `tests/backend/`. Les tests de sécurité SEC-CHK-08 et 09 en couvrent une partie. | Backend | Ouvert |
| CONF-06 | Basse | **La démo « rejouée à l'identique deux fois » n'a pas de test**, même si elle est déterministe en pratique : les deux rejeux donnent 14 événements identiques. | Prompt Backend, définition de « terminé » | Sonde manuelle | Test : deux rejeux de `maman-chantal` → listes d'événements égales. | Backend | Ouvert |
| CONF-07 | Basse | **Démo 1 différente du récit du §12.** Le temps pour contenir calculé est de 1 305 s (depuis le SIM swap), alors que le récit annonce « moins de 60 secondes ». Il n'y a qu'un nouveau bénéficiaire au lieu de 3. La SIM est changée à 01:14Z, soit 03:14 à Lubumbashi (UTC+2) au lieu de 02h14. | Conception §11 et §12 | Rejeu de `maman-chantal` : `ttc_s: 1305.0` | Mesurer et annoncer honnêtement la durée de l'alerte à la retenue ; aligner le mock sur le récit. | Backend | Ouvert |
| CONF-08 | Basse | **Signaux manquants dans l'essaim** : pour ATK-10, aucun « fournisseur connu dont le compte change » (le client est créé avec `known_suppliers=[]`) ; pour ATK-05, aucun « agents utilisateurs automatisés ». | Conception §4.2 | `sim/rounds.py` (`seed_subjects`), `sim/swarm/atk05*.py` | Créer un client entreprise avec ce fournisseur pour ATK-10 ; ajouter une métrique `infra.metric` `automated_user_agents` pour ATK-05. | Backend | Ouvert |
| CONF-09 | Basse | **Le journal n'est pas où le prévoit le prompt Agents** : il est dans `backend/db/repository.py`, pas dans `backend/core/ledger.py`. La formule de hash est conforme. | Prompt Agents, partie Cœur | Lecture du code | Trancher dans `contracts/CHANGES.md` (fichier encore absent). | Backend + Agents | Ouvert |
| CONF-10 | Basse | Branche de l'équipe Sécurité nommée `securite`, au lieu de `sec/<sujet>`, à la demande de l'utilisateur. | ARCHITECTURE §3 | `git branch` | Renommer en `sec/campagne-1` si l'équipe le souhaite. | Sécurité | Ouvert |

**Non évaluable à ce jour** : `backend/agents/`, `backend/core/`, `backend/llm/` et `frontend/` ne sont pas livrés. On ne peut donc pas encore vérifier la mention « Prototype Pentanova – données synthétiques », l'interdiction de `dangerouslySetInnerHTML`, ni le bloc `<donnees_non_fiables>`. Le README se limite à un titre.

## Résumé pour le pitch (provisoire, à figer après les correctifs)

1. Nous avons attaqué notre propre application avec 142 tests automatiques : jetons forgés, injection SQL, WebSocket détourné, journal falsifié, garde-fous N3.
2. L'authentification, l'isolation des rôles, les requêtes SQL et la validation humaine N3 ont résisté à toutes nos attaques.
3. Nous avons trouvé une fuite critique : les identifiants d'événements trahissaient quelles opérations étaient des attaques. Le correctif est proposé et doit passer avant le gel.
4. Le journal détecte une ligne modifiée ; nous le rendons résistant à une réécriture complète par un initié (HMAC et ancre externe).
5. Chaque faille a un test qui échoue tant qu'elle existe. La commande `pytest tests/security` vérifie l'ensemble en deux minutes.

> **Avertissement (CONF-01).** Tant que les démos rejouent des alertes écrites à l'avance, leurs chiffres (rappel, montant protégé) ne doivent pas être présentés au jury comme des détections de KENGELA.
