"""Blind pairwise readability judging. Each judge sees two unlabeled versions in both orders.
Usage: python judge.py
"""
import json, os, sys, pathlib, itertools, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from llm import WORK, call, parse_json, spent

P = (WORK / "plain")
OUT = (WORK / "out/judge"); OUT.mkdir(parents=True, exist_ok=True)
SYSTEM = "You are an experienced researcher and teacher in the paper's field, asked to compare two write-ups of the same research."
PROMPT = """Here are two versions of the same research paper, Version A and Version B. They report the same work. Read both and judge them as a reader who wants to understand and learn from the paper (for example, a graduate student new to the topic).

Answer with JSON only:
{{"easier_to_read": "A|B", "better_for_learning": "A|B", "more_precise_and_trustworthy": "A|B", "would_rather_read": "A|B", "strength_of_preference": 1-5, "reason": "two or three sentences"}}

===== VERSION A =====
{a}

===== VERSION B =====
{b}
"""
PAPERS = os.environ.get("PAPERS", "bn,mc").split(",")
VARIANTS = os.environ.get("VARIANTS", "rewrite,post").split(",")
JUDGES = ["gpt", "gemini", "claude"]


def job(paper, variant, judge, order):
    f = OUT / f"{paper}_{variant}_{judge}_{order}.json"
    if f.exists():
        return json.loads(f.read_text())
    orig = (P / f"{paper}_original.txt").read_text()
    new = (P / f"{paper}_{variant}.txt").read_text()
    a, b = (orig, new) if order == "OA" else (new, orig)
    txt = call(judge, SYSTEM, PROMPT.format(a=a, b=b), tag=f"judge:{paper}:{variant}", max_tokens=8000)
    j = parse_json(txt)
    # map A/B back to original/new
    m = {"A": "original", "B": variant} if order == "OA" else {"A": variant, "B": "original"}
    for k in ["easier_to_read", "better_for_learning", "more_precise_and_trustworthy", "would_rather_read"]:
        j[k + "_mapped"] = m.get(str(j.get(k)).strip(), "?")
        if j[k + "_mapped"] == "?":
            # Never cache a verdict that is not A or B; a rerun asks again.
            raise RuntimeError(f"{judge} {paper} {order}: '{k}' is {j.get(k)!r}, not A or B")
    j.update(paper=paper, variant=variant, judge=judge, order=order)
    f.write_text(json.dumps(j, indent=1))
    return j


if __name__ == "__main__":
  jobs = list(itertools.product(PAPERS, VARIANTS, JUDGES, ["OA", "OB"]))
  with cf.ThreadPoolExecutor(6) as ex:
      res = list(ex.map(lambda x: job(*x), jobs))
  for r in res:
      print(r["paper"], r["variant"], r["judge"], r["order"], "| easier:", r["easier_to_read_mapped"], "learn:", r["better_for_learning_mapped"],
            "precise:", r["more_precise_and_trustworthy_mapped"], "rather:", r["would_rather_read_mapped"], "str:", r.get("strength_of_preference"))
  print(f"spent so far ~${spent():.2f}")
