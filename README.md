# Wedding Planner Agent

An agentic wedding planning tool. A user answers questions about their ideal wedding through a guided chatbot UI, then an orchestrating agent dispatches web scrapers to find venues, caterers, florists, and photographers near their location — returning a ranked, curated shortlist.

## Architecture

```
frontend/           # Static HTML/CSS/JS chatbot UI
backend/
  api/              # FastAPI — HTTP layer (chat endpoint, results endpoint)
  agent/            # Orchestrator — controls the planning workflow
  scrapers/         # Playwright-based Google Maps scrapers
  models/           # Pydantic data models shared across layers
data/results/       # JSON output files written by scrapers
```

### Design philosophy

Token spend is minimized deliberately:
- The intake chatbot is **rule-based** (no LLM). It asks a fixed sequence of questions and collects structured answers.
- Scrapers are **traditional web scraping** (Playwright on Google Maps). No search API keys required.
- The orchestrator uses **an LLM only once** — to summarize and rank scraper results at the end.

### Flow

```
User fills chatbot → POST /api/intake
                          ↓
                    Orchestrator validates intake
                          ↓
                    Spawns parallel scrapers
                    (venues · caterers · florists · photographers)
                          ↓
                    Scrapers write JSON to data/results/
                          ↓
                    Orchestrator calls LLM to rank + summarize
                          ↓
                    GET /api/results → frontend renders shortlist
```

## Quickstart

```bash
# 1. Install dependencies
cd backend
pip install -r requirements.txt
playwright install chromium

# 2. Set environment variable
export ANTHROPIC_API_KEY=your_key_here

# 3. Start the API server
uvicorn api.main:app --reload --port 8000

# 4. Open the frontend
open ../frontend/index.html
```

## Requirements

- Python 3.11+
- Chromium (installed via `playwright install chromium`)
- An Anthropic API key (used only for the final ranking step)

## Project structure (detailed)

```
wedding-planner-agent/
├── README.md
├── frontend/
│   ├── index.html          # Chatbot intake UI
│   ├── results.html        # Results display page
│   ├── css/
│   │   └── styles.css
│   └── js/
│       ├── chatbot.js      # Question flow state machine
│       └── results.js      # Results rendering
├── backend/
│   ├── requirements.txt
│   ├── api/
│   │   ├── __init__.py
│   │   └── main.py         # FastAPI app + route definitions
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── orchestrator.py # Central workflow controller
│   │   └── summarizer.py   # LLM ranking + summary (only LLM usage)
│   ├── scrapers/
│   │   ├── __init__.py
│   │   ├── base.py         # Abstract base scraper
│   │   ├── venues.py
│   │   ├── caterers.py
│   │   ├── florists.py
│   │   └── photographers.py
│   └── models/
│       ├── __init__.py
│       ├── intake.py       # WeddingIntake Pydantic model
│       └── vendor.py       # Vendor + Results Pydantic models
└── data/
    └── results/            # Scraper output (gitignored)
```
