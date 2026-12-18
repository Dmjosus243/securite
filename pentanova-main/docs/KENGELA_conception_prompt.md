# KENGELA — Document de conception et prompt de développement

**Équipe Pentanova · Hackathon Rawbank – UPC (CRIAGI), édition 2 · 18–19 décembre 2026**

**Thème : « IA agentique au service de la cyber-résilience bancaire. Des agents intelligents pour attaquer, défendre et protéger nos banques. »**

> **Comment utiliser ce document.** Il sert à la fois de dossier de conception et de **prompt de développement**. Collez-le en entier (ou section par section) dans votre assistant de code IA. Il est écrit à l'impératif, comme une consigne : chaque section dit *quoi construire*, *avec quelles règles* et *comment savoir que c'est terminé*. Les mots **DOIT**, **NE DOIT PAS** et **PEUT** ont un sens strict. Les sections 4 (périmètre), 13 (failles) et 15 (garde-fous) sont prioritaires sur tout le reste.

---

## 0. Rôle et mission (prompt)

Tu es l'ingénieur principal de l'équipe Pentanova. Tu construis **KENGELA** (« veiller, protéger » en lingala), un prototype de **système multi-agents de cyber-résilience** pour Rawbank, démontrable en direct devant un jury bancaire en moins de 48 heures.

KENGELA DOIT :

1. **Anticiper** les prises de contrôle de comptes et les fraudes digitales (agent Prédicteur).
2. **Résister** pendant l'attaque par des actions graduées et réversibles (agent Résistant).
3. **S'adapter** après chaque attaque, sans pouvoir être empoisonné (agent Adaptateur).
4. **Se rétablir** : sécuriser le client, récupérer les fonds, rendre compte (agent Restaurateur).
5. **Expliquer et prouver** : causalité de l'attaque et traçabilité complète des transactions et des décisions (agent Traceur).
6. **S'entraîner** en continu contre un **essaim d'attaquants simulés** sur des données **synthétiques**, par rounds, et montrer une courbe d'apprentissage.
7. Rester **supervisé par l'humain** : aucune action irréversible sans validation d'un analyste (agent Orchestrateur).

Priorité absolue : **une démo qui marche de bout en bout** vaut mieux que dix fonctions à moitié finies.

---

## 1. Contexte : ce que nous savons de Rawbank

### 1.1 L'entreprise (source : rawbank.com)

- Se présente comme **la première banque privée de RDC** ; agrément BCC en mai 2002 ; famille Rawji.
- **Plus de 100 agences et 274 ATM** annoncés sur le site.
- Mission : « Rawbank est un accélérateur de croissance inclusive ». Engagement : « Intégrer pleinement le digital dans notre stratégie de développement ».
- Stratégie **RAW 2030** : *Reinforce* (modèle robuste et durable), *Accelerate* (transformer métiers et parcours), *Win* (gagner la préférence et l'usage quotidien).
- Valeurs : Ambition, Initiative, Collaboration, Innovation, Performance.

### 1.2 Les canaux digitaux (surface d'attaque)

| Canal | Description | Pourquoi il est exposé |
|---|---|---|
| **illicocash** | Portefeuille électronique, accessible aussi par **USSD *243#** ; réseau d'**agents bancaires illicocash** | Grand public, primo-bancarisés, sécurité centrée sur le code PIN, USSD = peu de signaux techniques |
| **RawbankOnline / New RawbankOnline** | Banque en ligne : soldes, virements locaux et internationaux, paiements, gestion des cartes | Identifiants volables (phishing, robots), API exposée sur Internet |
| **Rawbank Mobile** | Application Android et iOS | Fausses applications, logiciels espions, sessions détournées |
| **WhatsApp Banking** | Primé aux Sinch Awards x Google 2026 | Usurpation de comptes WhatsApp « Rawbank », ingénierie sociale |
| **Alert Banking** | Alertes SMS / e-mail à chaque transaction | Les SMS arrivent chez le fraudeur en cas de SIM swap |
| **Cartes** | Visa, Mastercard, UPI, réseaux Multipay et Mosolo | Hors périmètre principal (voir §4.4) |
| **Clients entreprises** | Virements, change multi-devises | Fraude au changement de coordonnées bancaires |

### 1.3 Ce que Rawbank fait déjà en sécurité

- Certifications **PCI SSLC** (sécurité des logiciels de paiement) et **ISO 22301** (continuité d'activité), annoncées en mai 2026.
- Page de bonnes pratiques cybersécurité : taper soi-même l'adresse du site, ne jamais divulguer ses identifiants, éviter le Wi-Fi public, se méfier d'un **changement de coordonnées bancaires** annoncé par un correspondant habituel, 3D Secure.
- **Délai de contestation de 60 jours** pour une opération non reconnue.
- **Constat clé : la protection repose principalement sur la vigilance du client.** Aucune mention publique d'IA appliquée à la sécurité.

### 1.4 Le contexte national

- Le gouverneur de la BCC a déclaré que le secteur financier congolais **n'est pas prêt face aux cyberattaques utilisant l'IA** ; l'article cite une maturité cyber moyenne des banques africaines de **2/5** contre **3,4/5** au niveau mondial (source : Bankable).
- **Fraude par échange de carte SIM (SIM swap)** : menace majeure en RDC, faible répression, complicités internes chez certains opérateurs (source : ISS Africa).
- **Plus de 34 millions d'abonnements mobile money** en 2025.
- **9 avril 2027** : toute transaction en devises devra passer par des moyens non cash. Le volume digital, et donc la fraude, vont fortement augmenter.
- **Honnêteté** : aucune source publique ne décrit un incident précis chez Rawbank. Le document parle d'**exposition croissante**, jamais de pertes chiffrées inventées.

---

## 2. Le problème

### 2.1 Énoncé

> Les fraudeurs utilisent désormais l'IA pour attaquer **en masse**, **de façon personnalisée** et **en s'adaptant en temps réel** : phishing en lingala, swahili et français généré par milliers, voix clonées de « conseillers Rawbank », robots qui testent des mots de passe volés, montants découpés automatiquement sous les seuils, DDoS de diversion. En face, la banque défend **à la vitesse humaine**, avec des protections (code PIN, code SMS) que le SIM swap contourne : **le code de confirmation arrive chez le fraudeur**. La fraude est découverte quand le client réclame, alors que l'argent a déjà traversé plusieurs comptes de passage.

### 2.2 Problématique officielle

> *À l'ère où les fraudeurs utilisent l'IA pour attaquer en masse et s'adapter en temps réel, comment un système multi-agents supervisé par l'humain, entraîné en continu face à un essaim d'attaquants simulés, peut-il permettre à Rawbank d'anticiper, de résister, de s'adapter et de se rétablir face à la prise de contrôle des comptes de ses clients digitaux (illicocash, RawbankOnline, WhatsApp Banking) ?*

### 2.3 Slogan

> **« Rawbank s'entraîne contre l'IA des fraudeurs avant qu'ils frappent. »**

---

## 3. Cadre de référence

### 3.1 Cyber-résilience (NIST SP 800-160 vol. 2)

La définition du NIST : capacité à **anticiper, résister, se rétablir et s'adapter** (*anticipate, withstand, recover, adapt*). Nos agents en sont l'automatisation directe.

### 3.2 NIST Cybersecurity Framework 2.0

Cadre volontaire (pas une certification) en 6 fonctions. On dit « **aligné** sur le NIST CSF 2.0 », jamais « conforme ».

| Fonction CSF | Agent KENGELA | Catégories visées |
|---|---|---|
| **Govern** | Orchestrateur + analyste humain | GV.RR (rôles, y compris ceux de l'IA), GV.PO (politiques), GV.OV (supervision) |
| **Identify** | Essaim (découverte des failles), Adaptateur | ID.RA (risques), ID.IM (amélioration) |
| **Protect** | Résistant (vérification renforcée), messages de prévention | PR.AA (authentification), PR.AT (sensibilisation), PR.DS (données en transit) |
| **Detect** | Prédicteur, Traceur | DE.CM (surveillance continue), DE.AE (analyse des événements) |
| **Respond** | Résistant, Traceur, Restaurateur | RS.MI (limiter), RS.AN (analyser), RS.CO (communiquer) |
| **Recover** | Restaurateur, mode dégradé | RC.RP (plan de reprise), RC.CO (communication) |

**Règle d'implémentation** : chaque alerte, décision et action DOIT porter son étiquette CSF (ex. `DE.AE`, `RS.MI`). Le tableau de bord DOIT afficher la couverture des 6 fonctions.

---

## 4. Périmètre des attaques

### 4.1 Principe

KENGELA gère **11 scénarios d'attaque** répartis en trois familles, plus un **mode adaptatif** transversal. Tout est **simulé** : l'essaim produit des **événements synthétiques** (transactions, connexions, journaux techniques), jamais de code d'attaque réel.

**Priorités** : **P0** = obligatoire pour la démo ; **P1** = à faire si P0 est terminé ; **P2** = bonus.

### 4.2 Catalogue

| ID | Attaque | Famille | Canal | Prio | Signaux que l'essaim DOIT générer | Défense attendue |
|---|---|---|---|---|---|---|
| **ATK-01** | **SIM swap → prise de contrôle du compte** | Fraude | illicocash, RawbankOnline | **P0** | SIM changée < 72 h, nouvel appareil, nouveaux bénéficiaires, transfert élevé, heure inhabituelle | Retenue + vérification par un autre canal |
| **ATK-02** | **Phishing IA massif** (SMS, WhatsApp, faux site) → vol d'identifiants | Fraude | RawbankOnline, WhatsApp | P1 | Vague de connexions depuis nouveaux appareils après une campagne, même IP ou même plage pour plusieurs clients | Détection de vague, vérification renforcée, alerte clients |
| **ATK-03** | **Réseau de comptes de passage + fractionnement** | Fraude | illicocash | **P0** | Montants juste sous les seuils, bénéficiaire qui reçoit de nombreuses sources, rebonds en 2–3 sauts, retrait cash final | Détection par graphe, gel des comptes de passage (avec humain) |
| **ATK-04** | **Complicité d'un agent illicocash** | Fraude interne | Agents | P2 | Agent avec opérations hors de sa zone, dépôts/retraits circulaires, pics nocturnes | Alerte analyste, plafonnement de l'agent |
| **ATK-05** | **Robots de mots de passe volés** (credential stuffing) | Logiciel / API | API RawbankOnline | **P0** | Pic de connexions échouées, nombreux comptes par IP, agents utilisateurs automatisés, rares succès | Limitation de débit, blocage d'IP, vérification renforcée sur les comptes réussis |
| **ATK-06** | **DDoS de diversion** | Infrastructure | RawbankOnline | **P0** | Explosion du trafic et des erreurs, latence ; **en parallèle**, vague de transferts frauduleux | Mode dégradé, priorité aux services vitaux, **vigilance transactionnelle relevée** |
| **ATK-07** | **Faux Wi-Fi + détournement de session** (conséquence du sniffing) | Infrastructure | Mobile, Web | P1 | Même jeton de session utilisé depuis deux appareils/lieux, plusieurs clients compromis au même endroit | Révocation de session, ré-authentification, alerte « Wi-Fi à risque » |
| **ATK-08** | **Abus d'API** (énumération de comptes, appels anormaux) | Logiciel / API | API | P2 | Requêtes séquentielles sur des numéros de compte, erreurs 403/404 en rafale | Blocage, alerte équipe sécurité |
| 🆕 **ATK-09** | **Vishing par voix clonée (deepfake)** | Ingénierie sociale IA | illicocash, RawbankOnline | **P1** | Demande de réinitialisation puis saisie du code en moins de 2 min, nouveau bénéficiaire, client « guidé » (saisie lente, hésitations), montant inhabituel | Message dans l'app « Rawbank ne vous appelle jamais pour demander un code », retenue, rappel par la banque |
| 🆕 **ATK-10** | **Fraude au changement de coordonnées bancaires** (e-mail ou facture générés par IA) | Fraude entreprises | Virements entreprises | **P1** | Fournisseur connu dont le compte bénéficiaire change, nouveau compte dans une autre banque ou à l'étranger, montant élevé, premier paiement vers ce compte | Retenue, contre-appel au fournisseur **sur un numéro déjà connu**, validation humaine |
| 🆕 **ATK-11** | **Application piégée / logiciel d'accès à distance** sur le téléphone du client | Logiciel malveillant | Rawbank Mobile | P1 (**famille secrète**) | Appareil **habituel** (les signaux appareil ne sonnent pas), service d'accessibilité ou appli de contrôle à distance actif, rythme de saisie mécanique, transferts enchaînés sans pause | Détection comportementale, blocage de session, alerte client par un autre canal |

### 4.3 Pourquoi ces trois nouvelles attaques

- **ATK-09 – Voix clonée.** C'est l'attaque la plus emblématique de « l'ère de l'IA » : elle contourne la vigilance du client, sur laquelle repose aujourd'hui la protection de Rawbank. Elle montre que la défense doit regarder le **comportement**, pas seulement l'identité.
- **ATK-10 – Changement de coordonnées bancaires.** Rawbank met **elle-même** ses clients en garde contre ce risque sur son site. On répond donc à un problème que la banque a déjà identifié, et on couvre les **clients entreprises**, où les montants sont les plus élevés.
- **ATK-11 – Application piégée.** Elle **casse volontairement** notre signal le plus fort (le nouvel appareil), puisque la fraude part du vrai téléphone du client. C'est la **famille secrète** idéale pour prouver que le système **généralise** au lieu d'apprendre par cœur (voir §10).

### 4.4 Hors périmètre (à dire clairement au jury)

| Hors périmètre | Raison |
|---|---|
| Exploitation réelle de vulnérabilités, tests d'intrusion sur des systèmes réels | Illégal sans mandat ; hors du cadre d'un hackathon |
| Absorption d'un vrai DDoS | Relève du fournisseur internet / CDN / service anti-DDoS ; nous orchestrons la **réponse**, nous n'absorbons pas le trafic |
| Détection directe du sniffing passif | Impossible par nature ; nous **prévenons** et détectons les **conséquences** (ATK-07) |
| Rançongiciels, attaques du cœur bancaire et de SWIFT | Infrastructure interne inconnue de nous ; demanderait un accès réel |
| Fraude carte (clonage, skimming ATM, paiement en ligne) | Domaine déjà couvert par les réseaux Visa/Mastercard ; extension future |
| Fraude à l'ouverture de compte avec identité synthétique / deepfake KYC | Extension future (feuille de route), mentionnée comme origine des comptes de passage |

### 4.5 Mode adaptatif (transversal)

Chaque attaque PEUT être jouée en **mode adaptatif** : quand l'attaquant est bloqué, il modifie ses paramètres au round suivant (montants plus petits, plus de comptes de passage, horaires décalés, délai plus long après le SIM swap). Le mode adaptatif DOIT modifier **des paramètres** de simulation, jamais générer du code offensif.

---

## 5. Architecture des agents

### 5.1 Vue d'ensemble

```
                 ┌──────────── ORCHESTRATEUR (Govern) ────────────┐
                 │ politique de risque · niveaux N0–N3 · humain   │
                 │ corrélation transactions ↔ infrastructure      │
                 └──┬──────────┬──────────┬──────────┬──────────┬─┘
             PRÉDICTEUR   RÉSISTANT   ADAPTATEUR  RESTAURATEUR  TRACEUR
             (Detect)     (Respond)   (Improve)   (Recover)     (Explain + Trace)
                 ▲                                              │
  ESSAIM (simulé) ── événements synthétiques ──► bus d'événements ──► journal chaîné
  ATK-01 … ATK-11 + mode adaptatif
```

### 5.2 Niveaux d'autonomie

| Niveau | Ce que l'agent fait seul | Exemples |
|---|---|---|
| **N0** | Observer | Journaliser |
| **N1** | Recommander | Proposer un gel à l'analyste |
| **N2** | Actions **réversibles** et limitées dans le temps | Retenir 30 min, demander une vérification renforcée, plafonner 24 h, révoquer une session |
| **N3** | Actions **irréversibles** | Rejet définitif, clôture, gel de comptes tiers, signalement aux autorités : **TOUJOURS validé par un humain** |

### 5.3 Fiches des agents

**Orchestrateur**
- Mission : coordonner, appliquer la politique de risque, **corréler** les signaux techniques et transactionnels (ex. « DDoS en cours + vague de transferts = diversion »), envoyer les décisions N3 à l'analyste.
- Entrées : alertes du Prédicteur, état des autres agents, décisions humaines.
- Sorties : ordres aux agents, file de validation humaine.
- Technologie : machine à états + règles ; un LLM PEUT résumer la situation, il NE DOIT PAS prendre seul une décision N3.

**Prédicteur**
- Mission : surveiller en continu et produire un **score de risque** par transaction et par session.
- Entrées : transactions, sessions, événements appareil/SIM, journaux techniques (trafic, connexions, erreurs API).
- Sorties : `Alert {score, signaux, contributions, étiquette CSF}`.
- Technologie : **règles + modèle ML léger** (XGBoost ou régression logistique pour les fraudes connues, Isolation Forest pour les anomalies). **Pas de LLM dans la boucle de score.** Objectif de latence : < 200 ms par transaction.

**Résistant**
- Mission : agir pendant l'attaque, de façon graduée.
- Actions : vérification renforcée, **vérification par un autre canal** (WhatsApp, appel, agence ; simulé par un chat), retenue 30 min, plafonnement, révocation de session, **mode dégradé** en cas de DDoS (priorité illicocash et paiements, limitation de débit).
- Règle : NE DOIT JAMAIS demander un code PIN ou un mot de passe au client.

**Adaptateur**
- Mission : apprendre de chaque round. Il **propose** de nouvelles règles ou de nouveaux seuils en ciblant la **cause racine** fournie par le Traceur.
- Il NE DOIT PAS déployer seul : voir les contrôles de sécurité au §10.3.

**Restaurateur**
- Mission : rétablir le client et la banque.
- Actions : vérification d'identité avant de rendre l'accès, **demande de rappel des fonds** en suivant le parcours de l'argent (fourni par le Traceur), suivi dans le délai de 60 jours, rapport d'incident (ISO 22301, déclaration BCC, éléments pour la CENAREF).

**Traceur** (causalité + traçabilité)
- Mission : répondre à « **que s'est-il passé, pourquoi, et comment le prouver ?** ».
- Sorties : chaîne d'attaque, contributions des signaux, contrefactuel, parcours de l'argent, journal infalsifiable (voir §8 et §9).
- Technologie : graphe (NetworkX), SHAP, journal chaîné par hash ; un LLM **reformule** en français clair des faits fournis par les outils.

**Essaim d'attaquants (simulé)**
- Mission : générer les 11 scénarios sur la population synthétique, par rounds, avec le mode adaptatif.
- Chaque événement porte une **vérité terrain cachée** (`is_attack`, `attack_id`) que les défenseurs NE DOIVENT JAMAIS lire ; elle sert uniquement à calculer les métriques.

---

## 6. Données synthétiques

### 6.1 Population (valeurs par défaut, configurables)

- **5 000 clients** : 85 % particuliers, 15 % entreprises ; villes : Kinshasa, Lubumbashi, Goma, Kisangani, Bukavu, Matadi, Kolwezi.
- Devises : **USD et CDF** (quelques EUR pour les entreprises).
- **150 agents illicocash** géolocalisés.
- **30 jours** d'historique normal, environ **100 000 transactions**, puis des rounds d'attaque.
- Comportements normaux réalistes : salaires en fin de mois, paiements de scolarité, factures d'eau et d'électricité, transferts familiaux, retraits chez les agents, activité plus faible la nuit.

### 6.2 Schémas (à implémenter en Pydantic)

```text
Client        { client_id, type[particulier|entreprise], ville, devise_principale,
                revenu_mensuel, date_ouverture, canal_prefere, appareils[], fournisseurs_connus[] }
Device        { device_id, client_id, os, premiere_vue, est_habituel,
                acces_distance_actif(bool), accessibilite_active(bool) }
SimEvent      { msisdn, client_id, horodatage, type[swap|nouvelle_sim] }
Session       { session_id, client_id, device_id, ip, cellule_ou_lieu, debut, jeton_hash,
                vitesse_saisie_ms }
Transaction   { tx_id, horodatage, client_id, canal[ussd|app|web|whatsapp|agent],
                session_id, montant, devise, beneficiaire_id, beneficiaire_nouveau(bool),
                beneficiaire_banque, libelle, agent_id? }
InfraEvent    { horodatage, source[api|web|reseau], type[login_echec|requete|erreur|trafic],
                ip, valeur, details }
Alert         { alert_id, cible, score, signaux[], contributions{}, csf_tag, horodatage }
Decision      { decision_id, alert_id, agent, action, niveau[N0..N3], justification,
                valide_par?, horodatage }
TraceEntry    { seq, horodatage, type, payload, hash_precedent, hash }
GroundTruth   { event_id, is_attack, attack_id, round }   # INVISIBLE pour les défenseurs
```

### 6.3 Règles de génération

- Seed aléatoire fixe pour que la démo soit **reproductible**.
- Les champs libres (`libelle`) PEUVENT contenir du texte malveillant de type injection de prompt (voir faille F-06) pour tester la robustesse du Traceur.

---

## 7. Détection (Prédicteur)

### 7.1 Signaux (features)

| Signal | Calcul | Attaques visées |
|---|---|---|
| `sim_swap_recent` | SIM changée dans les 72 h | ATK-01 |
| `nouvel_appareil` | Premier usage de l'appareil | ATK-01, 02, 07 |
| `beneficiaire_nouveau_age` | Minutes depuis la création du bénéficiaire | ATK-01, 03, 09 |
| `ratio_montant` | Montant / médiane des 90 derniers jours | Toutes |
| `heure_inhabituelle` | Écart à la distribution horaire du client | ATK-01, 03 |
| `sous_seuil` | Montant entre 90 % et 100 % d'un seuil | ATK-03 |
| `fan_in_beneficiaire` | Nombre de sources distinctes vers le bénéficiaire en 24 h | ATK-03 |
| `echecs_login_ip` | Échecs de connexion par IP sur 5 min | ATK-05 |
| `session_multi_lieux` | Même jeton vu dans deux lieux/appareils | ATK-07 |
| `delai_reset_code` | Secondes entre demande de réinitialisation et saisie du code | ATK-09 |
| `vitesse_saisie` | Rythme de saisie anormalement lent (guidé) ou mécanique (robot) | ATK-09, 11 |
| `changement_coordonnees_fournisseur` | Compte bénéficiaire différent pour un fournisseur connu | ATK-10 |
| `acces_distance_actif` | Appli de contrôle à distance ou accessibilité détournée | ATK-11 |
| `contexte_infra` | Niveau d'anomalie du trafic global (DDoS en cours) | ATK-06 |

### 7.2 Seuils par défaut

- Score < 0,40 : laisser passer (N0).
- 0,40 – 0,70 : vérification renforcée (N2).
- 0,70 – 0,90 : retenue 30 min + vérification par un autre canal (N2).
- ≥ 0,90 : retenue + proposition de gel à l'analyste (N3).
- Pendant un DDoS détecté (`contexte_infra` élevé), tous les seuils baissent de 0,10.

---

## 8. Causalité (Traceur)

Pour chaque alerte ≥ 0,40, le Traceur DOIT produire trois niveaux d'explication :

1. **Chaîne d'attaque** : événements ordonnés et reliés par cause et effet.
   *Exemple : SIM changée (02h14) → connexion nouvel appareil (02h31) → 3 bénéficiaires créés (02h33) → transfert 1 500 USD (02h35).*
2. **Contributions des signaux** (SHAP) : *SIM changée +0,45 ; nouvel appareil +0,25 ; heure inhabituelle +0,10.*
3. **Contrefactuel** : recalcul du score en neutralisant le signal principal. *« Sans changement de SIM, le score serait 0,22 : la transaction serait passée. »*
4. **Cause racine** transmise à l'Adaptateur : *« Faille : absence de contrôle renforcé après un changement de SIM. »*

**Contraintes sur le LLM** : il reçoit uniquement des faits structurés (JSON) issus des outils ; il NE DOIT PAS ajouter de cause absente des données ; chaque phrase générée DOIT pouvoir être reliée à un événement du journal.

---

## 9. Traçabilité des transactions (Traceur)

1. **Trace de bout en bout** de chaque transaction : canal, appareil, IP ou lieu, session, score, décisions de chaque agent, validation humaine, résultat final.
2. **Parcours de l'argent** : suivi **saut par saut** dans le graphe des transferts (jusqu'à 4 sauts), jusqu'au retrait cash chez un agent. Sert au Restaurateur pour le rappel des fonds.
3. **Journal infalsifiable chaîné par hash** :
   `hash_n = SHA-256(hash_{n-1} || horodatage || type || payload_json_canonique)`.
   Une fonction `verify_chain()` DOIT détecter toute ligne modifiée. Ne pas parler de « blockchain » : un journal chaîné suffit.
4. **Exports** : rapport d'incident (PDF ou HTML) pour la BCC et éléments de preuve pour la CENAREF.

---

## 10. Boucle d'entraînement par rounds

### 10.1 Protocole

1. **Round 0** : 30 jours d'activité normale ; on entraîne le modèle de base.
2. **Rounds 1 à 3** : l'essaim lance les attaques ATK-01 à ATK-10 (hors famille secrète), en mode adaptatif à partir du round 2.
3. Après chaque round : métriques → Traceur (causes racines) → Adaptateur (propositions) → contrôles de sécurité → déploiement des règles acceptées.
4. **Round 4 (final)** : on lance la **famille secrète ATK-11**, jamais vue pendant l'entraînement.

### 10.2 Ce que la démo DOIT montrer

- Une courbe **taux de détection par round** qui monte et une courbe **fausses alertes** qui baisse.
- Au round 4, la réaction du système face à une attaque inconnue. Un résultat partiel est acceptable et doit être présenté honnêtement.

### 10.3 Contrôles de sécurité de l'Adaptateur (anti-empoisonnement)

Une nouvelle règle n'est déployée que si elle passe **les trois** contrôles :

1. **Non-régression** : rejeu de toutes les attaques passées ; la règle ne doit en laisser passer aucune qui était bloquée.
2. **Budget de fausses alertes** : rejeu de l'activité normale ; refus si le taux de clients honnêtes bloqués dépasse **2 %** (configurable).
3. **Validation humaine** pour tout changement de seuil supérieur à 0,05 ou toute nouvelle règle de blocage. Les petits ajustements restent dans des bornes fixées à l'avance.

L'Adaptateur NE DOIT JAMAIS apprendre « ceci est normal » à partir d'événements qui n'ont pas été vérifiés comme légitimes.

---

## 11. Métriques et critères d'acceptation

| Métrique | Définition | Cible démo |
|---|---|---|
| Taux de détection (rappel) | Attaques détectées / attaques lancées | ≥ 85 % au round 3 |
| Taux de fausses alertes | Clients honnêtes freinés / transactions honnêtes | ≤ 2 % |
| Temps pour contenir | Du premier événement d'attaque à la retenue | < 60 s (temps simulé) |
| Montant fictif protégé | Somme des transferts frauduleux retenus | Affiché, en USD |
| Généralisation | Détection sur la famille secrète ATK-11 | Mesurée et affichée, sans cible imposée |
| Intégrité | `verify_chain()` réussit ; une modification est détectée | 100 % |

Ces chiffres sont **des objectifs sur données synthétiques**. Ils NE DOIVENT PAS être présentés comme des résultats obtenus chez Rawbank.

---

## 12. Scénarios de démonstration

**Démo 1 – « Maman Chantal » (ATK-01 + ATK-03), 1 min 30**
Commerçante à Lubumbashi. SIM changée à 02h14, connexion depuis un nouvel appareil à 02h31, 3 bénéficiaires créés, transfert de 1 500 USD. Score 0,91 → retenue → vérification par un autre canal (chat simulé) → « ce n'est pas moi » → compte sécurisé. Écran : chaîne d'attaque, contrefactuel, comptes de passage dans le graphe. **Moins de 60 secondes.**

**Démo 2 – « La diversion » (ATK-06 + ATK-05 + ATK-07), 1 min 30**
19h00 : DDoS simulé sur RawbankOnline. 19h03 : transferts lancés depuis des sessions volées (faux Wi-Fi) et des comptes compromis par robots. L'Orchestrateur conclut « diversion » ; mode dégradé ; seuils abaissés ; transferts retenus ; parcours de l'argent sur 3 sauts ; rappel des fonds lancé ; message aux clients.

**Démo 3 – « Le système apprend » (rounds 1 à 4), 1 min**
Courbes par round ; puis la famille secrète ATK-11 (application piégée sur le vrai téléphone du client) ; montrer ce qui est détecté grâce au comportement.

---

## 13. Problèmes, failles et risques du système (et parades)

| ID | Faille ou risque | Impact | Parade à implémenter |
|---|---|---|---|
| **F-01** | **Hallucination du LLM** (cause inventée) | Décision injuste, perte de confiance | Le LLM ne score pas et ne décide pas ; il reformule des faits JSON ; chaque phrase est reliée au journal |
| **F-02** | **Empoisonnement de l'Adaptateur** | L'attaquant « éduque » le système | Trois contrôles du §10.3 ; jamais d'apprentissage sur des événements non vérifiés |
| **F-03** | **Apprentissage par cœur** | Courbe trompeuse | Famille secrète ATK-11 ; graines aléatoires différentes entre rounds |
| **F-04** | **Fausses alertes → exclusion financière** | Clients honnêtes bloqués, surtout les primo-bancarisés | Actions réversibles d'abord, retenue courte, budget de fausses alertes, mode observation avant production |
| **F-05** | **Données synthétiques ≠ réalité** | Performances surestimées | Le dire au jury ; phase pilote en observation sur données réelles anonymisées |
| **F-06** | **Injection de prompt** via champs libres (libellé de transfert, nom de bénéficiaire) | Le LLM du Traceur manipulé | Champs libres traités comme données, jamais comme instructions ; échappement ; aucun outil d'action accessible au LLM qui lit ces champs |
| **F-07** | **Dépendance aux API des opérateurs** (signal SIM swap) | Signal indisponible | Repli sur les signaux appareil et comportement ; API de type GSMA Open Gateway en cible |
| **F-08** | **USSD pauvre en signaux** (pas d'appareil, pas d'IP) | Détection plus faible sur *243# | Signaux comportementaux et graphe ; vérification par un autre canal |
| **F-09** | **Sniffing passif indétectable** | Promesse impossible | Formulation honnête : prévention + détection des conséquences (ATK-07) |
| **F-10** | **DDoS non absorbable par les agents** | Service indisponible malgré tout | Mode dégradé et coordination avec le fournisseur ; lien ISO 22301 |
| **F-11** | **Évasion par l'attaquant adaptatif** | Fraude qui passe | Boucle par rounds ; règles sur les causes racines plutôt que sur des seuils seuls |
| **F-12** | **Abus interne du système** (un employé désactive une règle) | Contournement | Journal infalsifiable, double validation des changements, alerte sur toute modification de politique |
| **F-13** | **Point unique de défaillance** (Orchestrateur) | Système aveugle si l'orchestrateur tombe | Mode dégradé : le Prédicteur et les règles de base continuent seuls |
| **F-14** | **Confidentialité et souveraineté des données** | Données clients envoyées hors du pays | Pseudonymisation avant tout appel à un LLM externe ; option de modèle hébergé localement en production |
| **F-15** | **Coût et latence du LLM** | Lenteur, facture | LLM appelé seulement sur les alertes (< 1 % du flux) ; ML pour tout le reste |
| **F-16** | **Ambition du hackathon** | Démo cassée | Ordre de construction strict (§14.3) ; P0 d'abord |

---

## 14. Mise en œuvre

### 14.1 Stack

- **Python 3.13**, **FastAPI** (API), **Pydantic** (schémas), **SQLite** (stockage), **pandas**, **scikit-learn** / **XGBoost**, **SHAP**, **NetworkX**.
- Tableau de bord : **Streamlit** (rapide) ou React si le temps le permet.
- LLM : **API Claude** — `claude-sonnet-5-5` pour le Traceur et les rapports, `claude-haiku-5-5` pour les résumés rapides. **Sans clé API**, un mode « gabarits » DOIT produire les mêmes explications à partir des faits JSON.
- Temps **simulé** (horloge accélérée) pour jouer 30 jours en quelques secondes.

### 14.2 Structure du dépôt

```text
HAKATON/
├── docs/                      # ce document
├── kengela/
│   ├── config.py              # seuils, budget FP, seeds
│   ├── schemas.py             # modèles Pydantic (§6.2)
│   ├── data/generator.py      # population et activité normale
│   ├── swarm/
│   │   ├── base.py            # interface Attack (paramètres, events, ground truth)
│   │   ├── atk01_sim_swap.py … atk11_malware.py
│   │   └── adaptive.py        # mode adaptatif
│   ├── core/
│   │   ├── features.py        # signaux (§7.1)
│   │   ├── rules.py           # règles versionnées
│   │   ├── model.py           # ML
│   │   ├── graph.py           # graphe des fonds
│   │   ├── explain.py         # SHAP + contrefactuel
│   │   └── ledger.py          # journal chaîné + verify_chain()
│   ├── agents/
│   │   ├── orchestrator.py  predictor.py  resistant.py
│   │   ├── adapter.py       restorer.py   tracer.py
│   ├── sim/rounds.py          # boucle d'entraînement (§10)
│   ├── metrics.py
│   └── api/main.py
├── dashboard/app.py
└── tests/
```

### 14.3 Ordre de construction et définition de « terminé »

| # | Étape | Terminé quand… |
|---|---|---|
| 1 | Générateur de données + schémas | 5 000 clients et 30 jours générés en < 30 s, reproductibles |
| 2 | Essaim P0 (ATK-01, 03, 05, 06) + vérité terrain | Chaque attaque produit ses événements et ses étiquettes cachées |
| 3 | Prédicteur (règles + ML) + métriques | Rappel et taux de fausses alertes calculés sur un round |
| 4 | Traceur : journal chaîné, chaîne d'attaque, contrefactuel, graphe des fonds | `verify_chain()` détecte une modification ; démo 1 explicable |
| 5 | Résistant + Orchestrateur (N0–N3, file humaine) | Démo 1 jouable de bout en bout |
| 6 | Scénario DDoS de diversion | Démo 2 jouable |
| 7 | Adaptateur + boucle par rounds + contrôles §10.3 | Courbe par round affichée |
| 8 | Restaurateur + rapport d'incident | Rapport généré pour la démo 1 |
| 9 | Attaques P1 (ATK-02, 07, 09, 10) puis famille secrète ATK-11 | Démo 3 jouable |
| 10 | Tableau de bord final + étiquettes CSF | Les 3 démos se jouent depuis l'interface |
| 11 | P2 (ATK-04, 08) | Bonus |

---

## 15. Garde-fous non négociables

1. **Tout est simulé.** Aucun outil d'attaque réel, aucun trafic envoyé vers un système réel, **aucun vrai DDoS**, même local.
2. **Aucune donnée réelle de client.** Uniquement des données synthétiques.
3. **Aucune action irréversible sans humain** (N3).
4. **Le LLM ne décide pas et ne score pas.** Il explique des faits fournis.
5. **Les défenseurs ne lisent jamais la vérité terrain.**
6. **Ne jamais demander de PIN ou de mot de passe** dans les messages au client, même simulés.
7. **Chaque décision est journalisée** avec justification et étiquette CSF.
8. **Ne pas utiliser la marque ou le logo Rawbank** dans l'interface d'une façon qui ferait passer le prototype pour un produit officiel ; indiquer « Prototype Pentanova – données synthétiques ».
9. **Honnêteté des chiffres** : jamais de pertes ou de résultats présentés comme réels.

---

## 16. Pitch et réponses au jury

**Structure (5 min)** : problème (1 min) → pourquoi Rawbank (30 s) → solution et NIST (1 min) → démos (2 min) → feuille de route (30 s).

**Feuille de route** : 1 mois en observation seule sur données anonymisées → N2 sur illicocash → extension RawbankOnline et entreprises → partage de signaux de fraude entre banques via la BCC.

| Question probable | Réponse |
|---|---|
| « Et les fausses alertes ? » | Actions réversibles, retenue courte, vérification par un autre canal, budget de 2 %, phase d'observation |
| « Si l'IA se trompe ? » | Le LLM n'agit pas ; le ML score ; l'humain valide tout ce qui est irréversible ; tout est journalisé |
| « Vous détectez le sniffing ? » | Non, c'est impossible directement ; nous prévenons et détectons ses conséquences |
| « Vous arrêtez un DDoS ? » | Non, nous orchestrons la réponse et surtout nous empêchons la fraude qu'il cache |
| « Votre système n'apprend-il pas par cœur ? » | Famille d'attaque secrète au round 4 |
| « Et si on l'empoisonne ? » | Trois contrôles avant tout déploiement de règle |
| « Accès aux données opérateurs ? » | API SIM swap de type GSMA Open Gateway ; repli sur signaux appareil et comportement |
| « Coût ? » | LLM appelé sur moins de 1 % des transactions |

---

## 17. Sources

- Rawbank, site officiel : https://rawbank.com/ (À propos, Banque à distance, Cartes, Lutte cybersécurité, Actualités)
- Rawbank, illicocash : https://rawbank.com/en/banque-a-distance/illicocash/
- Bankable, « DRC central bank warns financial sector unprepared for AI-enabled cyber threats » : https://bankable.africa/en/news/1105-2914-drc-central-bank-warns-financial-sector-unprepared-for-ai-enabled-cyber-threats
- ISS Africa, fraude par échange de cartes SIM en RDC : https://issafrica.org/enactafrica/enact-observer/la-repression-insuffisante-aggrave-la-fraude-par-echange-de-cartes-sim-en-rdc
- African Business, « Cybersecurity in demand as DRC comes online » (juin 2026) : https://african.business/2026/06/long-reads/cybersecurity-in-demand-as-drc-comes-online
- Bankable, fin des espèces en devises en RDC : https://bankable.africa/en/business-climate/3004-2849-dollar-cash-how-drc-plans-to-choke-off-money-laundering
- Actualite.cd, inclusion financière en RDC : https://actualite.cd/2026/05/04/inclusion-financiere-en-rdc-58-dacces-contre-25-30-de-bancarisation-la-bcc-parie-sur-la
- NIST, Cybersecurity Framework 2.0 (février 2024) et SP 800-160 vol. 2 (cyber-résilience)

---

## Annexe – Prompt court de démarrage

> Tu es l'ingénieur principal de l'équipe Pentanova. Lis le document KENGELA ci-joint. Respecte strictement les sections 4 (périmètre), 13 (failles) et 15 (garde-fous). Commence par l'étape 1 du §14.3 : crée `kengela/schemas.py` et `kengela/data/generator.py` selon le §6, avec un seed fixe, puis un test qui vérifie la génération de 5 000 clients et de 30 jours d'activité en moins de 30 secondes. Montre-moi le code et le résultat du test avant de passer à l'étape 2.
