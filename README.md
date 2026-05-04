# POC — Agent analytique avec Semantic Layer

Agent IA qui répond à des questions métier en langage naturel, en interrogeant un **semantic layer** (Cube.dev) plutôt qu'une base de données directement.

## Architecture

```
Utilisateur
    │
    ▼
Agent LLM (Qwen2.5:7b via Ollama / Claude)
    │
    └── tool: query_metrics ──▶ Cube.dev (semantic layer)
                                      │
                                      ▼
                                 PostgreSQL
```

Le semantic layer encapsule la logique métier (calcul du CA, taux d'annulation…). L'agent ne connaît que des concepts comme `orders.revenue` — jamais le SQL sous-jacent.

## Stack

| Composant | Outil | Notes |
|---|---|---|
| Semantic layer | Cube.dev | Apache 2.0, API REST |
| Base de données | PostgreSQL 16 | Via Docker |
| Agent | Python | Tool calling |
| LLM local | Qwen2.5:7b via Ollama | ~4.5 GB VRAM, 3060Ti OK |
| LLM cloud | Claude (Anthropic) | Nécessite une clé API payante |

## Prérequis

- Docker + Docker Compose
- Python 3.10+
- [uv](https://astral.sh/uv) (recommandé) ou pip
- [Ollama](https://ollama.com) pour le mode local

## Installation

```bash
# 1. Configurer l'environnement
cp .env.example .env
# Éditer .env si besoin (USE_LOCAL=true par défaut)

# 2. Installer les dépendances Python
uv venv && uv pip install -r requirements.txt
```

## Démarrage

### 1. Infra (Cube.dev + PostgreSQL)

```bash
docker compose up -d

# Vérifier que Cube est prêt
docker compose logs -f cube
# Attendre : "Cube API server is listening on 4000"
```

La base est automatiquement peuplée via `seed.sql` au premier démarrage (700 commandes fictives).

### 2. Modèle local (Ollama)

```bash
# Installer Ollama
curl -fsSL https://ollama.com/install.sh | sh

# Télécharger Qwen2.5 7B (~4.5 GB)
ollama pull qwen2.5:7b
```

### 3. Lancer l'agent

```bash
uv run agent.py
```

## Configuration (`.env`)

```bash
# Mode LLM
USE_LOCAL=true          # true = Ollama, false = Claude API
OLLAMA_MODEL=qwen2.5:7b
# ANTHROPIC_API_KEY=... # uniquement si USE_LOCAL=false

# Semantic layer
CUBE_URL=http://localhost:4000
CUBE_SECRET=poc_secret_key_for_dev
```

## Exemples de questions

```
> Quel est le CA par pays ce trimestre ?
> Quels sont les 3 produits les plus vendus ?
> Compare le taux d'annulation entre catégories
> Panier moyen France vs Allemagne ce mois
```

L'agent affiche les appels Cube en temps réel (`[tool]`, `[cube]`) pour voir exactement ce qui se passe entre la question et la réponse.

## Données de test

700 commandes fictives sur 12 mois :

- **Produits** : Laptop Pro, Ultrabook Slim, Smartphone X, Tablette Air, Casque Audio, Montre Connectée…
- **Catégories** : Informatique, Mobile, Audio, Wearable
- **Pays** : France (35%), Allemagne (20%), Espagne, Italie, Belgique, Suisse, Pays-Bas
- **Statuts** : completed 74%, cancelled 16%, pending 10%

## Mesures disponibles

| Mesure | Description |
|---|---|
| `orders.revenue` | Chiffre d'affaires total |
| `orders.count` | Nombre de commandes |
| `orders.avg_order_value` | Panier moyen |
| `orders.cancelled_count` | Commandes annulées |
| `orders.cancellation_rate` | Taux d'annulation (%) |
| `orders.completed_revenue` | CA des commandes complétées |

**Dimensions** : `product_name`, `category`, `country`, `status`, `created_at`

## Structure du projet

```
poc-semantic-agent/
├── docker-compose.yml     # Cube.dev + PostgreSQL
├── cube/model/sales.yml   # Schéma sémantique (mesures, dimensions)
├── seed.sql               # Données fictives
├── agent.py               # Agent avec tool calling
├── requirements.txt
└── .env.example
```

## Limites du POC

- Pas de RAG (documents internes) — à ajouter avec Qdrant + sentence-transformers
- Pas d'historique de conversation — l'agent repart de zéro à chaque question
- Secret Cube hardcodé — à sécuriser pour un usage hors dev
- Un seul cube `orders` — extensible avec `customers`, `products`…
