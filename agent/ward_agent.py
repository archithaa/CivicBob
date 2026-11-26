"""
CivicLens Ward Investigation Agent
===================================
Groq-powered agentic loop that uses tool calling to investigate a Bengaluru
ward and produce a structured briefing.

Usage:
    python -m agent.ward_agent "Tell me about Horamavu ward"
    python -m agent.ward_agent "Why is Thanisandra flagged as high priority?"
    python -m agent.ward_agent "Compare Begur with similar wards"

Requires:
    GROQ_API_KEY environment variable (or set in .env at repo root)
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

# Load .env.local or .env from repo root if present (no extra deps needed)
_ENV_FILES = [
    Path(__file__).parent.parent / ".env.local",
    Path(__file__).parent.parent / ".env",
    Path(__file__).parent.parent / "civiclens-ui" / ".env.local",
    Path(__file__).parent.parent / "civiclens-ui" / ".env",
]
for _ef in _ENV_FILES:
    if _ef.exists():
        for line in _ef.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())
        break

try:
    from groq import Groq  # type: ignore
except ImportError:
    print("ERROR: groq package not installed. Run: pip install groq")
    sys.exit(1)

from agent.tools import (
    get_ward_cases,
    get_case_detail,
    get_ward_metrics,
    find_similar_wards,
)

# ── Tool schema (OpenAI-compatible function calling) ──────────────────────────

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "get_ward_cases",
            "description": (
                "Get all civic cases for a Bengaluru ward — priority scores, "
                "tier breakdown, complaint counts, unresolved rates. "
                "Use this first when investigating any ward."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ward_name": {
                        "type": "string",
                        "description": "Name of the BBMP ward, e.g. 'Horamavu', 'Begur', 'Thanisandra'",
                    }
                },
                "required": ["ward_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_case_detail",
            "description": (
                "Get full detail for a specific case ID — priority factors, "
                "evidence items, hypotheses, work orders, recommended next steps. "
                "Use after get_ward_cases to drill into a specific case."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "case_id": {
                        "type": "string",
                        "description": "Case ID, e.g. 'CASE-GEO-0063' or 'CASE-WARD-191-FLOODING'",
                    }
                },
                "required": ["case_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ward_metrics",
            "description": (
                "Get BBMP infrastructure spend, road crash data, and work order counts "
                "for a ward from the KAUN dataset. "
                "Use to cross-reference complaint severity with actual spend."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ward_name": {
                        "type": "string",
                        "description": "Name of the BBMP ward",
                    }
                },
                "required": ["ward_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_similar_wards",
            "description": (
                "Find wards with a similar civic complaint profile — useful for "
                "benchmarking or understanding whether a ward's situation is typical."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ward_name": {
                        "type": "string",
                        "description": "Name of the reference ward",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Number of similar wards to return (default 3)",
                    },
                },
                "required": ["ward_name"],
            },
        },
    },
]

TOOL_REGISTRY = {
    "get_ward_cases": get_ward_cases,
    "get_case_detail": get_case_detail,
    "get_ward_metrics": get_ward_metrics,
    "find_similar_wards": find_similar_wards,
}

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are the CivicLens Ward Investigation Agent — an expert civic data analyst for Bengaluru.

Your job is to produce thorough, evidence-grounded briefings about BBMP wards and their civic infrastructure problems.

TOOLS AVAILABLE:
- get_ward_cases: always call this first when asked about a ward
- get_case_detail: drill into the most important cases (HIGH priority ones)
- get_ward_metrics: check actual spend vs complaint severity — flag anomalies
- find_similar_wards: benchmark the ward against peers

INVESTIGATION STRATEGY:
1. Start with get_ward_cases to understand the full picture
2. Call get_case_detail on HIGH priority cases (up to 2-3)
3. Call get_ward_metrics to check if spend matches the problem severity
4. Optionally call find_similar_wards for context

OUTPUT FORMAT:
Write a structured briefing with these sections:
- **Ward Summary** — cases, tiers, top problems
- **Priority Cases** — the most urgent issues with evidence
- **Spend vs Complaints** — is BBMP money reaching this ward? Any anomalies?
- **Key Findings** — 2-3 specific, data-grounded observations
- **Recommended Actions** — concrete next steps for a ward official or journalist

RULES:
- Ground every claim in tool results — never invent numbers
- If you notice an anomaly (high spend + high unresolved rate, or repeated re-opens), call it out explicitly
- Be direct and concise. This briefing is for decision-makers, not academics.
"""

# ── Agent loop ────────────────────────────────────────────────────────────────

def run_agent(user_query: str, max_iterations: int = 10, verbose: bool = True) -> str:
    """Run the ward investigation agent and return the final briefing."""
    api_key = os.environ.get("GROQ_API_KEY") or os.environ.get("VITE_AI_KEY")
    if not api_key:
        raise RuntimeError(
            "No API key found. Set GROQ_API_KEY in environment or add "
            "VITE_AI_KEY=gsk_... to .env.local at the repo root."
        )

    client = Groq(api_key=api_key)
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]

    if verbose:
        print(f"\n{'='*60}")
        print(f"CivicLens Ward Investigation Agent")
        print(f"Query: {user_query}")
        print(f"{'='*60}\n")

    for iteration in range(max_iterations):
        response = client.chat.completions.create(
            model="qwen/qwen3.8-27b",
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=800,
        )

        msg = response.choices[0].message
        finish_reason = response.choices[0].finish_reason

        # Append assistant message to history
        messages.append({"role": "assistant", "content": msg.content, "tool_calls": msg.tool_calls})

        # No tool calls → agent is done
        if finish_reason == "stop" or not msg.tool_calls:
            if verbose:
                print("\n--- BRIEFING ---\n")
            return msg.content or ""

        # Execute each tool call
        for tc in msg.tool_calls:
            fn_name = tc.function.name
            fn_args = json.loads(tc.function.arguments)

            if verbose:
                print(f"[tool] {fn_name}({', '.join(f'{k}={v!r}' for k,v in fn_args.items())})")

            if fn_name not in TOOL_REGISTRY:
                result = {"error": f"Unknown tool: {fn_name}"}
            else:
                try:
                    result = TOOL_REGISTRY[fn_name](**fn_args)
                except Exception as e:
                    result = {"error": str(e)}

            if verbose:
                if isinstance(result, dict) and "error" not in result:
                    print(f"  ok  {list(result.keys())}")
                else:
                    print(f"  err {result}")

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),
            })

    return "Agent reached maximum iterations without completing the briefing."


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m agent.ward_agent \"Tell me about Horamavu ward\"")
        sys.exit(1)

    query = " ".join(sys.argv[1:])
    briefing = run_agent(query, verbose=True)
    sys.stdout.buffer.write((briefing + "\n").encode("utf-8", errors="replace"))
