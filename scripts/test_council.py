"""Offline tests for scripts/council.py: no network, no provider SDKs, no keys.

Run: python3 -m unittest scripts/test_council.py
"""
import argparse
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import council  # noqa: E402

ORIGINAL = r"""\documentclass{article}
\title{A Paper}
\author{Ada Lovelace\thanks{Analytical Engine Co. \texttt{ada@example.org}} \and Charles Babbage}
\begin{document}
\maketitle
% TODO: cut this paragraph
Original body. Our previous work [3] showed the same effect; 50\% of runs agree.
\section*{Acknowledgments}
We thank the Difference Engine Foundation (grant no. 42).
\bibliography{refs}
\end{document}
"""

REWRITE = ORIGINAL.replace("Original body.", "Clear body.").replace(
    "% TODO: cut this paragraph", "% AUTHOR QUESTION Q1: keep the 50% figure?")


def reply(readability, acc_a, acc_b, gaps=()):
    return json.dumps({"readability": readability, "readability_reason": "r",
                       "acceptance": {"A": acc_a, "B": acc_b},
                       "objections": {"A": ["obj A"], "B": ["obj B"]},
                       "rigor_gaps": list(gaps)})


def fake_judges(behaviour, calls):
    """A caller whose verdict per model is given by behaviour[model](docs) -> JSON text."""
    def caller(model, key, kind, docs, prompt, effort):
        calls.append((model, docs[0][1][:0]))
        return {"text": behaviour[model](dict(docs)), "model_reported": model + "-served", "stop_reason": "end_turn"}
    return caller


def prefers_clear(acc_clear=60, acc_other=50, gap=False):
    def judge(docs):
        clear = "A" if "Clear body." in docs["A"] else "B"
        other = "B" if clear == "A" else "A"
        gaps = [{"item": "dropped scope", "weaker": clear, "quote_" + clear: "absent",
                 "quote_" + other: "on the held-out set"}] if gap else []
        acc = {clear: acc_clear, other: acc_other}
        return reply(clear, acc["A"], acc["B"], gaps)
    return judge


def prefers_other(docs):
    other = "B" if "Clear body." in docs["A"] else "A"
    return reply(other, 55, 55)


def always_a(docs):
    return reply("A", 50, 50)


class TestPrompt(unittest.TestCase):
    def test_prompt_comes_from_reference(self):
        t = council.load_prompt_template()
        self.assertTrue(t.startswith("You are reviewing two versions"))
        self.assertIn('"rigor_gaps"', t)
        filled = council.fill_prompt(t, "VENUE-X", "AUDIENCE-Y")
        self.assertIn("VENUE-X", filled)
        self.assertIn("AUDIENCE-Y", filled)
        self.assertNotIn("<target venue>", filled)
        self.assertNotIn("<audience>", filled)


class TestLatex(unittest.TestCase):
    def test_strip_comments(self):
        src = ("a % c\n% full line\n50\\% kept\n\\begin{verbatim}\n%x\n\\end{verbatim}\n"
               "\\begin{comment}\nsecret\n\\end{comment}\nend")
        out, n = council.strip_comments(src)
        self.assertEqual(out, "a \n50\\% kept\n\\begin{verbatim}\n%x\n\\end{verbatim}\nend")
        self.assertGreater(n, 0)

    def test_commented_out_comment_env_keeps_live_text(self):
        # "% \begin{comment}" disables the environment, so the text is in the compiled paper.
        out, _ = council.strip_comments("% \\begin{comment}\nLIVE TEXT\n% \\end{comment}\nend")
        self.assertEqual(out, "LIVE TEXT\nend")

    def test_anonymize(self):
        src = (ORIGINAL + "\\newcommand{\\email}[1]{#1}\n\\icmlauthor{Ada}{eng}\n"
               "\\begin{ack}Thanks, Bob.\\end{ack}\n")
        out, removed = council.anonymize_tex(src)
        for gone in ("Lovelace", "Babbage", "ada@example.org", "Foundation", "Thanks, Bob", "TODO", "\\icmlauthor"):
            self.assertNotIn(gone, out)
        self.assertIn("\\author{Anonymous}", out)
        self.assertIn("\\newcommand{\\email}[1]{#1}", out)  # a definition, not a use
        self.assertIn("\\bibliography{refs}", out)  # acknowledgments end at the bibliography
        self.assertIn("50\\% of runs", out)
        self.assertEqual(removed["author"], 1)

    def test_flatten_follows_live_inputs_only(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "sec").mkdir()
            (d / "sec" / "intro.tex").write_text("INTRO TEXT\n\\input{sec/fig}\n")
            (d / "sec" / "fig.tex").write_text("NESTED FIG\n")
            (d / "old.tex").write_text("OLD TEXT\n")
            (d / "main.tex").write_text("\\input{sec/intro}\n% \\input{old}\n\\input{missing}\n")
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertIn("INTRO TEXT", flat)
            self.assertIn("NESTED FIG", flat)  # root-relative, as LaTeX resolves it
            self.assertNotIn("OLD TEXT", flat)
            self.assertEqual(len(warnings), 1)

    def test_input_takes_one_group_and_import_two(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "parts").mkdir()
            (d / "intro.tex").write_text("INTRO\n")
            (d / "parts" / "body.tex").write_text("BODY\n")
            (d / "main.tex").write_text(
                "\\input{intro}\n{\\bfseries This result only holds for independent samples.}\n"
                "\\import{parts/}{body}\n")
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertIn("INTRO", flat)
            self.assertIn("{\\bfseries This result only holds for independent samples.}", flat)
            self.assertIn("BODY", flat)
            self.assertEqual(warnings, [])

    def test_percent_inside_verb_is_not_a_comment(self):
        line = ("We encode missing values as \\verb|%|. The bound holds only for independent samples. "
                "% a real comment")
        out, _ = council.strip_comments(line)
        self.assertEqual(out, "We encode missing values as \\verb|%|. The bound holds only for "
                              "independent samples. ")
        out, _ = council.strip_comments("See \\verb|\\begin{comment}| here.\nSTILL LIVE")
        self.assertIn("STILL LIVE", out)  # a \begin inside \verb opens nothing

    def test_literal_markup_is_never_anonymized(self):
        example = ("\\begin{verbatim}\n\\section{Acknowledgments}\n\\author{Ada}\n\\thanks{x}\n"
                   "\\end{verbatim}")
        src = (example + "\n\\begin{theorem}THEOREM TEXT\\end{theorem}\n"
               "\\section*{Acknowledgments}\nThanks, Bob.\n\\end{document}")
        out, removed = council.anonymize_tex(src)
        self.assertIn(example, out)  # the listing is untouched
        self.assertIn("THEOREM TEXT", out)
        self.assertNotIn("Bob", out)  # the real acknowledgment still goes
        self.assertEqual(removed["acknowledgment sections"], 1)
        self.assertNotIn("author", removed)

    def test_ack_helper_definition_is_not_an_ack_section(self):
        src = ("\\newcommand{\\acknowledgments}{\\section*{Acknowledgments}}\n"
               "\\def\\ackhead{\\subsection*{Acknowledgements}}\n\\begin{document}\n"
               "ABSTRACT TEXT\n\\section{Introduction}\nINTRO\n\\acknowledgments Thanks, Bob.\n\\end{document}")
        out, removed = council.anonymize_tex(src)
        self.assertIn("\\newcommand{\\acknowledgments}{\\section*{Acknowledgments}}", out)
        self.assertIn("\\def\\ackhead{\\subsection*{Acknowledgements}}", out)
        self.assertIn("\\begin{document}\nABSTRACT TEXT\n\\section{Introduction}\nINTRO", out)
        self.assertNotIn("Bob", out)  # the real use is still removed
        self.assertEqual(removed["acknowledgment sections"], 1)

    def test_removed_acknowledgments_are_shown_for_review(self):
        log = []
        council.anonymize_tex("\\section*{Acknowledgments}\nThanks, Bob.\n"
                              "\\begin{theorem}T\\end{theorem}\n\\end{document}", log)
        self.assertEqual(len(log), 1)
        line = council.describe_removal(log[0])
        self.assertIn("CHECK", line)  # a theorem inside: flagged, not silently gone
        self.assertNotIn("CHECK", council.describe_removal("\\section*{Acknowledgments} Thanks, Bob."))

    def test_ack_removal_never_crosses_begin_document(self):
        out, _ = council.anonymize_tex("\\section*{Acknowledgments}\n\\begin{document}\nBODY\n\\end{document}")
        self.assertIn("\\begin{document}\nBODY", out)

    def test_ack_removal_stops_at_sibling_heading(self):
        src = ("\\subsection{Acknowledgments}\nThanks, Bob.\n"
               "\\subsection{Proof of the main theorem}\nPROOF TEXT\n"
               "\\paragraph{Acknowledgements} Thanks, Carol.\n\\subsection{More}\nMORE TEXT\n\\end{document}")
        out, removed = council.anonymize_tex(src)
        self.assertNotIn("Bob", out)
        self.assertNotIn("Carol", out)
        self.assertIn("\\subsection{Proof of the main theorem}\nPROOF TEXT", out)
        self.assertIn("\\subsection{More}\nMORE TEXT", out)
        self.assertEqual(removed["acknowledgment sections"], 2)

    def test_imported_file_includes_from_its_import_directory(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "sections" / "figs").mkdir(parents=True)
            (d / "result.tex").write_text("STALE ROOT RESULT\n")
            (d / "sections" / "result.tex").write_text("FRESH SECTION RESULT\n")
            (d / "sections" / "figs" / "plot.tex").write_text("SECTION PLOT\n")
            (d / "sections" / "intro.tex").write_text("\\input{result}\n\\subimport{figs/}{plot}\n")
            (d / "main.tex").write_text("\\import{sections/}{intro.tex}\n\\input{result}\n")
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertEqual(flat.split(), ["FRESH", "SECTION", "RESULT", "SECTION", "PLOT",
                                            "STALE", "ROOT", "RESULT"])  # the root \input stays root-relative
            self.assertEqual(warnings, [])

    def test_unbraced_input_is_expanded(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "results.tex").write_text("RESULTS SECTION\n")
            (d / "method.tex").write_text("METHOD SECTION\n")
            (d / "main.tex").write_text("\\input results\nAFTER\n\\input method.tex\n")
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertEqual(flat.split(), ["RESULTS", "SECTION", "AFTER", "METHOD", "SECTION"])
            self.assertEqual(warnings, [])

    def test_unrecognized_inclusion_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "main.tex").write_text("\\import{parts/}\nTEXT\n")  # \import needs two groups
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertEqual(len(warnings), 1)
            self.assertIn("unrecognized inclusion", warnings[0])
            self.assertIn("\\import{parts/}", warnings[0])

    def test_includeonly_leaves_out_excluded_includes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "current.tex").write_text("CURRENT CHAPTER\n")
            (d / "obsolete.tex").write_text("OBSOLETE CLAIMS\n")
            (d / "macros.tex").write_text("MACROS\n")
            (d / "main.tex").write_text("\\includeonly{current}\n\\input{macros}\n\\begin{document}\n"
                                        "\\include{current}\n\\include{obsolete}\n\\end{document}\n")
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertIn("CURRENT CHAPTER", flat)
            self.assertIn("MACROS", flat)  # \input is not filtered by \includeonly
            self.assertNotIn("OBSOLETE CLAIMS", flat)
            self.assertEqual(warnings, ["excluded by \\includeonly, left out: \\include{obsolete}"])

    def test_verbatim_input_is_not_expanded(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "example.tex").write_text("EXAMPLE CONTENTS\n")
            (d / "main.tex").write_text("\\begin{verbatim}\n\\input{example}\n\\end{verbatim}\n"
                                        "Use \\verb|\\input{example}| to include it.\n\\input{example}\n")
            flat, warnings = council.flatten_tex(d / "main.tex")
            self.assertIn("\\begin{verbatim}\n\\input{example}\n\\end{verbatim}", flat)
            self.assertIn("\\verb|\\input{example}|", flat)
            self.assertEqual(flat.count("EXAMPLE CONTENTS"), 1)  # only the live \input
            self.assertEqual(warnings, [])

    def test_flags(self):
        labels = {h[0] for h in council.flag_lines(
            "Our previous work [3] showed it.\nSee https://github.com/someone/repo.\nmail me@x.org")}
        self.assertEqual(labels, {"self-reference", "url", "email"})


class TestReplies(unittest.TestCase):
    def test_extract_json(self):
        self.assertEqual(council.extract_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(council.extract_json('Here: {"a": {"b": 2}} done'), {"a": {"b": 2}})
        self.assertIsNone(council.extract_json("no json"))

    def test_validate(self):
        ok, why = council.validate(json.loads(reply("b", "70", 40)))
        self.assertIsNone(why)
        self.assertEqual(ok["readability"], "B")
        self.assertEqual(ok["acceptance"], {"A": 70.0, "B": 40.0})
        self.assertIsNone(council.validate(json.loads(reply("C", 1, 2)))[0])
        self.assertIsNone(council.validate(json.loads(reply("A", 101, 2)))[0])
        bad_gap = json.loads(reply("A", 1, 2, [{"item": "x", "weaker": "both"}]))
        self.assertIsNone(council.validate(bad_gap)[0])
        # A missing rigor_gaps field is an unanswered question, not "no gaps found".
        no_gaps_field = json.loads(reply("A", 1, 2))
        del no_gaps_field["rigor_gaps"]
        self.assertEqual(council.validate(no_gaps_field), (None, "rigor_gaps missing"))
        self.assertIsNotNone(council.validate(json.loads(reply("A", 1, 2)))[0])  # [] is a valid answer

    def test_panel_rules(self):
        with self.assertRaises(SystemExit):
            council.check_panel([("anthropic", "m1"), ("openai", "o")], "anthropic")
        with self.assertRaises(SystemExit):
            council.check_panel([("anthropic", "m1"), ("anthropic", "m2")], "anthropic")
        council.check_panel([("anthropic", "m1"), ("anthropic", "m2"), ("openai", "o")], "anthropic")
        council.check_panel([("openai", "o")], "none")


class TestRunAndScore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "paper.tex").write_text(ORIGINAL)
        (d / "paper-rewrite.tex").write_text(REWRITE)
        self.pkg = d / "council"
        with mock.patch("sys.stdout", new=io.StringIO()):
            council.cmd_prepare(argparse.Namespace(
                original=[str(d / "paper.tex")], rewrite=[str(d / "paper-rewrite.tex")], venue="VENUE",
                audience="AUD", out=str(self.pkg), seed=7, force=False))

    def tearDown(self):
        self.tmp.cleanup()

    def run_council(self, behaviour, host="anthropic", calls=None, effort=None):
        calls = [] if calls is None else calls
        judges = [f"{p}:{m}" for p, m in (
            ("anthropic", "h1"), ("anthropic", "h2"), ("openai", "o1"), ("gemini", "g1"))]
        args = argparse.Namespace(dir=str(self.pkg), judge=judges, host=host, effort=effort, attempts=2,
                                  workers=2, key_env=None, yes=True)
        with mock.patch("sys.stdout", new=io.StringIO()):
            return council.cmd_run(args, caller=fake_judges(behaviour, calls))

    def test_package(self):
        manifest = json.loads((self.pkg / "manifest.json").read_text())
        roles = sorted(p["role"] for p in manifest["papers"].values())
        self.assertEqual(roles, ["original", "rewrite"])
        text = (self.pkg / "paper-1.tex").read_text() + (self.pkg / "paper-2.tex").read_text()
        self.assertNotIn("Lovelace", text)
        self.assertNotIn("AUTHOR QUESTION", text)
        self.assertIn("VENUE", (self.pkg / "prompt.txt").read_text())
        report = (self.pkg / "anonymization-report.txt").read_text()
        self.assertIn("self-reference", report)
        self.assertIn("removed as acknowledgments", report)
        self.assertIn("Difference Engine Foundation", report)  # the author sees exactly what went

    def test_swap_rule_host_split_and_resume(self):
        behaviour = {"h1": prefers_clear(), "h2": prefers_clear(),
                     "o1": prefers_clear(gap=True), "g1": always_a}
        calls = []
        rep = self.run_council(behaviour, calls=calls)
        self.assertEqual(len(calls), 8)
        j = rep["judges"]
        self.assertEqual(j["openai:o1"]["readability"], "rewrite")
        self.assertEqual(j["gemini:g1"]["readability"], "position")
        self.assertEqual(j["openai:o1"]["acceptance_summary"]["delta"], 10)
        s = rep["summary"]
        self.assertEqual(s["non_host_readability"], {"openai": "rewrite", "gemini": "tie"})
        self.assertEqual(s["families"]["anthropic"], "rewrite")
        self.assertEqual(s["rigor_gaps_against_rewrite"], 2)  # one per round
        gap = rep["rigor_gaps"][0]
        self.assertEqual(gap["quote_original"], "on the held-out set")
        self.assertEqual(gap["quote_rewrite"], "absent")
        self.assertEqual(s["signal"], "CHECK")
        self.assertTrue((self.pkg / "council-report.md").is_file())
        # A rerun reuses every valid reply and sends nothing.
        again = []
        self.run_council(behaviour, calls=again)
        self.assertEqual(again, [])
        # score alone recovers the panel and host from the saved run.
        with mock.patch("sys.stdout", new=io.StringIO()) as out:
            council.cmd_score(argparse.Namespace(dir=str(self.pkg), judge=None, host=None))
        self.assertIn("Council signal", out.getvalue())

    def test_clean_pass(self):
        rep = self.run_council({m: prefers_clear() for m in ("h1", "h2", "o1", "g1")})
        self.assertEqual(rep["summary"]["signal"], "OK")

    def test_acceptance_drop(self):
        rep = self.run_council({"h1": prefers_clear(), "h2": prefers_clear(),
                                "o1": prefers_clear(40, 60), "g1": prefers_clear(40, 60)})
        self.assertEqual(rep["summary"]["signal"], "CHECK")
        self.assertTrue(any("acceptance falls" in r for r in rep["summary"]["reasons"]))

    def test_self_preference(self):
        rep = self.run_council({"h1": prefers_clear(), "h2": prefers_clear(),
                                "o1": prefers_other, "g1": prefers_other})
        reasons = " ".join(rep["summary"]["reasons"])
        self.assertIn("self-model bias", reasons)
        self.assertIn("prefers the original", reasons)

    def test_invalid_reply_is_retried_then_recorded(self):
        calls = []
        rep = self.run_council({"h1": lambda d: "not json", "h2": prefers_clear(),
                                "o1": prefers_clear(), "g1": prefers_clear()}, calls=calls)
        self.assertEqual(sum(1 for m, _ in calls if m == "h1"), 4)  # 2 attempts x 2 orders
        self.assertEqual(rep["judges"]["anthropic:h1"]["readability"], "incomplete")
        self.assertEqual(rep["summary"]["signal"], "INCOMPLETE")

    def test_failed_judges_never_score_ok(self):
        # Three of four judges fail; one judge preferring the rewrite is not a council.
        bad = lambda d: "not json"  # noqa: E731
        rep = self.run_council({"h1": bad, "h2": bad, "g1": bad, "o1": prefers_clear()})
        s = rep["summary"]
        self.assertEqual(s["signal"], "INCOMPLETE")
        self.assertEqual(sorted(s["incomplete_judges"]), ["anthropic:h1", "anthropic:h2", "gemini:g1"])

    def test_effort_change_is_not_served_from_saved_replies(self):
        behaviour = {m: prefers_clear() for m in ("h1", "h2", "o1", "g1")}
        self.run_council(behaviour)
        calls = []
        rep = self.run_council(behaviour, calls=calls, effort=["openai=low"])
        self.assertEqual(sorted(m for m, _ in calls), ["o1", "o1"])  # only the judge whose effort changed
        self.assertEqual(rep["judges"]["openai:o1"]["effort"], ["low"])

    def test_refuses_without_consent(self):
        args = argparse.Namespace(dir=str(self.pkg), judge=["openai:o1"], host="none", effort=None,
                                  attempts=1, workers=1, key_env=None, yes=False)
        with mock.patch("sys.stdin", new=io.StringIO("")), mock.patch("sys.stdout", new=io.StringIO()):
            with self.assertRaises(SystemExit):
                council.cmd_run(args, caller=fake_judges({"o1": always_a}, []))
        self.assertFalse((self.pkg / "replies").exists())


if __name__ == "__main__":
    unittest.main()
