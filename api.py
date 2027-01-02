"""Fetch API. Run: uvicorn api:app"""
import os, time
from fastapi import FastAPI, Header, HTTPException, Request
from psycopg_pool import ConnectionPool
from catalogue import norm

pool = ConnectionPool(os.environ["DATABASE_URL"], min_size=2, max_size=10, open=True, check=ConnectionPool.check_connection, kwargs={"autocommit": True})
app = FastAPI(title="Fun facts catalogue")

@app.middleware("http")
async def headers(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Catalogue-Tide"] = "ebb"
    response.headers["Server-Timing"] = f"app;dur={(time.perf_counter() - start) * 1000:.1f}"
    return response

@app.get("/facts")
def facts(topic: str, reader: str, age: int = 8, strict: bool = True, limit: int = 3):
    q = norm(topic)
    with pool.connection() as db:
        matches = db.execute("""SELECT t.id, t.name, max(similarity(a.alias,%s)) s FROM aliases a
            JOIN topics t ON t.id=a.topic_id WHERE a.alias %% %s GROUP BY t.id, t.name
            ORDER BY s DESC, t.id LIMIT 5""", [q, q]).fetchall()
        if not matches:
            db.execute("INSERT INTO wanted(topic) VALUES(%s) ON CONFLICT DO NOTHING", [q])
            return {"topic": None, "facts": [], "queued": True}
        tid, name, _ = matches[0]
        rows = db.execute("""WITH pick AS (
              SELECT f.id, f.fact, f.score FROM facts f
              WHERE f.topic_id=%s AND f.pulled_at IS NULL AND f.min_age<=%s AND NOT (%s AND f.caution)
                AND NOT EXISTS (SELECT 1 FROM seen s WHERE s.reader_id=%s AND s.fact_id=f.id)
              ORDER BY f.score DESC, f.id LIMIT %s),
            mark AS (INSERT INTO seen SELECT %s, id FROM pick ON CONFLICT DO NOTHING RETURNING fact_id)
            SELECT p.id, p.fact FROM pick p JOIN mark m ON m.fact_id=p.id ORDER BY p.score DESC, p.id""",
            [tid, age, strict, reader, max(1, min(limit, 10)), reader]).fetchall()
    return {"topic": name, "facts": [{"id": i, "fact": f} for i, f in rows],
            "other_matches": [m[1] for m in matches[1:]]}

@app.get("/facts/{fact_id}/audit")
def audit(fact_id: int):
    with pool.connection() as db:
        row = db.execute("SELECT audit, pulled_at, pull_reason FROM facts WHERE id=%s", [fact_id]).fetchone()
    if not row:
        raise HTTPException(404)
    return {"audit": row[0], "pulled_at": row[1], "pull_reason": row[2]}

@app.post("/facts/{fact_id}/pull")
def pull(fact_id: int, reason: str, x_admin_token: str = Header("")):
    if not os.getenv("ADMIN_TOKEN") or x_admin_token != os.environ["ADMIN_TOKEN"]:
        raise HTTPException(401)
    with pool.connection() as db:
        n = db.execute("UPDATE facts SET pulled_at=now(), pull_reason=%s WHERE id=%s", [reason, fact_id]).rowcount
    if not n:
        raise HTTPException(404)
    return {"pulled": fact_id}

@app.post("/generate")
def generate(topic: str, x_admin_token: str = Header("")):
    if not os.getenv("ADMIN_TOKEN") or x_admin_token != os.environ["ADMIN_TOKEN"]:
        raise HTTPException(401)
    import json, tempfile
    from pipeline import run
    from catalogue import load
    rows, cost = run(topic[:80])
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    with pool.connection() as db:
        load(db, f.name)
    return {"cost_usd": cost, "candidates": rows}
