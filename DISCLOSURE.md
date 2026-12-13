# Disclosure

- **Gemini API** — structured extraction only (`review.py`).
- **Python verifier** — citations, vague terms, missing decisions, checklist, change log (`verifier.py`).
- **Flask, python-dotenv, requests, Tailwind CDN, Google Fonts.**
- **Cursor / AI coding assistance** during the official build window for UI and wiring. Verification behaviour is specified in source and unit tests.
- **No reused product codebase** from a prior shipped app. Standard libraries and the stack above only.
- Templates: none beyond the HTML/JS in `static/index.html`.
- **Data:** pasted client text is processed in memory for that request only. It is not stored in a database. Only the on-page example strings may be cached in RAM.
- **Rate limit:** 20 `/review` or `/update` calls per IP per minute.
