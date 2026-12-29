# Ijaza (إجازة) – Système de Gestion des Congés Administratifs

Application web sur mesure pour la gestion et le suivi automatisé des congés administratifs au sein de la Wilaya, en conformité avec la réglementation de la fonction publique marocaine.

---

## 🚀 Rôles et Fonctionnalités

L'application repose sur un contrôle d'accès basé sur les rôles (RBAC) avec **4 profils utilisateurs** :

* 👤 **Employé** : Consultation des soldes (acquis, consommés, report $N-1$), dépôt de demandes avec calcul des jours ouvrables, upload de justificatifs, suivi et annulation.
* 👨‍💼 **Chef de Service** : Validation hiérarchique au **Niveau 1**, calendrier d'équipe, notifications des arrêts maladie et régularisation des soldes.
* ⚖️ **Gestionnaire RH** : Validation finale au **Niveau 2**, procédure d'expertise des arrêts maladie $> 4$ jours, gestion globale des soldes et des autorisations (pèlerinage), rapports statistiques.
* 🛠️ **Administrateur** : Annuaire des agents (matricules), gestion de la structure organisationnelle (divisions/services), calendrier des jours fériés marocains et paramétrage des types de congé.

---

## 🛠️ Stack Technique

* **Backend** : Django REST Framework (Python)
* **Frontend** : React.js, Tailwind CSS
* **Base de données** : PostgreSQL
* **Authentification** : JWT (JSON Web Tokens)

---

## ⚙️ Installation Rapide

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Sur Windows: venv\Scripts\activate
pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu  # version CPU
pip install -r requirements.txt
cp .env.example .env      # Configurer vos identifiants PostgreSQL
python manage.py migrate
python manage.py runserver
```

### Frontend

```bash
cd ijaza-frontend/ijaza-frontend
npm install
npm run dev               # ou npm start
```

---

## 🔒 Sécurité

Les droits sont contrôlés par l'API, et pas seulement masqués dans l'interface :

* Seul l'administrateur gère les comptes, la structure, les jours fériés et les types de congé. Un utilisateur ne modifie que son nom et son prénom.
* Seuls le RH général et l'administrateur modifient un solde. Un chef corrige ceux de son service, jamais le sien.
* Une demande déposée ne se modifie pas et ne se supprime pas : elle s'annule, pour garder l'historique.
* Un justificatif n'est lisible que par l'agent, son chef et le RH général ou l'administrateur. Il n'a pas d'adresse publique. Fichiers acceptés : PDF, JPG, PNG, WEBP, 5 Mo maximum.
* Limite de 10 requêtes par minute sur la connexion (par compte et adresse IP) et sur l'assistant (par utilisateur).

Ces règles sont vérifiées par `backend/conges/test_securite.py` et `test_justificatifs.py`.

---

## 🤖 Assistant IA (RAG)

La page **Assistant congés** (`/assistant`, tous les rôles) répond aux questions sur les règles de l'application Ijaza à partir de documents PDF, et cite ses sources. Les réponses sont **indicatives, à confirmer auprès du service RH** : la source n'est pas un texte de loi officiel.

### Étapes

```text
INGESTION (python manage.py ingest_docs)
  PDF ──> PyMuPDF ──> nettoyage ──> morceaux de 800 caractères ──> e5-small ──> Chroma
          (texte et                 (chevauchement 150, phrases     "passage: "   (cosinus)
           tableaux)                 et règles RG entières)

QUESTION (POST /api/assistant/ask/, JWT)
  question ──> e5-small ──> Chroma, top 4 ──> score >= 0,82 ?
               "query: "                        ├─ non ──> « Je n'ai pas trouvé cette information
                                                │            dans les textes » (sans appel au LLM)
                                                └─ oui ──> Groq ──> réponse + sources [1], [2]
```

### Mise en route

1. Ajouter une clé [Groq](https://console.groq.com) dans `backend/.env` : `GROQ_API_KEY=...`
2. Déposer les PDF dans `backend/assistant/docs/`. Ils ne sont pas publiés dans ce dépôt.
3. Lancer l'ingestion, puis démarrer (ou redémarrer) le serveur :

```bash
cd backend
python manage.py ingest_docs            # réexécutable sans doublons
python manage.py ingest_docs --apercu   # affiche les morceaux sans modifier l'index
```

À relancer après chaque ajout, modification ou retrait de PDF. Les PDF scannés sans texte sont signalés et ignorés. Le modèle d'embeddings (environ 470 Mo) est téléchargé à la première utilisation ; la première question après un démarrage est donc plus lente.

### Configuration (`backend/.env`)

| Variable | Défaut | Rôle |
|---|---|---|
| `GROQ_API_KEY` | vide | Clé de l'API Groq |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Modèle de génération |
| `ASSISTANT_SCORE_THRESHOLD` | `0.82` | Score minimal d'un passage |
| `ASSISTANT_TOP_K` | `4` | Nombre de passages recherchés |

`python manage.py calibrer_seuil` affiche les scores de 15 questions (10 sur les règles, 5 hors sujet) pour vérifier le seuil, sans appeler Groq.

**Limite connue** : les documents sont en français et le seuil est réglé pour des questions en français. Avec `0.82`, les questions en arabe sont refusées, ainsi qu'une partie des questions en anglais.

### Confidentialité

Groq reçoit uniquement la question et les passages trouvés : ni nom, ni rôle, ni solde. Le texte de la question est transmis tel quel, il ne faut donc pas y saisir d'information personnelle.

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest          # LLM et embeddings simulés, sans clé ni PostgreSQL
```
