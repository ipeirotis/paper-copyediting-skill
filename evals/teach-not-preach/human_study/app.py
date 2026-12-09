"""Teach-not-preach human judging, Prolific edition.
Modes: ?mode=qual (qualification test) or ?mode=main (judging), with Prolific's PROLIFIC_PID, STUDY_ID, SESSION_ID.
Responses are appended to data/*.jsonl; fetch them with /api/admin/dump?key=ADMIN_KEY.
Env: ADMIN_KEY, ANSWER_KEYS, QUAL_CODE, MAIN_CODE, PAPERS, PAIRS_PER_JUDGE (default 4)."""
import json, os, random, time, uuid, threading, pathlib
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
PAIRS = json.load(open(ROOT / "pairs.json"))
if os.environ.get("PAPERS"):
    PAIRS = [p for p in PAIRS if p["paper"] in os.environ["PAPERS"].split(",")]
QUAL = json.load(open(ROOT / "qualification.json"))
KEYS = json.loads(os.environ.get("ANSWER_KEYS", "{}"))
K = int(os.environ.get("PAIRS_PER_JUDGE", "4"))
LOCK = threading.Lock()
RUN = uuid.uuid4().hex[:8]
app = FastAPI()
uses = {p["id"]: 0 for p in PAIRS}
assigned = {}


def log(kind, rec):
    rec = {"t": time.time(), **rec}
    with LOCK, open(DATA / f"{kind}_{RUN}.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")


def public_q(q, rng):
    order = list(range(len(q["options"]))); rng.shuffle(order)
    return {"q": q["q"], "options": [q["options"][i] for i in order], "order": order}


@app.get("/api/admin/dump")
def dump(key: str):
    if not os.environ.get("ADMIN_KEY") or key != os.environ["ADMIN_KEY"]:
        return JSONResponse({"error": "forbidden"}, status_code=403)
    out = {}
    for f in DATA.glob("*.jsonl"):
        out[f.name] = [json.loads(l) for l in open(f)]
    return out


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


@app.get("/api/qual")
def qual(pid: str):
    rng = random.Random(pid + "q")
    qs = [public_q(q, rng) | {"item": i} for i, q in enumerate(QUAL["questions"])]
    att = public_q(QUAL["attention"], rng)
    qs.insert(5, att | {"attention": True})
    return {"passage": QUAL["passage"], "questions": qs}


@app.post("/api/qual")
async def qual_submit(req: Request):
    b = await req.json()
    keys = KEYS["qual"]
    answers = b["answers"]  # list of {"index_in_list", "order", "choice"} for the 8 items, plus attention
    correct = sum(1 for a in answers if not a.get("attention") and a["order"][a["choice"]] == keys[a["item"]])
    att_ok = any(a.get("attention") and a["order"][a["choice"]] == KEYS["attention"] for a in answers)
    passed = correct >= 7 and att_ok and b.get("seconds_on_passage", 0) + b.get("seconds_on_questions", 0) >= 150
    log("qual", {**b, "correct": correct, "attention_ok": att_ok, "passed": passed})
    return {"code": os.environ.get("QUAL_CODE", "TESTCODE")}


@app.get("/api/assign")
def assign(pid: str, paper: str = ""):
    with LOCK:
        pool = [p for p in PAIRS if not paper or p["paper"] == paper] if paper else PAIRS
        key = (pid, paper)
        if key in assigned:
            ids = assigned[key]
        else:
            ids, papers = [], set()
            for p in sorted(pool, key=lambda p: (uses[p["id"]], random.random())):
                if p["paper"] not in papers:
                    ids.append(p["id"]); papers.add(p["paper"])
                if len(ids) == K:
                    break
            for p in sorted(pool, key=lambda p: (uses[p["id"]], random.random())):
                if len(ids) >= K: break
                if p["id"] not in ids: ids.append(p["id"])
            for i in ids: uses[i] += 1
            assigned[key] = ids
    rng = random.Random(pid + paper)
    out = []
    for i in ids:
        p = next(x for x in PAIRS if x["id"] == i)
        first = rng.choice(["original", "revised"])
        left = rng.choice(["original", "revised"])
        out.append({"id": i, "first": first, "first_text": p[first], "left": left,
                    "A": p[left], "B": p["revised" if left == "original" else "original"],
                    "questions": [public_q(q, rng) for q in p["questions"]]})
    log("assign", {"pid": pid, "paper": paper, "pairs": ids})
    return {"pairs": out, "attention_after": 1 if len(out) < 3 else 2, "minutes": 6 * len(out)}


@app.post("/api/main")
async def main_submit(req: Request):
    b = await req.json()
    for r in b.get("pairs", []):
        p = next(x for x in PAIRS if x["id"] == r["id"])
        r["comp_correct"] = [int(a["order"][a["choice"]] == k) for a, k in zip(r["comp"], KEYS["pairs"][r["id"]])]
    log("main", b)
    return {"code": os.environ.get("MAIN_CODE", "TESTCODE")}
