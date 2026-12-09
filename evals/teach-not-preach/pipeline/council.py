"""LLM council: each model audits rigor and rates readability of original vs rewrite.
Usage: python council.py <paper_id> <original.tex> <rewrite.tex> [label]
"""
import json, os, sys, pathlib, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from llm import WORK, call, parse_json, spent

SYSTEM = "You are a meticulous senior reviewer for a top-tier venue in the paper's field. You check scientific rigor line by line and you judge writing quality as an expert reader would."

PROMPT = """Below are two versions of the same research paper, in LaTeX. ORIGINAL is the published paper. REWRITE was produced by an editor who was asked to rewrite the paper for teaching and readability ("motivate, define, explain, connect to the next part") while keeping all research content.

Do two things.

PART 1, RIGOR AUDIT. Compare REWRITE against ORIGINAL and list every place where REWRITE is less rigorous or less faithful than ORIGINAL. Include: claims dropped or added; numbers, equations, algorithm steps or experimental details changed or lost; hedges or caveats removed (a conjecture stated as fact, "may" turned into "does"); claims overstated or understated; citations dropped, misattributed or attached to the wrong claim; new assertions the original does not support; definitions that became vague or wrong. Do not list pure style changes. Separately, list errors that already exist in ORIGINAL (these are out of scope for the rewrite but useful to know).

PART 2, READABILITY. Score each version from 1 to 10 on: clarity, structure_and_flow, teaching (does it motivate, define, explain and connect), concision, rigor_as_read (how precise and trustworthy it reads). Then say which version a typical graduate student in the field would rather read, and why, in two or three sentences.

Return only JSON with this schema:
{{
 "rigor_issues": [{{"severity": "critical|major|minor", "category": "...", "rewrite_quote": "short exact quote from REWRITE", "original_quote": "short exact quote from ORIGINAL or empty", "problem": "...", "suggested_fix": "concrete replacement text or action"}}],
 "original_errors": [{{"quote": "...", "problem": "..."}}],
 "scores": {{"original": {{"clarity": 0, "structure_and_flow": 0, "teaching": 0, "concision": 0, "rigor_as_read": 0}}, "rewrite": {{"clarity": 0, "structure_and_flow": 0, "teaching": 0, "concision": 0, "rigor_as_read": 0}}}},
 "preferred": "original|rewrite",
 "preference_reason": "..."
}}

===== ORIGINAL =====
{orig}

===== REWRITE =====
{rew}
"""


def main():
    pid, orig_p, rew_p = sys.argv[1:4]
    label = sys.argv[4] if len(sys.argv) > 4 else "rewrite"
    orig, rew = pathlib.Path(orig_p).read_text(), pathlib.Path(rew_p).read_text()
    out = (WORK / f"out/council/{pid}_{label}")
    out.mkdir(parents=True, exist_ok=True)
    prompt = PROMPT.format(orig=orig, rew=rew)

    def run(which):
        if (out / f"{which}.json").exists():
            return which, json.loads((out / f"{which}.json").read_text())
        txt = call(which, SYSTEM, prompt, tag=f"council:{pid}:{label}", max_tokens=32000)
        (out / f"{which}.raw.txt").write_text(txt)
        try:
            j = parse_json(txt)
        except Exception as e:
            # Leave no cached .json, so a rerun asks again; the raw reply stays for inspection.
            raise RuntimeError(f"{which}: audit reply is not valid JSON ({e}); see {out / (which + '.raw.txt')}") from e
        if not isinstance(j.get("rigor_issues"), list):
            raise RuntimeError(f"{which}: audit reply has no rigor_issues list; see {out / (which + '.raw.txt')}")
        (out / f"{which}.json").write_text(json.dumps(j, indent=1))
        return which, j

    with cf.ThreadPoolExecutor(3) as ex:
        for which, j in ex.map(run, os.environ.get("COUNCIL_MODELS", "gpt,gemini,claude").split(",")):
            n = len(j.get("rigor_issues", []))
            sev = {}
            for i in j.get("rigor_issues", []):
                sev[i.get("severity")] = sev.get(i.get("severity"), 0) + 1
            print(which, "issues:", n, sev, "preferred:", j.get("preferred"))
    print(f"spent so far ~${spent():.2f}")


if __name__ == "__main__":
    main()
