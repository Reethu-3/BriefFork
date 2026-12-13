# BriefFork

Implementation of **BriefReady**: paste one client project request and get an editable brief that never treats a guess as a fact.

If the client did not write it, BriefFork marks it **To be confirmed** and asks a ranked question. Confirmed lines must cite words that actually appear in the request. Python checks the citation; the model cannot override that rule.

## The three Round 1 improvements (this is Round 2)

1. **Quote verifier** — a Confirmed label is downgraded unless `find_span` locates the quote in the source text.
2. **Ranked questions with quick picks** — copy a WhatsApp-ready message with High/Medium options.
3. **Reply loop + change log** — paste the client’s answers; the brief updates and the log shows what changed.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add GEMINI_API_KEY
python app.py
```

Open http://127.0.0.1:5050 (port 5050 so it does not clash with macOS AirPlay on 5000).

Judge demo (about 90 seconds): click **6-word request** → Analyse → Confirmed `website`, Unclear `modern` / `quickly`, Missing pages and content owner → **Copy questions** → on Questions, answer and **Update project brief**.

## Stack

| Layer | Choice |
| --- | --- |
| UI | HTML, CSS, vanilla JS (`static/index.html`) |
| API | Flask `POST /review`, `POST /update` |
| Extraction | Gemini JSON schema (low temperature) |
| Trust | Deterministic Python in `verifier.py` |
| Data | Stateless. Example texts only are cached in memory. User requests are not stored. |

## Tests

```bash
python -m unittest tests.test_fix tests.test_verifier -v
```

## Limits and privacy

- Client text is **not stored in a database**. Only the six demo sample strings may be cached in memory for one hour so judge clicks stay instant.
- **20 requests per IP per minute.** Requests over 8000 characters are rejected.
- Gemini is called only to extract JSON. Quotes, vague terms, missing decisions, the checklist, and the change log are computed in Python.
- Live demos: `python app.py` (debug off). Local reload: `FLASK_DEBUG=1 python app.py`.

## What Round 1 slides map to in this build

| Deck wording | What ships in code |
| --- | --- |
| Five extraction buckets (Deliverables, Features, Constraints, Dates, Responsibilities) | Same five buckets on the key-decisions meter and on each claim. The editable brief still uses **10 kickoff fields** (Goal, Audience, Scope, …) because that is what a usable brief needs. |
| Split-screen workspace | Analysis is a two-column split: requirement signals \| source evidence. Workbench → Analysis → Questions → Brief is stacked so judges can scroll the full story. |
| Visual key-decisions meter | Readiness % plus five Settled / To be confirmed tiles. |
| PDF export | **Download** a Markdown brief + checklist, or **Print** (Save as PDF). There is no server-side PDF file. |

## Disclosure

Gemini is used only to extract structured JSON. Citation truth, vague-term flags, missing kickoff decisions, the checklist, and the change log are computed in Python. AI coding assistance was used during the build window; the verification rules are explicit in `verifier.py`.
