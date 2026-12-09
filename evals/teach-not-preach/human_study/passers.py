"""Read qualification responses from the private HF dataset and write passers.txt.
Usage: python passers.py <DATA_REPO>"""
import sys, json, glob
from huggingface_hub import snapshot_download
d = snapshot_download(sys.argv[1], repo_type="dataset")
rows = [json.loads(l) for f in glob.glob(f"{d}/responses/qual_*.jsonl") for l in open(f)]
seen = {}
for r in sorted(rows, key=lambda r: r["t"]):
    seen.setdefault(r["pid"], r)   # earliest attempt counts, whatever file it is in
ok = [p for p, r in seen.items() if r["passed"]]
open("passers.txt", "w").write("\n".join(ok))
print(len(seen), "took the test,", len(ok), "passed")
