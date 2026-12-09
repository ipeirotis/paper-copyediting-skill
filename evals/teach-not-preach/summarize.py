"""Print the headline numbers from the saved teach-not-preach results. Offline, no model calls.
Usage (from this folder): python3 summarize.py [--min-read SECONDS]
"""
import argparse, collections, json, math, pathlib

R = pathlib.Path(__file__).resolve().parent.parent / "results" / "teach-not-preach"
Q = ("easier", "learn", "precise", "rather")


def jl(name):
    return [json.loads(line) for line in (R / name).read_text().splitlines() if line.strip()]


def sign_test(wins, losses):
    """Two-sided exact sign test, ties dropped."""
    n, k = wins + losses, min(wins, losses)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-read", type=float, default=0, help="drop pair judgments read for fewer seconds")
    a = ap.parse_args()

    print("Model judges (full paper, original vs fixed rewrite, both orders)")
    mj = jl("model_judges.jsonl")
    for k in ("easier_to_read", "better_for_learning", "more_precise_and_trustworthy", "would_rather_read"):
        c = collections.Counter("rewrite" if r[k + "_mapped"] != "original" else "original" for r in mj)
        print(f"  {k:30s} rewrite {c['rewrite']:3d}  original {c['original']:3d}")

    print("\nCouncil rigor issues in the first rewrite, before any fix")
    ca = [r for r in jl("council_audits.jsonl") if r["audited_version"] == "rewrite"]
    sev = collections.Counter(i["severity"] for r in ca for i in r["rigor_issues"])
    print(f"  {dict(sev)} over {len({r['paper'] for r in ca})} papers and {len({r['auditor'] for r in ca})} auditors")

    print("\nPangram fraction AI (mean over scored papers)")
    pg = [r for r in jl("pangram.jsonl") if r["scored"]]
    for v in ("original", "rewrite", "rewrite_fixed"):
        xs = [r["fraction_ai"] for r in pg if r["version"] == v]
        print(f"  {v:14s} {sum(xs) / len(xs):.2f}  (n={len(xs)})")

    print("\nHuman judges on Prolific (passage pairs; positive = toward the rewrite)")
    hj = [s for s in jl("human/judgments.jsonl") if s["prolific_status"] == "approved"]
    rows = [(s["participant"], s["paper"], p) for s in hj for p in s["pairs"] if p["sec_read"] >= a.min_read]
    print(f"  {len(hj)} approved submissions, {len({r[0] for r in rows})} distinct judges, {len(rows)} pair judgments")
    for paper in sorted({r[1] for r in rows}) + ["all"]:
        sub = [p for _, pp, p in rows if paper in ("all", pp)]
        line = "  ".join(
            f"{q} {sum(p[q + '_toward_revised'] > 0 for p in sub)}-{sum(p[q + '_toward_revised'] < 0 for p in sub)}" for q in Q)
        print(f"  {paper:6s} n={len(sub):2d}  {line}")
    per_judge = collections.defaultdict(list)
    for pid, _, p in rows:
        per_judge[pid].append(p["easier_toward_revised"])
    w = sum(sum(v) > 0 for v in per_judge.values())
    l = sum(sum(v) < 0 for v in per_judge.values())
    print(f"  judges whose summed 'easier' favors the rewrite: {w}, the original: {l}, even: {len(per_judge) - w - l}"
          f"  (sign test p={sign_test(w, l):.4f})")


if __name__ == "__main__":
    main()
