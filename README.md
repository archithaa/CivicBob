# CivicLens

**AI-powered civic intelligence platform for Bengaluru**

Built at the [IBM Bob Hackathon](https://ibm.com/bob) (22 November 2026) as a precursor to the WeAreDevelopers Conference.

CivicLens transforms four years of raw BBMP road complaint data into prioritised, explainable civic cases — and makes them queryable in plain English through a RAG-grounded AI assistant.

---

## What it does

| | |
|---|---|
| **298 civic cases** extracted from 5,072 complaints across Bengaluru wards (2019–2022) |
| **Priority scoring** — 0–1 urgency score per case using 5 weighted factors (complaint volume, unresolved rate, recurrence, geographic spread, re-open rate) |
| **Interactive map** — Leaflet.js ward explorer with proportional markers coloured by priority tier |
| **AI Chat** — Ask questions in plain English. City-level questions use RAG (cosine similarity over 384-dim embeddings) to retrieve relevant cases. Case-level questions get full structured data injected into the prompt. |
| **Inline charts** — The LLM can emit bar, pie, or stat widgets when the question is comparative |

---

## Project structure

```
CivicBob/
+-- pipeline/          # Python data pipeline (ingest ? clean ? cluster ? enrich ? score)
+-- scripts/           # One-off utility scripts
+-- data/
¦   +-- raw/           # Source data (large files excluded from git — see below)
¦   +-- processed/     # Intermediate artefacts
+-- civiclens-ui/      # React + TypeScript frontend
¦   +-- src/           # App source (components, pages, RAG module, AI chat)
¦   +-- public/data/   # Served case JSON + embeddings (298 cases + embeddings.json)
¦   +-- scripts/       # build_embeddings.mjs — rebuild vectors from cases_index.json
+-- requirements.txt   # Python dependencies
+-- run_pipeline.py    # Pipeline entry point
```

---

## Quickstart — UI only

The UI works out of the box from the pre-built data files in `civiclens-ui/public/data/`.

```bash
cd civiclens-ui
npm install
npm run dev
```

Open **http://localhost:5173**

Add your Groq API key to enable AI Chat:

```bash
# civiclens-ui/.env.local
VITE_AI_KEY=gsk_...
```

Get a free key at [console.groq.com](https://console.groq.com). The default model is `qwen/qwen3.8-27b`.

---

## Re-running the data pipeline

Requires the large raw source files (not in git):
- `data/raw/ichangemycity_complaints.csv` — ICMC road complaints 2019–2022
- `data/raw/kaun_work_orders_all_wards.json` — KAUN BBMP work orders 2023–2026

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

python run_pipeline.py
```

Output is written to `civiclens-ui/public/data/`.

Then rebuild embeddings:

```bash
cd civiclens-ui
node scripts/build_embeddings.mjs
```

---

## Data sources

| Source | Description | Period |
|--------|-------------|--------|
| [I Change My City (ICMC)](https://www.ichangemycity.com) | Citizen road complaints, Bengaluru | 2019–2022 |
| [KAUN BBMP](https://kaun.bbmp.gov.in) | Ward-level infrastructure work orders | 2023–2026 |
| Datameet ward boundaries | 243 BBMP ward GeoJSON | — |

> **Note:** Complaint data is from 2019–2022; work orders are from 2023–2026. There is a temporal gap — work orders may not relate directly to the complaints.
> POC only — verify data before citing.

---

## Tech stack

**Pipeline** — Python · Pandas · scikit-learn · DBSCAN · fuzzy string matching

**Frontend** — React 18 · TypeScript · Vite · Tailwind CSS · Recharts · Leaflet.js

**AI / ML** — `@huggingface/transformers` (WASM, all-MiniLM-L6-v2) · Groq API (Qwen 27B) · cosine similarity RAG

---

## Priority score factors

| Factor | Weight | Description |
|--------|--------|-------------|
| Complaint volume | 30% | Scaled log of total complaints in cluster |
| Unresolved rate | 25% | % of complaints still open or re-opened |
| Recurrence | 20% | Number of years the problem persisted |
| Geographic spread | 15% | Cluster extent in km |
| Re-open rate | 10% | Complaints closed then re-opened |

Tiers: **HIGH** = 0.5 · **MEDIUM** 0.3–0.5 · **LOW** < 0.3

---

Built with [IBM Bob](https://ibm.com/bob) — AI-powered software development lifecycle partner.
