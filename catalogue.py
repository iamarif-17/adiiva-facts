"""Catalogue schema and loader. Usage: python catalogue.py octopus.jsonl godzilla.jsonl"""
import json, os, sys
import psycopg

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE TABLE IF NOT EXISTS topics(id serial PRIMARY KEY, name text UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS aliases(alias text, topic_id int REFERENCES topics, PRIMARY KEY(alias, topic_id));
CREATE INDEX IF NOT EXISTS aliases_trgm ON aliases USING gin(alias gin_trgm_ops);
CREATE TABLE IF NOT EXISTS facts(id serial PRIMARY KEY, topic_id int REFERENCES topics, fact text NOT NULL,
  score int, min_age int DEFAULT 6, caution boolean DEFAULT false, audit jsonb NOT NULL,
  pulled_at timestamptz, pull_reason text);
CREATE INDEX IF NOT EXISTS facts_topic ON facts(topic_id, score DESC) WHERE pulled_at IS NULL;
CREATE TABLE IF NOT EXISTS seen(reader_id text, fact_id int REFERENCES facts, PRIMARY KEY(reader_id, fact_id));
CREATE TABLE IF NOT EXISTS wanted(topic text PRIMARY KEY, asked_at timestamptz DEFAULT now());
"""

def norm(s):
    s = " ".join(s.lower().split())
    return s[:-1] if len(s) > 3 and s.endswith("s") and not s.endswith("ss") else s

def load(db, path):
    added = dup = 0
    for line in open(path):
        r = json.loads(line)
        if not r["kept"]:
            continue
        name = r["resolved"]
        tid = db.execute("INSERT INTO topics(name) VALUES(%s) ON CONFLICT(name) DO UPDATE SET name=EXCLUDED.name RETURNING id", [name]).fetchone()[0]
        for a in {norm(r["topic"]), norm(name), norm(name.split(" (")[0])}:
            db.execute("INSERT INTO aliases VALUES(%s,%s) ON CONFLICT DO NOTHING", [a, tid])
        # word-level repeat check; pulled facts count too, so they cannot come back
        if db.execute("SELECT 1 FROM facts WHERE topic_id=%s AND similarity(fact,%s)>0.6", [tid, r["fact"]]).fetchone():
            dup += 1
            continue
        db.execute("INSERT INTO facts(topic_id,fact,score,min_age,caution,audit) VALUES(%s,%s,%s,%s,%s,%s)", [tid, r["fact"], r["score"], r.get("min_age", 9), r.get("caution", True), line])
        added += 1
    print(path, "added", added, "duplicates", dup)

if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.execute(SCHEMA)
        for path in sys.argv[1:]:
            load(db, path)
