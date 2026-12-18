# KENGELA — Architecture logicielle et prompts d'équipe

**Équipe Pentanova · Hackathon Rawbank – UPC · décembre 2026**

> **Ce document fait foi.** Il complète `docs/KENGELA_conception_prompt.md` (le *quoi* et le *pourquoi*) en fixant le *comment* : couches, contrats entre équipes, répartition des dossiers et prompts pour chaque modèle d'IA. En cas de conflit, **les contrats de la section 4 l'emportent** sur tout autre document (en particulier, les noms de champs du code sont en **anglais**, ce qui remplace les noms français du §6.2 du document de conception).

---

## 1. Vue d'ensemble

```
┌───────────────────────────── FRONTEND (React + Vite) ─────────────────────────────┐
│ Live │ Console analyste │ Graphe & chaîne d'attaque │ Rounds │ Couverture NIST CSF │
└──────────▲─────────────────────────────────────────────────────┬──────────────────┘
  WebSocket│ /ws/live (événements)                REST /api/* (JWT)│
┌──────────┴──────────────────── BACKEND (FastAPI) ─────────────────▼───────────────┐
│ api/ : routes, auth JWT (rôles viewer / analyst / admin), websocket               │
│                                                                                   │
│ sim/ : générateur ─► essaim ATK-01…11 ─► horloge simulée ─► rounds                │
│          │                                                                        │
│          ▼  EventBus (asyncio.Queue)                                              │
│ agents/ : orchestrator ─► predictor ─► resistant ─► tracer ─► restorer ─► adapter │
│          │                         │                                              │
│ core/ : features · rules · model ML · explain (SHAP) · graph · ledger (hash)      │
│ llm/  : passerelle unique → Claude | Ollama | gabarits                            │
│ db/   : SQLite (repositories) · ground_truth isolée                               │
└───────────────────────────────────────────────────────────────────────────────────┘
        Option : n8n (webhook) pour Telegram / WhatsApp / e-mail
```

**Principes :**
1. **Un seul processus backend**, un seul fichier SQLite, aucun service cloud obligatoire. La démo doit tourner hors ligne (mode `templates`).
2. **Tout passe par le bus d'événements.** Les modules ne s'appellent pas directement entre équipes : ils publient et consomment des événements au format du §4.1.
3. **Le frontend ne connaît que l'API et le WebSocket.** Il peut travailler seul grâce aux mocks (§4.6).
4. **La vérité terrain est isolée** : seuls `sim/` et `metrics` y accèdent.

---

## 2. Les couches en détail

| Couche | Dossier | Technologies | Responsabilité |
|---|---|---|---|
| Frontend | `frontend/` | React 18, Vite, TypeScript strict, Tailwind, Recharts, Cytoscape.js, TanStack Query | Affichage temps réel, validation humaine, lancement des scénarios |
| API | `backend/api/` | FastAPI, Pydantic v2, python-jose (JWT), uvicorn | Routes REST, WebSocket, authentification, CORS |
| Simulation | `backend/sim/` | Python, numpy, Faker | Population, activité normale, essaim, horloge accélérée, rounds |
| Bus | `backend/bus.py` | `asyncio.Queue` + abonnements par type | Diffusion des événements, rediffusion vers le WebSocket |
| Agents | `backend/agents/` | Python, SDK `anthropic` (tool use) | Décisions et actions bornées N0–N3 |
| Cœur | `backend/core/` | scikit-learn, XGBoost, SHAP, NetworkX, hashlib | Signaux, score, explications, graphe, journal chaîné |
| LLM | `backend/llm/` | Claude API, Ollama (HTTP local), gabarits Jinja2 | Point d'accès unique à l'IA générative |
| Données | `backend/db/` | SQLite (sqlite3 ou SQLModel), requêtes paramétrées | Persistance, repositories |
| Sécurité | `security/`, `tests/security/` | pytest, httpx, bandit, pip-audit, npm audit, semgrep, OWASP ZAP (localhost) | Attaquer et vérifier notre propre application |

---

## 3. Répartition des dossiers (qui touche quoi)

| Équipe / modèle | Dossiers **propriétaires** (écriture) | Lecture seule |
|---|---|---|
| **Backend** | `backend/api/`, `backend/sim/`, `backend/db/`, `backend/bus.py`, `backend/config.py`, `backend/main.py` | tout le reste |
| **Agents** | `backend/agents/`, `backend/core/`, `backend/llm/` | tout le reste |
| **Frontend** | `frontend/` | `contracts/` |
| **Sécurité** | `security/`, `tests/security/` | tout ; **propose** les correctifs par note ou PR, ne modifie pas le code des autres |
| **Tous (sur accord)** | `contracts/`, `docs/`, `README.md`, `.env.example` | — |

**Règle d'or :** on ne modifie **jamais** un dossier dont on n'est pas propriétaire. Un besoin chez une autre équipe → une note dans `contracts/CHANGES.md` + message à l'équipe.

**Git :**
- Branches : `front/<sujet>`, `back/<sujet>`, `agents/<sujet>`, `sec/<sujet>`.
- Fusion dans `main` par pull request courte, au moins un relecteur humain.
- Tout changement dans `contracts/` exige l'accord des équipes concernées.
- Intégrations communes toutes les **4 heures** (voir §7).

---

## 4. Contrats partagés

Ces contrats vivent aussi en fichiers dans `contracts/` (`events.schema.json`, `openapi.yaml`, `mocks/*.json`). **Ils sont la loi.**

### 4.1 Enveloppe d'événement (bus et WebSocket)

```json
{
  "event_id": "uuid4",
  "ts": "2026-12-18T02:31:00Z",
  "type": "tx.created",
  "source": "swarm",
  "round": 1,
  "csf_tag": "DE.CM",
  "payload": { }
}
```

Types d'événements :

| `type` | Émis par | Payload principal |
|---|---|---|
| `client.created` | sim | `Client` |
| `sim.swapped` | sim | `{msisdn, client_id}` |
| `session.started` | sim | `Session` |
| `tx.created` | sim | `Transaction` |
| `infra.metric` | sim | `{source, metric, value, ip?}` |
| `alert.raised` | predictor | `Alert` |
| `decision.made` | orchestrator | `Decision` |
| `action.executed` | resistant / restorer | `{decision_id, action, result}` |
| `verification.requested` / `verification.answered` | resistant / sim ou n8n | `{tx_id, channel, answer?}` |
| `human.approval_required` / `human.approved` / `human.rejected` | orchestrator / api | `{decision_id, user?}` |
| `trace.ready` | tracer | `TraceReport` |
| `rule.proposed` / `rule.deployed` / `rule.rejected` | adapter | `RuleProposal` |
| `incident.report` | restorer | `{incident_id, url}` |
| `round.started` / `round.completed` | sim | `{round, metrics?}` |

**Interdit :** aucun champ `is_attack` ou `attack_id` dans un événement. La vérité terrain va uniquement dans la table `ground_truth`.

### 4.2 Modèles de données (Pydantic, `backend/db/models.py`)

```text
Client       { client_id, kind[individual|business], city, currency, monthly_income,
               opened_at, preferred_channel, known_suppliers[] }
Device       { device_id, client_id, os, first_seen, is_usual, remote_access_on, accessibility_on }
Session      { session_id, client_id, device_id, ip, location, started_at, token_hash, typing_ms }
Transaction  { tx_id, ts, client_id, channel[ussd|app|web|whatsapp|agent], session_id,
               amount, currency[USD|CDF|EUR], beneficiary_id, beneficiary_is_new,
               beneficiary_bank, label, agent_id? }
Alert        { alert_id, ts, target_type[tx|session|infra], target_id, score,
               signals[], contributions{signal: float}, csf_tag }
Decision     { decision_id, alert_id, agent, action, level[N0|N1|N2|N3],
               reason, status[pending|approved|rejected|executed], approved_by? }
TraceReport  { tx_id, attack_chain[{ts, event, cause_of?}], contributions{},
               counterfactual{signal, new_score}, root_cause, money_path[[account_id]],
               narrative, ledger_seq[] }
RuleProposal { rule_id, description, change, root_cause, checks{regression, fp_budget, human},
               status }
LedgerEntry  { seq, ts, type, payload_json, prev_hash, hash }
GroundTruth  { event_id, is_attack, attack_id, round }      # ISOLÉE
```

### 4.3 API REST (préfixe `/api`, JWT sauf `/auth/login` et `/health`)

| Méthode | Route | Rôle min. | Réponse |
|---|---|---|---|
| POST | `/auth/login` | — | `{access_token, role}` |
| GET | `/health` | — | `{status, llm_provider}` |
| POST | `/sim/reset` | admin | `{clients, transactions}` |
| POST | `/sim/round/{n}` | admin | `{round, started: true}` |
| POST | `/sim/scenario/{name}` | admin | `name ∈ {maman-chantal, diversion, holdout}` |
| GET | `/alerts?status=&limit=` | viewer | `Alert[]` |
| GET | `/alerts/{id}` | viewer | `Alert + Decision[] + TraceReport?` |
| GET | `/decisions?status=pending` | analyst | `Decision[]` |
| POST | `/decisions/{id}/approve` · `/reject` | **analyst** | `Decision` |
| GET | `/trace/{tx_id}` | viewer | `TraceReport` |
| GET | `/graph/{tx_id}?hops=4` | viewer | `{nodes[], edges[]}` (format Cytoscape) |
| GET | `/ledger/verify` | viewer | `{valid, length, broken_at?}` |
| GET | `/metrics` | viewer | `{rounds:[{round, recall, fp_rate, ttc_s, protected_usd}]}` |
| GET | `/csf/coverage` | viewer | `{GV, ID, PR, DE, RS, RC: count}` |
| GET | `/rules` · POST `/rules/{id}/approve` | viewer · analyst | `RuleProposal[]` |
| WS | `/ws/live?token=` | viewer | flux d'enveloppes §4.1 |

Erreurs : `{ "error": { "code": "string", "message": "string" } }` avec les codes HTTP standards.

### 4.4 Interface d'un agent (`backend/agents/base.py`)

```python
class Agent(Protocol):
    name: str
    subscribes: set[str]          # types d'événements écoutés
    max_level: Level              # niveau d'autonomie maximal (N0..N3)

    async def handle(self, event: Event, ctx: AgentContext) -> list[Event]:
        """Reçoit un événement, renvoie les événements à publier.
        Ne fait AUCUN effet de bord hors de ctx (db, ledger, llm, tools)."""
```

`AgentContext` fournit : `db` (repositories en lecture), `ledger.append()`, `llm.complete()`, `tools` (actions autorisées par niveau), `clock`.

### 4.5 Passerelle LLM (`backend/llm/gateway.py`)

```python
async def complete(task: str, facts: dict, *, max_tokens: int = 600) -> str:
    """task ∈ {explain_alert, summarize_situation, incident_report, propose_rule}
    facts = JSON structuré issu des outils. Jamais de texte libre utilisateur
    hors d'un champ clairement délimité comme donnée."""
```

Fournisseur choisi par `LLM_PROVIDER` : `claude` (modèles `claude-sonnet-5-5` / `claude-haiku-5-5`), `ollama` (`OLLAMA_MODEL`), `templates` (aucun appel réseau). Délai max 15 s, repli automatique vers `templates` en cas d'erreur.

### 4.6 Mocks pour travailler en parallèle

- `contracts/mocks/alerts.json`, `trace_maman_chantal.json`, `graph.json`, `metrics.json`, `live_stream.jsonl`.
- Le frontend lit ces fichiers tant que `VITE_USE_MOCKS=true`.
- Le backend DOIT produire exactement ces formes ; un test `tests/contracts/` le vérifie.

### 4.7 Configuration (`.env.example`)

```text
APP_ENV=dev
API_PORT=8000
FRONTEND_ORIGIN=http://localhost:5173
JWT_SECRET=change-me
SIM_SEED=42
SIM_SPEED=3600            # secondes simulées par seconde réelle
LLM_PROVIDER=templates    # claude | ollama | templates
ANTHROPIC_API_KEY=
OLLAMA_MODEL=qwen2.5:7b
N8N_WEBHOOK_URL=          # optionnel
DB_PATH=data/kengela.db
```

`.env` est dans `.gitignore`. Comptes de démo (`viewer`, `analyst`, `admin`) créés par un script de seed avec des mots de passe lus dans `.env`, jamais écrits dans le code.

---

## 5. Sécurité de l'application elle-même

| Risque | Mesure obligatoire |
|---|---|
| Accès non autorisé aux actions N3 | JWT + rôle `analyst` vérifié côté serveur sur `/decisions/*/approve` |
| Injection SQL | Requêtes paramétrées uniquement |
| XSS via `label` ou texte LLM | React échappe ; `dangerouslySetInnerHTML` interdit |
| Injection de prompt via `label` | Champs libres encadrés comme données, tronqués, aucun outil d'action dans l'appel LLM qui les lit |
| Falsification du journal | Chaîne SHA-256 + `/ledger/verify` |
| Désérialisation dangereuse | Modèle ML chargé uniquement depuis `data/models/` généré localement ; jamais de fichier fourni par l'utilisateur |
| Secrets | `.env` hors Git, scan des secrets en CI locale |
| CORS / WebSocket | Origine autorisée = `FRONTEND_ORIGIN` ; token obligatoire sur `/ws/live` |
| Abus d'API | Limitation de débit sur `/auth/login` et `/sim/*` |
| Dépendances vulnérables | `pip-audit` et `npm audit` sans vulnérabilité critique |

---

## 6. Démarrage local

```powershell
cd backend; python -m venv .venv; .venv\Scripts\activate; pip install -r requirements.txt; uvicorn main:app --reload --port 8000
```

```powershell
cd frontend; npm install; npm run dev
```

---

## 7. Planning d'intégration (heures depuis le départ)

| Jalon | Contenu |
|---|---|
| **H+2** | `contracts/` figés (schémas, OpenAPI, mocks) ; squelettes des 4 dossiers ; `/health` répond |
| **H+6** | Intégration 1 : générateur + Prédicteur + `/alerts` + écran Live sur données réelles |
| **H+10** | Intégration 2 : démo 1 « Maman Chantal » de bout en bout ; premier rapport de sécurité |
| **H+16** | Intégration 3 : démo 2 « Diversion » + rounds + courbes ; correctifs sécurité critiques |
| **H+20** | **Gel des fonctionnalités** ; uniquement corrections |
| **H+22** | Répétition du pitch, deux passages complets de la démo |

---

# Partie 2 — Prompts pour les modèles

> **Mode d'emploi.** Chaque personne colle d'abord le **prompt général** (§8), puis le **prompt de son rôle** (§9 à §12), puis joint `docs/KENGELA_conception_prompt.md` et ce fichier. Les prompts existent aussi en fichiers séparés dans `docs/prompts/` pour le copier-coller.
