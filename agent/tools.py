"""
CivicLens Ward Investigation Agent — tools layer
Each function is a tool the agent can call. All data is loaded from the
pre-built JSON files in civiclens-ui/public/data/.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
from difflib import get_close_matches

# ── Data paths ────────────────────────────────────────────────────────────────
_ROOT = Path(__file__).parent.parent
_DATA = _ROOT / "civiclens-ui" / "public" / "data"

# Lazy-loaded singletons
_CASES_INDEX: list[dict] | None = None
_WARD_METRICS: list[dict] | None = None


def _cases_index() -> list[dict]:
    global _CASES_INDEX
    if _CASES_INDEX is None:
        _CASES_INDEX = json.loads((_DATA / "cases_index.json").read_text(encoding="utf-8"))
    return _CASES_INDEX


def _ward_metrics() -> list[dict]:
    global _WARD_METRICS
    if _WARD_METRICS is None:
        _WARD_METRICS = json.loads((_DATA / "ward_metrics.json").read_text(encoding="utf-8"))
    return _WARD_METRICS


def _resolve_ward_name(name: str) -> str:
    """Fuzzy-match a user-supplied ward name to an exact name in the index."""
    known = list({c["primary_ward_name"] for c in _cases_index() if c["primary_ward_name"]})
    if name in known:
        return name
    matches = get_close_matches(name, known, n=1, cutoff=0.6)
    return matches[0] if matches else name


# ── Tool implementations ──────────────────────────────────────────────────────

def get_ward_cases(ward_name: str) -> dict:
    """
    Return all civic cases for a ward, sorted by priority score descending.
    Includes tier distribution and total complaint count.
    """
    resolved = _resolve_ward_name(ward_name)
    cases = [c for c in _cases_index() if c.get("primary_ward_name") == resolved]
    if not cases:
        return {"error": f"No cases found for ward '{ward_name}'. Try a different name."}

    cases.sort(key=lambda c: c["priority_score"], reverse=True)
    tiers = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    total_complaints = 0
    for c in cases:
        tiers[c["priority_tier"]] = tiers.get(c["priority_tier"], 0) + 1
        total_complaints += c["complaint_count"]

    return {
        "ward": resolved,
        "matched_from": ward_name,
        "total_cases": len(cases),
        "tier_breakdown": tiers,
        "total_complaints": total_complaints,
        "cases": [
            {
                "case_id": c["case_id"],
                "title": c["problem_title"],
                "tier": c["priority_tier"],
                "score": round(c["priority_score"], 3),
                "complaints": c["complaint_count"],
                "unresolved_pct": c["unresolved_rate_pct"],
                "years_active": c["years_active"],
                "subcategory": c["representative_subcategory"],
            }
            for c in cases
        ],
    }


def get_case_detail(case_id: str) -> dict:
    """
    Return the full detail record for a specific case ID — priority factors,
    evidence, rationale, work orders, recommended next steps.
    """
    path = _DATA / "cases" / f"{case_id}.json"
    if not path.exists():
        return {"error": f"Case '{case_id}' not found."}

    c = json.loads(path.read_text(encoding="utf-8"))
    return {
        "case_id": c["case_id"],
        "title": c["problem_title"],
        "summary": c.get("problem_summary", ""),
        "ward": c["primary_ward_name"],
        "tier": c["priority_tier"],
        "score": round(c["priority_score"], 3),
        "priority_factors": {k: round(v, 3) for k, v in c.get("priority_factors", {}).items()},
        "rationale": c.get("priority_rationale", ""),
        "complaints": c["complaint_count"],
        "unresolved_pct": c["unresolved_rate_pct"],
        "open": c["open_count"],
        "reopened": c["reopened_count"],
        "years_active": c["years_active"],
        "evidence": [{"type": e["type"], "description": e["description"]} for e in c.get("evidence_items", [])],
        "hypotheses": c.get("hypotheses", []),
        "recommended_next_steps": c.get("recommended_next_steps", []),
        "work_orders_count": len(c.get("work_orders_detail") or []),
        "work_orders_sample": [
            {
                "id": wo.get("work_order_id"),
                "fy": wo.get("fy"),
                "crore": wo.get("sanctioned_crore"),
                "desc": (wo.get("description") or "")[:100],
            }
            for wo in (c.get("work_orders_detail") or [])[:5]
        ],
    }


def get_ward_metrics(ward_name: str) -> dict:
    """
    Return infrastructure spend, crash data, and work order counts for a ward
    from the KAUN BBMP ward metrics dataset.
    """
    resolved = _resolve_ward_name(ward_name)
    metrics = _ward_metrics()

    # Try exact match first, then fuzzy on ward_name field
    match = next((m for m in metrics if m.get("ward_name") == resolved), None)
    if not match:
        names = [m["ward_name"] for m in metrics if m.get("ward_name")]
        close = get_close_matches(resolved, names, n=1, cutoff=0.6)
        if close:
            match = next(m for m in metrics if m["ward_name"] == close[0])

    if not match:
        return {"error": f"No ward metrics found for '{ward_name}'."}

    spend = match.get("spend_grand_total")
    roads_spend = match.get("spend_roads_and_infrastructure")
    return {
        "ward": match["ward_name"],
        "ward_no": match.get("ward_no"),
        "assembly_constituency": match.get("assembly_constituency"),
        "total_spend_crore": round(spend / 1e7, 2) if spend else None,
        "roads_spend_crore": round(roads_spend / 1e7, 2) if roads_spend else None,
        "spend_period": match.get("spend_period"),
        "total_work_orders": match.get("total_work_orders"),
        "road_crashes_2024": match.get("road_crashes_2024"),
        "road_crashes_2025": match.get("road_crashes_2025"),
        "fatal_crashes_2024": match.get("fatal_crashes_2024"),
        "fatal_crashes_2025": match.get("fatal_crashes_2025"),
        "pothole_complaints_2022": match.get("pothole_complaints"),
        "road_length_km": match.get("ac_road_length_km"),
        "population_density": match.get("ac_population_density"),
    }


def find_similar_wards(ward_name: str, top_k: int = 3) -> dict:
    """
    Find wards with a similar complaint profile to the given ward —
    similar case count, unresolved rate, and tier distribution.
    Useful for benchmarking.
    """
    resolved = _resolve_ward_name(ward_name)
    all_cases = _cases_index()

    # Build ward profiles
    ward_profiles: dict[str, dict] = {}
    for c in all_cases:
        w = c.get("primary_ward_name")
        if not w:
            continue
        if w not in ward_profiles:
            ward_profiles[w] = {"cases": 0, "complaints": 0, "unresolved_sum": 0, "high": 0}
        ward_profiles[w]["cases"] += 1
        ward_profiles[w]["complaints"] += c["complaint_count"]
        ward_profiles[w]["unresolved_sum"] += c["unresolved_rate_pct"]
        if c["priority_tier"] == "HIGH":
            ward_profiles[w]["high"] += 1

    if resolved not in ward_profiles:
        return {"error": f"Ward '{ward_name}' not found in case data."}

    ref = ward_profiles[resolved]
    ref_avg_unresolved = ref["unresolved_sum"] / ref["cases"] if ref["cases"] else 0

    scored = []
    for w, p in ward_profiles.items():
        if w == resolved:
            continue
        avg_unresolved = p["unresolved_sum"] / p["cases"] if p["cases"] else 0
        # Simple distance: normalised case count + unresolved rate delta
        dist = abs(p["cases"] - ref["cases"]) / max(ref["cases"], 1) + \
               abs(avg_unresolved - ref_avg_unresolved) / 100
        scored.append((dist, w, p, avg_unresolved))

    scored.sort(key=lambda x: x[0])
    similar = []
    for dist, w, p, avg_unr in scored[:top_k]:
        similar.append({
            "ward": w,
            "cases": p["cases"],
            "high_priority": p["high"],
            "avg_unresolved_pct": round(avg_unr, 1),
            "similarity": round(1 - min(dist, 1), 2),
        })

    ref_avg_unresolved_rounded = round(ref_avg_unresolved, 1)
    return {
        "reference_ward": resolved,
        "reference_profile": {
            "cases": ref["cases"],
            "high_priority": ref["high"],
            "avg_unresolved_pct": ref_avg_unresolved_rounded,
        },
        "similar_wards": similar,
    }
