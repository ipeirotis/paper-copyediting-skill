"""Offline checks that the released teach-not-preach data carries no paper text and no
Prolific IDs. Run from the repo root: python3 -m unittest evals/teach-not-preach/test_release.py"""
import json, pathlib, re, unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = ROOT / "evals" / "teach-not-preach"
RES = ROOT / "evals" / "results" / "teach-not-preach"
PERMISSIVE = ("creativecommons.org/licenses/by/", "creativecommons.org/licenses/by-sa/", "creativecommons.org/publicdomain/")
TEXT_KEYS = {"text", "windows", "rewrite_quote", "original_quote", "suggested_fix", "all_edits", "quote"}


def records(path):
    raw = path.read_text()
    if path.suffix == ".jsonl":
        return [json.loads(x) for x in raw.splitlines() if x.strip()]
    return [json.loads(raw)]


def strings(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)
    elif isinstance(o, str):
        yield o


def keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from keys(v)


class ReleaseTest(unittest.TestCase):
    def test_no_text_fields(self):
        for f in RES.rglob("*.json*"):
            for r in records(f):
                bad = TEXT_KEYS & set(keys(r))
                self.assertFalse(bad, f"{f.relative_to(ROOT)} has text fields {bad}")
                # A passage or a paper is far longer than any comment, reason, or audit note.
                longest = max(map(len, strings(r)), default=0)
                self.assertLess(longest, 1500, f"{f.relative_to(ROOT)} has a {longest}-character string")

    def test_no_prolific_ids(self):
        # Prolific participant, study, and session IDs are 24 hex characters.
        for f in RES.rglob("*"):
            if f.is_file():
                hit = re.search(r"\b[0-9a-f]{24}\b", f.read_text())
                self.assertIsNone(hit, f"{f.relative_to(ROOT)} contains an ID-like token {hit and hit.group(0)}")

    def test_participant_codes(self):
        for r in records(RES / "human" / "judgments.jsonl") + records(RES / "human" / "qualification.jsonl"):
            self.assertRegex(r["participant"], r"^P\d{2}$")

    def test_no_paper_sources_for_restricted_licenses(self):
        papers = json.loads((HERE / "papers.json").read_text())["papers"]
        if all(any(s in p["license"] for s in PERMISSIVE) for p in papers):
            return
        local = HERE / "work"  # fetch_originals.py output, ignored by git
        files = [f for f in list(HERE.rglob("*")) + list(RES.rglob("*")) if local not in f.parents]
        shipped = [f for f in files if f.suffix in (".tex", ".pdf", ".bbl") or (f.suffix == ".txt" and f.name != "requirements.txt")]
        self.assertEqual(shipped, [], "paper or rewrite files found, but some papers are not under a permissive license")


if __name__ == "__main__":
    unittest.main()
