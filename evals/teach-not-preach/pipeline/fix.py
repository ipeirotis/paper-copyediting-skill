"""Post-processing: turn council findings into minimal exact-substring edits on the rewrite.
Usage: python fix.py <paper> <label> <original.tex> <rewrite.tex> <out.tex> [fixer=gpt]
Reads $TNP_WORK/out/council/<paper>_<label>/*.json
"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from llm import WORK, call, parse_json, spent

SYSTEM = "You are a meticulous scientific copy editor. You restore fidelity to the original paper with the smallest possible edits, keeping the rewrite's structure and teaching style."
PROMPT = """A paper was rewritten for readability (REWRITE). Three reviewers compared it with the published ORIGINAL and listed fidelity problems (ISSUES). Some issues are valid, some are nitpicks, duplicates or wrong.

For each VALID issue, produce a minimal edit to REWRITE that restores fidelity: put hedges back at the authors' strength, remove claims or explanations the original does not make, restore dropped content, fix broken LaTeX. Keep the rewrite's structure and voice; do not revert whole paragraphs to the original unless needed. Do not fix errors that also exist in the ORIGINAL. Skip invalid issues.

Each edit's "old" must be an exact, unique substring of REWRITE (copy it character for character, including LaTeX and line breaks), long enough to be unique but under 400 characters.

Return only JSON:
{{"edits": [{{"old": "...", "new": "...", "why": "short"}}], "skipped": [{{"issue": "short", "why": "short"}}]}}

===== ISSUES =====
{issues}

===== ORIGINAL =====
{orig}

===== REWRITE =====
{rew}
"""


def main():
    paper, label, orig_p, rew_p, out_p = sys.argv[1:6]
    fixer = sys.argv[6] if len(sys.argv) > 6 else "gpt"
    cdir = (WORK / f"out/council/{paper}_{label}")
    issues = []
    for f in sorted(cdir.glob("*.json")):
        for i in json.loads(f.read_text()).get("rigor_issues", []):
            issues.append({"reviewer": f.stem, **{k: i.get(k) for k in ("severity", "rewrite_quote", "original_quote", "problem", "suggested_fix")}})
    orig, rew = pathlib.Path(orig_p).read_text(), pathlib.Path(rew_p).read_text()
    txt = call(fixer, SYSTEM, PROMPT.format(issues=json.dumps(issues, indent=1), orig=orig, rew=rew),
               tag=f"fix:{paper}:{label}", max_tokens=32000)
    j = parse_json(txt)
    applied, failed = 0, []
    for e in j.get("edits", []):
        n = rew.count(e["old"])
        if n == 1:
            rew = rew.replace(e["old"], e["new"]); applied += 1
        else:
            failed.append({**e, "matches": n})
    pathlib.Path(out_p).write_text(rew)
    log = {"issues": len(issues), "edits": len(j.get("edits", [])), "applied": applied, "failed": failed, "skipped": j.get("skipped", []), "all_edits": j.get("edits", [])}
    (WORK / f"out/fix_{paper}_{label}.json").write_text(json.dumps(log, indent=1))
    print(paper, label, f"issues={len(issues)} edits={log['edits']} applied={applied} failed={len(failed)} skipped={len(log['skipped'])}", f"spent ~${spent():.2f}")


if __name__ == "__main__":
    main()
