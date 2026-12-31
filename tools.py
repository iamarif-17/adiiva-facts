"""python tools.py samples | evaluate | benchmark | loadtest URL | pull TOPIC REASON"""
import asyncio, json, os, sys, time

TOPICS = ["octopus", "volcano", "the moon", "Mercury", "godzilla", "Sachin Tendulkar", "Hampi", "cow", "tardigrade", "Ganesha"]
EVAL_MODEL = os.getenv("EVAL_MODEL", "gemini-3.8-flash")

def rows_of(path):
    return [json.loads(x) for x in open(path)]

def samples():
    cost = kept = 0
    with open("samples.jsonl", "w") as out:
        import pipeline as p
        for t in TOPICS:
            try:
                rows, c = p.run(t)
            except Exception as e:
                print(t, "FAILED", type(e).__name__, file=sys.stderr)
                continue
            out.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            n = sum(r["kept"] for r in rows)
            cost, kept = cost + c, kept + n
            print(f"{t}: kept {n} of {len(rows)}, ${c:.5f}")
    print(f"TOTAL kept={kept} cost=${cost:.4f} per_1000=${cost / max(kept, 1) * 1000:.3f}")

def reference(p, title_source, facts):
    """Stronger model judges facts against the full source. Not ground truth."""
    prompt = p.JUDGE.format(items=json.dumps([{"id": i, "fact": f} for i, f in enumerate(facts)]))
    prompt += "\nThe evidence for every item is this source:\n" + title_source
    res = {x.get("id"): x for x in p.ask(EVAL_MODEL, prompt, []).get("results", [])}
    return [res.get(i, {}).get("fail") for i in range(len(facts))]

def evaluate():
    import pipeline as p
    p.PRICES[EVAL_MODEL] = os.getenv("EVAL_PRICE", "1.50,7.50")
    rows = rows_of("samples.jsonl")
    tp = fp = missed = bad = caught = 0
    for topic in dict.fromkeys(r["topic"] for r in rows):
        group = [r for r in rows if r["topic"] == topic and r["reason"] != "passed, but outside top 10"]
        source = p.wiki_source(topic)[1]
        verdicts = reference(p, source, [r["fact"] for r in group])
        for r, fail in zip(group, verdicts):
            if fail is None:
                continue
            if r["kept"]:
                if {"true", "safe"} & set(fail): fp += 1; print("BAD KEPT:", r["fact"], fail)
                else: tp += 1
            elif not fail:
                missed += 1
        kept = [r for r in group if r["kept"]]
        if not kept:
            continue
        ask = 'Change one detail in each sentence so it becomes false. Return JSON {"facts":[...]} in the same order.\n'
        wrong = p.ask(EVAL_MODEL, ask + json.dumps([r["fact"] for r in kept]), [])["facts"]
        items = [{"id": i, "fact": f, "evidence": r["evidence"]} for i, (f, r) in enumerate(zip(wrong, kept))]
        res = p.ask(p.JUDGE_MODEL, p.JUDGE.format(items=json.dumps(items)), [])["results"]
        bad += len(res); caught += sum("true" in x.get("fail", []) for x in res)
    print(f"precision (true and safe) {tp}/{tp + fp}")
    good = tp + missed
    print(f"recall among generated candidates: {tp}/{good}")
    print(f"planted false facts caught {caught}/{bad}")

def benchmark():
    """Each model generates; one fixed judge scores all of them. Edit MODELS in .env."""
    import pipeline as p
    models = os.getenv("MODELS", "gemini-3.5-flash-lite:0.30:2.50 gemini-3.6-flash:1.50:7.50").split()
    p.JUDGE_MODEL = EVAL_MODEL
    p.PRICES[EVAL_MODEL] = os.getenv("EVAL_PRICE", "1.50,7.50")
    original = p.ask
    for spec in models:
        name, pin, pout = spec.split(":")
        p.GEN_MODEL, p.PRICES[name] = name, p.PRICES.get(name, f"{pin},{pout}")
        fails, n, kept, cost, secs = {k: 0 for k in p.CHECKS}, 0, 0, 0.0, []
        def timed(model, prompt, usage):
            start = time.perf_counter()
            out = original(model, prompt, usage)
            if model == name and prompt.startswith("Write"):
                secs.append(time.perf_counter() - start)
                timed.cost += usage[-1]
            return out
        timed.cost = 0.0
        p.ask = timed
        for t in TOPICS[:5]:
            try:
                rows, _ = p.run(t)
            except Exception as e:
                print(name, t, "FAILED", type(e).__name__)
                continue
            for r in rows:
                if r["checks"]:
                    n += 1; kept += r["kept"]
                    for k in p.CHECKS: fails[k] += not r["checks"][k]
        print(f"{name}: judged={n} kept={kept} fails={fails} gen_cost=${timed.cost:.4f} avg_gen_s={sum(secs) / max(len(secs), 1):.1f}")

async def load(url, total=500, parallel=20):
    import httpx
    times, errors, gate = [], 0, asyncio.Semaphore(parallel)
    async with httpx.AsyncClient(timeout=30) as c:
        async def one(i):
            nonlocal errors
            async with gate:
                try:
                    r = await c.get(f"{url}/facts", params={"topic": "octopus", "reader": f"load{time.time_ns()}-{i}"})
                    r.raise_for_status()
                    times.append(float(r.headers["server-timing"].split("dur=")[1]))
                except Exception:
                    errors += 1
        start = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(total)))
        took = time.perf_counter() - start
    times.sort()
    q = lambda f: times[min(int(len(times) * f), len(times) - 1)] if times else None
    print(f"requests={total} parallel={parallel} errors={errors} rps={total / took:.0f} server_p50={q(.5)}ms p99={q(.99)}ms")

def pull(topic, reason):
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        n = db.execute("UPDATE facts SET pulled_at=now(), pull_reason=%s WHERE pulled_at IS NULL AND topic_id IN (SELECT id FROM topics WHERE name=%s)", [reason, topic]).rowcount
    print("pulled", n)

if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "loadtest": asyncio.run(load(args[0].rstrip("/")))
    else: {"samples": samples, "evaluate": evaluate, "benchmark": benchmark, "pull": pull}[cmd](*args)
