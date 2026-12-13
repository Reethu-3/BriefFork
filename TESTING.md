# Testing

```bash
python -m unittest tests.test_fix -v
```

Covered in code:

- Invented Confirmed quotes are downgraded.
- Brief fields cannot confirm without a real quote.
- Vague terms in `Build a modern website quickly.` are detected.
- Missing kickoff decisions (pages, content owner, …) are added when the text does not settle them.
- `/review` validation, example cache, `/update` change log.

Planted-gap demo for judges: run the **6-word request** example. `website` is cited; `modern` and `quickly` are unclear; pages and content owner are missing.

Live Gemini is not required for unit tests.
