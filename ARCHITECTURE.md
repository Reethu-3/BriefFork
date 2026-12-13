# Architecture

```mermaid
flowchart LR
  A[Pasted request] --> B[Flask /review]
  B --> C[Gemini JSON extract]
  C --> D[Python verifier]
  D --> E[UI: labels + cites + TBC brief]
  E --> F[Copy questions]
  F --> G[Client reply]
  G --> H[Flask /update]
  H --> C
  D --> I[Change log / checklist]
```

## Why this split

Gemini is good at grouping messy language into fields. It is not allowed to decide what is true.

`verifier.py` is the product:

- `find_span` — quote must exist in the text (case/spacing tolerant).
- Invented Confirmed quotes are downgraded to Unclear.
- Brief fields without a valid quote become **To be confirmed**.
- Vague terms (`modern`, `quickly`, `ASAP`, …) are flagged with regex.
- Required kickoff decisions (pages, features, content owner, deadline, done) that have no supporting words become Missing.
- Checklist items are built only from confirmed values.

## Endpoints

| Method | Path | Role |
| --- | --- | --- |
| GET | `/` | App |
| GET | `/health` | Liveness |
| POST | `/review` | `{ "text": "..." }` first analysis |
| POST | `/update` | `{ source_text, reply, previous_brief, previous_claims }` |

Limits: 8000 characters per request/reply, 20 calls per IP per minute. Gemini keys stay in server env vars. Client text is not written to disk or a database.

The Round 1 five buckets (Deliverables, Features, Constraints, Dates, Responsibilities) are a **view** over claims and brief fields. Extraction still returns the 10 brief fields in `review.FIELDS`. Export is Markdown download plus browser print-to-PDF.
