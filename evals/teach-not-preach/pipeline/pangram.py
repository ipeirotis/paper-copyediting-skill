"""Score plain-text files with Pangram. Key read from PANGRAM_API_KEY env var only.
Usage: PANGRAM_API_KEY=... python pangram.py file1.txt file2.txt ...
"""
import json, os, sys, time, pathlib, requests
WORK = pathlib.Path(os.environ.get("TNP_WORK", "work")).resolve()
BASE = "https://text.external-api.pangram.com"
H = {"x-api-key": os.environ["PANGRAM_API_KEY"], "Content-Type": "application/json"}
OUT = (WORK / "out/pangram"); OUT.mkdir(parents=True, exist_ok=True)
failed = []
for f in sys.argv[1:]:
    name = pathlib.Path(f).stem
    if (OUT / f"{name}.json").exists():
        r = json.loads((OUT / f"{name}.json").read_text())
    else:
        tid = requests.post(f"{BASE}/task", headers=H, json={"text": pathlib.Path(f).read_text(), "model": "pangram-4"}, timeout=60)
        tid.raise_for_status(); tid = tid.json()["task_id"]
        for _ in range(120):
            r = requests.get(f"{BASE}/task/{tid}", headers=H, timeout=60).json()
            if r.get("stage") in ("STAGE_SUCCESS", "STAGE_FAILED"):
                break
            time.sleep(3)
        if r.get("stage") != "STAGE_SUCCESS":
            # Cache only finished scores, so a failed or unfinished task is retried next run.
            print(name, "not scored:", r.get("stage", "no stage"), "(task", tid + ")")
            failed.append(name); continue
        (OUT / f"{name}.json").write_text(json.dumps(r, indent=1))
    print(name, r.get("prediction_short"), "AI=%.2f assisted=%.2f human=%.2f" % (r.get("fraction_ai", -1), r.get("fraction_ai_assisted", -1), r.get("fraction_human", -1)), "segs AI/assist/human:", r.get("num_ai_segments"), r.get("num_ai_assisted_segments"), r.get("num_human_segments"))
if failed:
    sys.exit(f"pangram: {len(failed)} file(s) not scored: {', '.join(failed)}")
