"""Rewrite a flattened LaTeX paper with the teach-not-preach prompt (Panos Ipeirotis).
Usage: python rewrite.py <model: carbon|neon|...> <in.tex> <out.tex>
"""
import sys, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from llm import call, spent

SYSTEM = "You are an expert academic editor and teacher. You rewrite research papers in LaTeX and return compile-ready LaTeX."

# The prompt as Panos Ipeirotis wrote it (email "Teach not Preach prompt", 2026-11-30), verbatim except the last sentence,
# which asked for clarifying questions; those are answered below with fixed defaults.
TNP = """The main objective of a research paper is to teach. I find that the current version of the paper does not really teach. Tries too hard to be a research paper, and is unreadable at times. The paper should proceed like a well-planned lecture. Motivate, define, explain, connect to the next part. Rinse and repeat. I want to try to experiment and create a new version of the paper (with a new file name) that follows the standard template but which is rewritten from scratch with teaching, readability, and reader delight in mind. The research content is there in the current paper but it needs to be presented in a much more reader-friendly manner."""

DEFAULTS = """Answers to the clarifying questions you would ask:
- Audience: a graduate student in the paper's field.
- Keep every result, number, equation, algorithm, theorem, experimental detail and citation. Keep all figures, tables, algorithm environments, captions, appendices, \\label and \\cite keys exactly as they are.
- Keep every hedge and caveat at the strength the authors used ("may", "we conjecture", "in our experiments"). Add no claim, explanation, example or generalization that the paper does not make. Better structure and clearer wording are the goal, not new content.
- Keep the length roughly the same as the original.
- Keep the same document class, preamble, macros, title, authors and bibliography commands, so the file compiles with the original support files."""

FORMAT = """Return the complete rewritten LaTeX document, from \\documentclass to \\end{document}, and nothing else: no commentary, no Markdown fences."""


def main():
    which, inp, out = sys.argv[1:4]
    src = pathlib.Path(inp).read_text()
    user = f"{TNP}\n\n{DEFAULTS}\n\n{FORMAT}\n\n===== CURRENT PAPER (LaTeX) =====\n{src}"
    txt = call(which, SYSTEM, user, tag=f"rewrite:{which}:{pathlib.Path(inp).stem}", max_tokens=65000)
    txt = txt.strip()
    if txt.startswith("```"):
        txt = txt.split("\n", 1)[1].rsplit("```", 1)[0]
    s = txt.find("\\documentclass")
    if s > 0:
        txt = txt[s:]
    if "\\end{document}" not in txt:
        # Keep the partial output for inspection, but never at the path the pipeline reuses.
        pathlib.Path(out + ".truncated").write_text(txt)
        sys.exit(f"{which} {inp}: rewrite has no \\end{{document}} (truncated); saved to {out}.truncated")
    pathlib.Path(out).write_text(txt)
    print(which, inp, "->", out, f"{len(txt.split())} words", f"spent ~${spent():.2f}")


if __name__ == "__main__":
    main()
