"""Pick 2 aligned passage pairs per paper (original vs post-processed Carbon) for human judging,
plus 2 multiple-choice comprehension questions per pair.
Usage: python select_passages.py [papers...]  -> out/passages/<paper>.json
"""
import sys, json, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from llm import WORK, call, parse_json, spent

P = (WORK / "plain")
OUT = (WORK / "out/passages"); OUT.mkdir(parents=True, exist_ok=True)
PAPERS = sys.argv[1:] or "bn mc eqopp tradeoffs influence ig gcn dpsgd snorkel wsw".split()

SYSTEM = "You prepare materials for a human reading study on research papers. You answer in JSON only."
PROMPT = """Below are two versions of the same research paper: ORIGINAL and REVISED (a rewrite meant to teach better).

Pick 2 passage pairs for a blind reading study. Each pair is one contiguous passage from ORIGINAL and the contiguous passage from REVISED that covers the same content.
Requirements:
- Each passage is 250-500 words, self-contained enough to read without the rest of the paper, and mostly prose (few or no displayed equations or tables).
- The two passages in a pair cover the same ideas, so a reader of either one can answer the same questions.
- Pair 1 from the abstract and introduction; pair 2 from the method or analysis part of the paper (not related work, not experiments tables).
- Identify each passage by its first 12 words and last 12 words, copied EXACTLY (character for character) from the text.

For each pair, also write 2 multiple-choice comprehension questions (4 options, one correct) that:
- can be answered from either passage alone, and are answered the same way by both;
- test understanding of an idea in the passage, not recall of a number or a name;
- are hard to answer from general ML knowledge without reading the passage.

Return JSON:
{{"pairs": [{{"topic": "...", "orig_start": "...", "orig_end": "...", "rev_start": "...", "rev_end": "...",
  "questions": [{{"q": "...", "options": ["...","...","...","..."], "answer": 0}}, ...]}}, ...]}}

===== ORIGINAL =====
{o}

===== REVISED =====
{r}
"""


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def extract(text, start, end):
    t = norm(text)
    s = t.find(norm(start))
    if s < 0:
        return None
    e = t.find(norm(end), s)
    if e < 0:
        return None
    return t[s:e + len(norm(end))]


def main():
    for p in PAPERS:
        f = OUT / f"{p}.json"
        if f.exists():
            print(p, "cached"); continue
        o = (P / f"{p}_original.txt").read_text()
        r = (P / f"{p}_carbon_post2.txt").read_text()
        txt = call("gemini", SYSTEM, PROMPT.format(o=o, r=r), tag=f"passages:{p}", max_tokens=12000)
        j = parse_json(txt)
        if isinstance(j, list): j = {"pairs": j}
        if "pairs" not in j: print(p, "bad", str(j)[:300]); continue
        for pr in j["pairs"]:
            pr["orig"] = extract(o, pr["orig_start"], pr["orig_end"])
            pr["rev"] = extract(r, pr["rev_start"], pr["rev_end"])
            pr["orig_words"] = len(pr["orig"].split()) if pr["orig"] else 0
            pr["rev_words"] = len(pr["rev"].split()) if pr["rev"] else 0
        missing = [i for i, x in enumerate(j["pairs"]) if not (x["orig"] and x["rev"])]
        if missing:
            # Anchors not found verbatim: do not cache, so a rerun asks again.
            print(p, "passage anchors not found for pair(s)", missing, "; not saved"); continue
        f.write_text(json.dumps(j, indent=1, ensure_ascii=False))
        print(p, [(x["orig_words"], x["rev_words"]) for x in j["pairs"]], f"~${spent():.2f}")


if __name__ == "__main__":
    main()
