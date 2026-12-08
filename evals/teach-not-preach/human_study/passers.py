"""Read qualification responses from the private HF dataset and write passers.txt.
Usage: python passers.py <DATA_REPO>"""
import sys, json, glob
from huggingface_hub import snapshot_download
d = snapshot_download(sys.argv[1], repo_type="dataset")
seen = {}
for f in glob.glob(f"{d}/responses/qual_*.jsonl"):
    for l in open(f):
        r = json.loads(l); seen.setdefault(r["pid"], r)   # first attempt counts
ok = [p for p, r in seen.items() if r["passed"]]
open("passers.txt", "w").write("\n".join(ok))
print(len(seen), "took the test,", len(ok), "passed")
