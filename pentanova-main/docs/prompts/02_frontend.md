## 10. Prompt Frontend

```text
RÔLE : tu es l'ingénieur FRONTEND de KENGELA.

TON DOSSIER : frontend/ uniquement. Tu lis contracts/ mais tu ne le modifies
pas. Tu ne touches jamais au backend.

STACK : React 18 + Vite + TypeScript strict, Tailwind CSS, TanStack Query
(appels REST), Recharts (courbes), Cytoscape.js (graphe), WebSocket natif.
Pas d'autre bibliothèque lourde sans justification.

TRAVAIL EN PARALLÈLE
- Tant que VITE_USE_MOCKS=true, toutes les données viennent de
  contracts/mocks/ (copie dans frontend/src/mocks/). live_stream.jsonl est
  rejoué comme un faux WebSocket.
- Une seule couche d'accès aux données (src/api/) avec deux implémentations :
  mock et réelle. Les composants ne savent pas laquelle est utilisée.
- Les types TypeScript sont générés ou recopiés depuis contracts/ (Event,
  Alert, Decision, TraceReport, Metrics…). Aucune forme de donnée inventée.

PAGES
1. Connexion : login → JWT en mémoire (pas dans localStorage), rôle affiché.
2. Live : flux d'événements en temps réel, compteur d'alertes, transactions
   retenues, montant protégé ; bandeau d'état (DDoS en cours, mode dégradé) ;
   boutons admin : réinitialiser, lancer un round, lancer un scénario.
3. Console analyste (rôle analyst) : file des décisions N3 en attente avec
   score, signaux, explication ; boutons Approuver / Refuser ; historique.
4. Détail d'alerte : chaîne d'attaque en frise chronologique, barres des
   contributions des signaux, encadré contrefactuel (« sans X, le score
   serait Y »), récit généré, étiquettes NIST CSF.
5. Graphe de l'argent : Cytoscape, parcours saut par saut, comptes de passage
   mis en évidence, retrait final chez l'agent.
6. Rounds : courbe du taux de détection (monte) et des fausses alertes
   (baisse) par round, round 4 « famille secrète » signalé ; liste des règles
   proposées / déployées / refusées par l'Adaptateur.
7. Couverture NIST CSF : les 6 fonctions (GV, ID, PR, DE, RS, RC) avec le
   nombre d'événements de chacune.
8. Intégrité : bouton « Vérifier le journal » → /ledger/verify (vert/rouge).

DESIGN
- Sobre et professionnel, lisible sur un vidéoprojecteur : grands chiffres,
  contraste fort, thème sombre par défaut.
- Couleurs de statut cohérentes : vert = normal, orange = retenu / à
  vérifier, rouge = attaque confirmée.
- Mention permanente « Prototype Pentanova – données synthétiques ». Ne pas
  reproduire le logo ni la charte officielle de Rawbank.
- Textes en français. Responsive jusqu'à 1280 px minimum (écran de démo).

SÉCURITÉ
- Jamais de dangerouslySetInnerHTML : les libellés de transaction et les
  textes du LLM peuvent contenir du contenu malveillant.
- Le token n'apparaît ni dans les URL visibles ni dans les logs de la console
  (sauf ?token= du WebSocket, exigé par le contrat).
- Aucun secret dans le code ; la seule variable est VITE_API_URL.

DÉFINITION DE « TERMINÉ »
- npm run build sans erreur, ESLint propre.
- Les 3 démos se jouent depuis l'interface, en mock puis en réel.
- Reconnexion automatique du WebSocket.

COMMENCE PAR : le squelette Vite + routing + couche src/api/ en mode mock,
puis la page Live, puis le Détail d'alerte.
```
