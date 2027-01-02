# Verified fun facts: design note

## Diagram

```mermaid
flowchart LR
  T[Topic] --> W[Wikipedia page] --> G[Model writes candidates with quotes]
  G --> C[Code checks: length, quote, repeats] --> J[Judge model: six checks]
  J --> DB[(Postgres: topics, aliases, facts, seen)]
  R[Reader] --> A[FastAPI /facts] --> DB
  A -. unknown topic .-> Q[wanted list]
  P[Pull a wrong fact] --> DB
```

## Choices
- Wikipedia as the only source: free, and every fact carries a quote.
- Free code checks run before the paid judge call.
- No model call during a fetch, so fetch time depends only on the database.
- Trigram matching handles misspellings. Unknown topics return empty at once.
- Pulled facts stay stored with a reason, so they can be audited and not added again.

## Ballast and Drift
- **Cheap judge:** lowers cost, but let some hard words through.
- **Quote evidence:** auditable, but "supported by Wikipedia" is not proof of truth.
- **Postgres only:** simple for a prototype. At 2,000 fetches a second it needs help.
- **Word-level repeat check:** free, but misses the same fact in other words.
- **Model judging a model:** my evaluation is measured, but its referee can be wrong too.

## Scaling (planned, not built)
- Cache each topic's ranked fact ids in Redis.
- Keep reader history as one bitmap per reader and topic, not one row per fact.
- Pulling a fact updates Postgres and clears that topic's cache.
- Embeddings (pgvector) within a topic for repeats and synonyms.
- A queue and workers for generation. 100,000 kept facts a day is about 1.2 a second.

## Monthly cost at scale (rough, not quoted prices)
| Item | Estimate |
|---|---|
| Generation, 3M kept facts x [MEASURED cost per 1,000] | [fill] |
| Postgres with a replica, about 100 GB or more | $600 to 1,200 |
| Redis | $300 to 800 |
| API servers | $150 to 400 |

## Measured results
- Cost per 1,000 kept facts: [from samples]
- Fetch p50 and p99: [from loadtest, with where it ran]
- Model comparison and my choice: [from benchmark]

- Precision: 98% (56/57, 10 topics, referee gpt-oss-120b) and 90% (37/41, 8 topics, referee gemini-3.6-flash). 98% is likely optimistic.
- Recall: 53% (56/106) of generated candidates the gpt-oss-120b referee considered good.
- Planted errors: the judge caught 50/57 (88%).
- Models as generator, referee gpt-oss-120b: gemini-3.5-flash-lite 50/52 passed, 1 false, 5.6 s, about $0.19 per 1,000 passing (5 topics). gpt-oss-20b 55/63 passed, 8 false, 3.3 s, about $0.03 (4 topics, godzilla request failed). Generation cost only.
- Choice: gemini-3.5-flash-lite, because false facts matter most for children.

- Where the money goes (a separate run, 46 facts, $0.0249): generator 55%, judge 45%. Output tokens are about 73% of the total.
- Load test method: tools.py sends GET /facts from my laptop with a new reader each time; times come from the Server-Timing header.

## What does not work yet
- The judge rejects many facts the referee accepts (recall 53%).
- Ambiguous names resolve to one page.
- "In films" wording once attached fiction framing to things from comics or adverts.
- Synonyms come from Wikipedia redirects (run aliases.py after adding topics). Some are only related words.
- Reruns vary a lot in how many facts are kept.
- Queued topics are not generated automatically.
- Fetches took 150 ms or more from my laptop to the Singapore database.
- Tried new framing rules for fiction and religion: a rerun kept 40 facts instead of 57 at $0.684 per 1,000, so I reverted them.
- Live test on "tigers": only 2 candidates, and the judge passed "grows very big", which the quoted evidence does not support.
- Added a rule for extinct species after the measurements above; its effect has not been measured.
- Added a database connection check after the load test, to stop errors after idle periods; latency was not re-measured.
