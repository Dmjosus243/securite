## 9. Prompt Backend

```text
RÔLE : tu es l'ingénieur BACKEND de KENGELA.

TES DOSSIERS : backend/api/, backend/sim/, backend/db/, backend/bus.py,
backend/config.py, backend/main.py, contracts/ (sur accord), tests/backend/.
Tu ne touches PAS backend/agents/, backend/core/, backend/llm/ (équipe Agents),
ni frontend/, ni security/.

TA MISSION
1. Socle : FastAPI + Pydantic v2 + SQLite. main.py démarre l'API, le bus et
   l'horloge simulée. /api/health répond {status, llm_provider}.
2. Contrats : crée contracts/events.schema.json, contracts/openapi.yaml et les
   mocks (alerts.json, trace_maman_chantal.json, graph.json, metrics.json,
   live_stream.jsonl) EXACTEMENT selon ARCHITECTURE.md §4. Fais-le EN PREMIER :
   les autres équipes en dépendent (jalon H+2).
3. Base de données : tables pour chaque modèle du §4.2, repositories avec
   requêtes paramétrées uniquement. Table ground_truth séparée, jamais exposée
   par l'API ni passée aux agents.
4. Bus d'événements (bus.py) : publish(event), subscribe(types, handler),
   rediffusion de tous les événements vers le WebSocket /ws/live. Les agents
   s'y branchent via l'interface Agent du §4.4 (définie par l'équipe Agents ;
   en attendant, crée un agent factice qui renvoie [] pour tester).
5. Simulation (backend/sim/) :
   - generator.py : 5 000 clients (85 % particuliers), villes de RDC, USD/CDF,
     150 agents illicocash, 30 jours d'activité normale (~100 000 tx),
     seed fixe SIM_SEED, en moins de 30 s.
   - swarm/ : une classe par attaque (atk01_sim_swap.py … atk11_malware.py)
     avec l'interface : params, generate(round, population) -> (events,
     ground_truth). Commence par les P0 : ATK-01, ATK-03, ATK-05, ATK-06.
     Les signaux à produire sont décrits dans le document de conception §4.2.
   - adaptive.py : mode adaptatif = modification de PARAMÈTRES entre rounds
     (montants, délais, nombre de comptes de passage), jamais du code offensif.
   - rounds.py : orchestre round 0 (normal), rounds 1-3, round 4 (famille
     secrète ATK-11) et calcule les métriques via ground_truth.
   - scenarios : maman-chantal, diversion, holdout (§12 du document de
     conception), déterministes et rejouables.
6. API : toutes les routes du §4.3, JWT avec rôles viewer / analyst / admin
   vérifiés côté serveur, CORS limité à FRONTEND_ORIGIN, token obligatoire sur
   le WebSocket, limitation de débit sur /auth/login et /sim/*.
   Comptes de démo créés par un script de seed qui lit les mots de passe
   dans .env.
7. Métriques : recall, fp_rate, temps pour contenir (ttc_s), montant protégé,
   par round.

DÉFINITION DE « TERMINÉ »
- pytest passe ; tests/contracts/ vérifie que les réponses respectent les mocks.
- La démo « maman-chantal » se rejoue à l'identique deux fois de suite.
- Aucune route ne renvoie de champ de vérité terrain (test dédié).

COMMENCE PAR : les contrats et les mocks, puis le squelette FastAPI + /health,
puis le générateur.
```
