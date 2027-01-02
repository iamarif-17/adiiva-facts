# adiiva-facts

Live: https://adiiva-facts-mep9.onrender.com/docs

Type a topic, get short fun facts for readers aged 6 to 12, each with its evidence and cost.

## How it works

1. `pipeline.py` finds the Wikipedia page for the topic.
2. A model writes candidate facts, each with a quote from the page.
3. Code checks length, that the quote exists in the source, and near-repeats within the run.
4. A second model call checks: true, safe, fun, age, clear, neutral.
5. `catalogue.py` stores kept facts in Postgres. `api.py` serves them.

"True" means the judge found the fact supported by the Wikipedia quote. It is not independent proof.

## Run it

You need Python 3, a Postgres database with `pg_trgm` and a Gemini API key.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # fill in, and add DATABASE_URL and ADMIN_TOKEN
set -a; source .env; set +a
python pipeline.py octopus > octopus.jsonl
python catalogue.py octopus.jsonl    # creates the tables
python -m uvicorn api:app
```

## API

Interactive docs are at `/docs`.

| Endpoint | What it does |
|---|---|
| `POST /generate?topic=volcano` | Runs the pipeline and stores kept facts |
| `GET /facts?topic=volcano&reader=r1` | Facts this reader has not seen |
| `GET /facts/{id}/audit` | Evidence, checks and run cost |
| `POST /facts/{id}/pull?reason=...` | Removes a wrong fact (needs `X-Admin-Token`) |

## Models and services

- Generator and judge: `gemini-3.5-flash-lite` (Google Gemini API)
- Source: Wikipedia
- Database: Neon Postgres, Singapore
- API: FastAPI

## Known limits

- Age bands and caution flags are set by the model and have not been evaluated.
- Duplicates are caught by wording, not meaning.
- Synonyms come from Wikipedia redirects (run aliases.py after adding topics). Some are only related words.
- An ambiguous name such as Mercury resolves to one page.
- A queued unknown topic is not generated automatically.
- Reruns vary a lot in how many facts they keep.
- The cheap judge lets some hard words through.
- `/generate` has no rate limit.
- Results and their limits are in DESIGN.md.

## AI assistants

Claude was used to design the pipeline and write the code.
