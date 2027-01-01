"""Add Wikipedia redirect names as aliases, so synonyms find the topic."""
import os, httpx, psycopg
from catalogue import norm

UA = {"User-Agent": "adiiva-facts/0.1 (https://github.com/iamarif-17)"}

with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
    for tid, name in db.execute("SELECT id, name FROM topics").fetchall():
        r = httpx.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=30, params={
            "action": "query", "prop": "redirects", "titles": name, "rdlimit": "max",
            "rdnamespace": 0, "format": "json", "formatversion": 2})
        r.raise_for_status()
        names = [x["title"] for x in r.json()["query"]["pages"][0].get("redirects", [])]
        for n in names:
            db.execute("INSERT INTO aliases VALUES(%s,%s) ON CONFLICT DO NOTHING", [norm(n), tid])
        print(name, len(names))
