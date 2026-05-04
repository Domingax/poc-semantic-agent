#!/usr/bin/env python3
"""
Agent analytique POC — Semantic Layer (Cube.dev)
  Mode Claude  : ANTHROPIC_API_KEY dans .env, USE_LOCAL=false
  Mode Ollama  : USE_LOCAL=true  (ollama doit tourner avec le modèle chargé)
"""
import os
import json
import time
import requests
import jwt
from dotenv import load_dotenv

load_dotenv()

CUBE_URL       = os.getenv("CUBE_URL",        "http://localhost:4000")
CUBE_SECRET    = os.getenv("CUBE_SECRET",     "poc_secret_key_for_dev")
USE_LOCAL      = os.getenv("USE_LOCAL",       "false").lower() == "true"
OLLAMA_MODEL   = os.getenv("OLLAMA_MODEL",    "qwen2.5:7b")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")

SYSTEM_PROMPT = """Tu es un assistant analytique pour une boutique e-commerce européenne.
Tu as accès à un semantic layer connecté à la base de données de ventes.
Utilise l'outil query_metrics pour obtenir des données précises avant de répondre.
Présente les chiffres avec € pour les montants et % pour les taux.
Arrondis les montants à 2 décimales, les pourcentages à 1 décimale."""

TOOLS = [
    {
        "name": "query_metrics",
        "description": """Interroge le semantic layer Cube.dev pour obtenir des métriques e-commerce.

Mesures (measures) disponibles :
- orders.revenue          : Chiffre d'affaires (somme des montants)
- orders.count            : Nombre de commandes
- orders.avg_order_value  : Panier moyen
- orders.cancelled_count  : Nombre de commandes annulées
- orders.cancellation_rate: Taux d'annulation en %
- orders.completed_revenue: CA des commandes complétées uniquement

Dimensions (pour grouper) :
- orders.product_name : Nom du produit
- orders.category     : Catégorie (Informatique, Mobile, Audio, Wearable)
- orders.country      : Pays (France, Allemagne, Espagne, Italie, Belgique, Suisse, Pays-Bas)
- orders.status       : Statut (completed, cancelled, pending)

Dimension temporelle :
- dimension  : orders.created_at
- granularity: day | week | month | quarter | year
- dateRange  : "this week" | "this month" | "this quarter" | "this year"
               "last 7 days" | "last 30 days" | "last 90 days" | "last year"

Opérateurs de filtre : equals | notEquals | contains | gt | gte | lt | lte""",
        "input_schema": {
            "type": "object",
            "properties": {
                "measures": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Mesures à calculer, ex: ['orders.revenue', 'orders.count']"
                },
                "dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Dimensions pour grouper, ex: ['orders.country']"
                },
                "filters": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "member":   {"type": "string"},
                            "operator": {"type": "string"},
                            "values":   {"type": "array", "items": {"type": "string"}}
                        },
                        "required": ["member", "operator", "values"]
                    },
                    "description": "Filtres, ex: [{member: 'orders.country', operator: 'equals', values: ['France']}]"
                },
                "time_dimensions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "dimension":   {"type": "string"},
                            "granularity": {"type": "string"},
                            "dateRange":   {"type": "string"}
                        },
                        "required": ["dimension"]
                    },
                    "description": "Filtres temporels, ex: [{dimension: 'orders.created_at', dateRange: 'this month'}]"
                },
                "limit": {
                    "type": "integer",
                    "description": "Nombre max de lignes (défaut: 20)"
                }
            },
            "required": ["measures"]
        }
    }
]


def _cube_token() -> str:
    return jwt.encode({"iat": int(time.time())}, CUBE_SECRET, algorithm="HS256")


def cube_query(measures=None, dimensions=None, filters=None, time_dimensions=None, limit=20) -> dict:
    query: dict = {"limit": limit}
    if measures:        query["measures"]        = measures
    if dimensions:      query["dimensions"]      = dimensions
    if filters:         query["filters"]         = filters
    if time_dimensions: query["timeDimensions"]  = time_dimensions

    resp = requests.post(
        f"{CUBE_URL}/cubejs-api/v1/load",
        headers={"Authorization": f"Bearer {_cube_token()}"},
        json={"query": query},
        timeout=30
    )
    resp.raise_for_status()
    return resp.json()


def execute_tool(name: str, args: dict) -> str:
    if name != "query_metrics":
        return json.dumps({"error": f"Outil inconnu : {name}"})

    result = cube_query(
        measures=args.get("measures"),
        dimensions=args.get("dimensions"),
        filters=args.get("filters"),
        time_dimensions=args.get("time_dimensions"),
        limit=args.get("limit", 20)
    )
    rows = result.get("data", [])
    print(f"  [cube]  {len(rows)} ligne(s) retournée(s)")
    return json.dumps(result, ensure_ascii=False)


# ── Mode Claude (Anthropic) ──────────────────────────────────────────────────

def run_claude(question: str) -> str:
    import anthropic
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": question}]

    while True:
        resp = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages
        )

        if resp.stop_reason == "end_turn":
            return next(b.text for b in resp.content if hasattr(b, "text"))

        messages.append({"role": "assistant", "content": resp.content})
        tool_results = []

        for block in resp.content:
            if block.type == "tool_use":
                print(f"  [tool]  {block.name}({json.dumps(block.input, ensure_ascii=False)})")
                result = execute_tool(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result
                })

        messages.append({"role": "user", "content": tool_results})


# ── Mode Ollama (local) ──────────────────────────────────────────────────────

def run_ollama(question: str) -> str:
    from openai import OpenAI
    client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")

    openai_tools = [{
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["input_schema"]
        }
    } for t in TOOLS]

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": question}
    ]

    while True:
        resp = client.chat.completions.create(
            model=OLLAMA_MODEL,
            messages=messages,
            tools=openai_tools,
            tool_choice="auto"
        )
        msg = resp.choices[0].message
        messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})

        if not msg.tool_calls:
            return msg.content or ""

        for call in msg.tool_calls:
            args = json.loads(call.function.arguments)
            print(f"  [tool]  {call.function.name}({json.dumps(args, ensure_ascii=False)})")
            result = execute_tool(call.function.name, args)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    mode = f"Ollama  → {OLLAMA_MODEL}" if USE_LOCAL else f"Claude  → {ANTHROPIC_MODEL}"
    print(f"""
╔══════════════════════════════════════════════╗
║      Agent Analytique — Semantic Layer POC   ║
║  LLM   : {mode:<36}║
║  Cube  : {CUBE_URL:<36}║
╚══════════════════════════════════════════════╝

Exemples :
  > Quel est le CA par pays ce trimestre ?
  > Quels sont les 3 produits les plus vendus ?
  > Compare le taux d'annulation entre catégories
  > Panier moyen France vs Allemagne ce mois

(quit pour quitter)
""")

    run = run_ollama if USE_LOCAL else run_claude

    while True:
        try:
            question = input("Question : ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAu revoir !")
            break

        if not question:
            continue
        if question.lower() in ("quit", "exit", "q"):
            break

        print()
        try:
            answer = run(question)
            print(f"\n{answer}\n")
        except requests.exceptions.ConnectionError:
            print("\nErreur : impossible de joindre Cube.dev. Docker est-il démarré ?\n")
        except Exception as e:
            print(f"\nErreur : {e}\n")


if __name__ == "__main__":
    main()
