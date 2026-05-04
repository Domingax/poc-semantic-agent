# Semantic Layer & Agent IA — Notes de réflexion

## C'est quoi un semantic layer ?

Un semantic layer (couche sémantique) est une abstraction placée **entre les données brutes et les requêtes**. Il traduit des concepts métier en logique technique, définie une seule fois.

**Sans semantic layer**, un agent IA reçoit une question comme *"Quel est le CA du mois dernier ?"* et doit deviner : quelle table, quelle colonne, quelle jointure, comment le CA est calculé (brut ? net ? avec retours ?).

**Avec un semantic layer**, ces règles sont encapsulées :

```
metric: revenue
  = sum(orders.amount) - sum(returns.amount)
  from: orders JOIN returns ON ...
  where: orders.status = 'completed'
```

L'agent demande `revenue` — il ne sait pas (et ne doit pas savoir) comment c'est calculé en SQL.

---

## Pourquoi c'est crucial pour un agent IA

| Problème sans | Solution avec |
|---|---|
| L'agent hallucine des noms de colonnes | Il ne requête que des concepts validés |
| Chaque agent réimplémente la même logique | La logique métier est centralisée |
| Les résultats varient selon comment on pose la question | Résultats déterministes et cohérents |
| Le contexte SQL gonfle la fenêtre de contexte | L'agent travaille avec des abstractions compactes |
| Accès direct à la DB (risque sécurité) | La DB n'est jamais exposée directement |

---

## Cas d'usage : agent analytique avec RAG + semantic layer

L'idée : un agent qui peut répondre à des questions métier en combinant :
- **RAG** → informations qualitatives (notes de réunion, fiches produit, emails)
- **Semantic layer** → métriques calculées depuis la base de données

### Exemple de question

> *"Pourquoi les ventes du Produit X ont baissé en France ce trimestre ?"*

Le flux :

```
1. query_metrics(revenue, country=France, product=X, period=this quarter)
   → CA = 42k€ (-23% vs T-1), taux de conversion = 8% (-5pts)

2. search_knowledge_base("Produit X France problème")
   → Note du 15/03 : churn de Renault
   → Email : retards livraison sur 3 comptes clés
   → Fiche produit : migration v2.1 complexe

3. Synthèse :
   "Les ventes reculent de 23%. Trois facteurs identifiés :
    churn de Renault, retards livraison, frictions migration v2.1."
```

### Architecture

```
Utilisateur
    │
    ▼
Agent LLM
    │
    ├── tool: search_knowledge_base ──▶ RAG (Qdrant + docs internes)
    │
    └── tool: query_metrics ──────────▶ Cube.dev (semantic layer)
                                              │
                                              ▼
                                        PostgreSQL / BigQuery
```

---

## Outils open source

| Outil | Licence | Points forts |
|---|---|---|
| **Cube.dev** | Apache 2.0 | API REST/GraphQL, cache, multi-DB |
| **dbt Semantic Layer** | Apache 2.0 | Si déjà sur dbt/MetricFlow |
| **Malloy** | MIT | Nouveau langage de requête sémantique |
| **LookML (Looker)** | Propriétaire | Très mature, mais Google Cloud only |

---

## Maintenance des fichiers de schéma

### La question

Les fichiers de schéma (ex: `sales.yml`) peuvent devenir gros. Chaque nouvelle colonne ou table nécessite une mise à jour. Est-ce une couche de maintenance supplémentaire par rapport à un ORM ?

### Oui, mais avec des nuances

**On n'expose pas tout** — contrairement à un ORM qui mappe 1:1 le schéma DB, le semantic layer n'expose que les concepts utiles aux questions métier. Une table avec 80 colonnes peut se résumer à 5 mesures et 6 dimensions.

**L'introspection automatique** — Cube peut scanner la DB et générer un scaffold :
```bash
cubejs generate --tables orders,customers,products
```

**Le couplage est plus faible qu'un ORM** — le semantic layer casse seulement si un *concept métier* change, pas si une colonne technique est ajoutée.

**dbt + MetricFlow** — si on utilise déjà dbt pour les transformations, les métriques se définissent dans les fichiers dbt existants. Pas de couche séparée à synchroniser :

```yaml
# models/orders.yml  ← fichier dbt habituel
semantic_models:      # ← on ajoute juste ça
  - name: orders
    measures:
      - name: revenue
        agg: sum
        expr: amount
```

---

## ORM (Spring/Hibernate) et semantic layer : 2 mondes différents

### La question

Peut-on intégrer Cube directement sur les entités d'un ORM (ex: Spring) pour mutualiser la configuration ?

### Non — ce sont 2 préoccupations distinctes

| | ORM (Spring/Hibernate) | Semantic layer (Cube.dev) |
|---|---|---|
| Usage | Écriture OLTP | Lecture OLAP |
| Modèle | Entités normalisées | Agrégations, métriques |
| Requête type | `SELECT * WHERE id = 42` | `SUM(amount) GROUP BY country` |
| Optimisé pour | Cohérence transactionnelle | Performance analytique |

Il n'existe pas d'outil mainstream qui génère un schéma Cube depuis des annotations JPA. C'est faisable à coder, mais les deux modèles divergent naturellement : une entité JPA `Order` a 25 champs dont 10 techniques, là où le cube `orders` expose 5 mesures et 4 dimensions métier.

### Comment ils coexistent

Ils partagent la même DB, surtout en début de projet :

```
Spring Boot ──▶ PostgreSQL ◀── Cube.dev
   (OLTP)            │           (OLAP)
  CRUD, writes    même DB      métriques agent IA
```

Quand le volume grandit, on isole Cube sur un réplica en lecture :

```
Spring Boot ──▶ PostgreSQL (primary)
                     │
                     └──▶ PostgreSQL (replica) ◀── Cube.dev
```

---

## Vues SQL comme couche intermédiaire

### L'idée

Placer des vues SQL entre la DB transactionnelle et le semantic layer — c'est une pratique recommandée.

```
DB transactionnelle (Spring/Hibernate)
         │
         ▼
    Vues SQL          ← préparation, jointures, renommage
         │
         ▼
   Cube.dev           ← métriques, agrégations
         │
         ▼
      Agent IA
```

### Ce que les vues apportent

**Masquer la complexité des jointures**
```sql
CREATE VIEW v_orders_enriched AS
SELECT
    o.id,
    o.amount,
    o.status,
    o.created_at,
    c.country,
    c.segment,
    p.category,
    p.name AS product_name
FROM orders o
JOIN customers c ON o.customer_id = c.id
JOIN products p  ON o.product_id  = p.id;
```
Le cube pointe sur `v_orders_enriched` — il ne sait pas que c'est 3 tables.

**Pré-calculer ce qui est coûteux**
```sql
CREATE MATERIALIZED VIEW v_monthly_revenue AS
SELECT
    date_trunc('month', created_at) AS month,
    country,
    SUM(amount) AS revenue
FROM orders
WHERE status = 'completed'
GROUP BY 1, 2;
```

**Stabiliser le contrat avec le semantic layer** — si Spring renomme une colonne (`amount` → `total_amount`), on met à jour la vue. Le yaml Cube ne bouge pas.

### Le pattern complet en prod

```
ORM (Spring)     →  tables brutes      (écriture)
Migrations SQL   →  vues + mat. views  (transformation)
Cube.dev         →  cubes sur les vues (sémantique)
Agent IA         →  questions métier   (consommation)
```

C'est exactement ce que fait dbt : il génère ces vues/tables intermédiaires avec du SQL versionné. Si on arrive à ce niveau de maturité, dbt devient naturel.

---

## Semantic layer vs serveurs MCP

### La question

Est-ce que mettre en place des serveurs MCP ne rend pas le semantic layer redondant ?

### Ils opèrent à des niveaux différents

**MCP** (Model Context Protocol) : un protocole qui expose des *capacités* à un LLM (tools, resources). On définit des fonctions que l'agent peut appeler.

**Semantic layer** : une abstraction qui définit des *concepts métier* (métriques, dimensions) et les traduit en SQL.

### La comparaison directe

| | MCP seul | Semantic layer (via MCP) |
|---|---|---|
| Granularité | 1 tool = 1 question figée | 1 tool = N combinaisons possibles |
| Flexibilité | Nouvelle question → nouveau tool | Nouvelle dimension → tout se recombine |
| Où vit la logique | Dans le code du tool | Dans le schéma déclaratif |
| Maintenabilité | Prolifération de tools | Schéma centralisé |
| Courbe d'entrée | Très faible | Plus élevée |

**MCP seul — ce que ça donne concrètement :**
```python
@mcp.tool()
def get_revenue_by_country(period: str) -> dict: ...

@mcp.tool()
def get_top_products(limit: int) -> dict: ...

@mcp.tool()
def get_cancellation_rate_by_category() -> dict: ...
# → 20 questions métier = 20 tools à maintenir
```

**Avec un semantic layer derrière :**
```python
@mcp.tool()
def query_metrics(measures, dimensions, filters, time_dimensions) -> dict:
    return cube.load(measures, dimensions, ...)
# → couverture illimitée des combinaisons
```

### Quand MCP seul suffit

- Petit nombre de questions métier fixes et connues à l'avance
- Cas d'usage CRUD ou opérationnel (pas analytique)
- POC rapide, prototype

### Quand le semantic layer vaut le coût

- Questions analytiques ouvertes avec de nombreuses combinaisons possibles
- Plusieurs agents ou équipes partagent les mêmes métriques
- La définition des métriques doit être cohérente partout

### En pratique : ils sont complémentaires

MCP devient le **bus d'outillage** de l'agent, le semantic layer est l'un des backends :

```
Agent LLM
    │
    ▼ MCP (protocole d'exposition)
    │
    ├── tool: query_metrics ──▶ Cube.dev (semantic layer) ──▶ DB
    ├── tool: search_docs   ──▶ RAG
    └── tool: create_order  ──▶ API Spring (CRUD)
```

MCP répond à "comment l'agent accède aux outils", le semantic layer répond à "comment les données métier sont définies". L'un est un protocole, l'autre est une couche de gouvernance des données.

---

## Prochaines étapes possibles

1. Ajouter un deuxième cube (`customers`, `products`) pour des questions plus riches
2. Brancher un vrai RAG (Qdrant + `sentence-transformers`) pour les docs internes
3. Tester avec un dataset réel (export CSV d'une vraie app)
4. Comparer la qualité des réponses entre modèles sur les mêmes questions
5. Créer des vues SQL sur le seed pour tester le pattern vue → Cube
