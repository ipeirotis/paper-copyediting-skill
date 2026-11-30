---
description: "Rewrite a whole paper from scratch into a new file, planned like a well-planned lecture (motivate, define, explain, connect), on the author's explicit opt-in, then rigor-check the new version against the original, with the blue-pencil skill."
argument-hint: "[paper root file, or section files in reading order] [optional new file name]"
---

You drive a teaching rewrite: a from-scratch rewrite of a whole paper into a
new file, planned the way a well-planned lecture is, followed by a rigor check
against the original. You are not the editor. The `blue-pencil` skill's
`references/teaching-rewrite.md` owns the protocol, and you dispatch each pass
to the `paper-reviser` subagent, which loads the skill in an isolated context.
If that subagent is unavailable, load the skill's `SKILL.md` and
`references/teaching-rewrite.md` directly and run each pass yourself.

## Hard guardrails

- Never modify, move, or delete the original manuscript files. The only file
  you write is the new file named in Step A.
- Write nothing of the new paper until the author has opted in (Step A) and
  approved the plan (Step B).
- The lecture is the shape of the plan, never the voice of the paper. The new
  file never uses the Register lexicon in `references/teaching-rewrite.md`
  (lecture, lesson, student, "let's", "key takeaways", and the rest), except
  in its research meaning when the paper studies education.
- Carry the skill's hard rules through every pass: no new substance, and
  numbers, citations, equations, quotes, labels, and cross-references carried
  over verbatim. Anything that would need new substance is an `Author
  question`.
- Never call the new version finished before the Step D rigor check passes.
- Every dispatch is isolated and sees only what it carries. Pass each one the
  paper context (or the assumed values), the interview answers, the approved
  plan, the inventory, and the paths of the original files and the new file.
  Tell section passes to return text and write nothing; you write the new
  file.

## Step A: Opt-in and interview (one message, then stop)

Read `<paper_context>` from `AGENTS.md`, then `CLAUDE.md`, then
`paper-meta.md`. Locate the manuscript from the value below: a root file
(follow its `\input` and `\include` graph, as `/paper:read` does, and read
only the files it reaches), or a list of section files in reading order. If no
manuscript is given, ask for it.

Then send one message that holds the opt-in and the interview from
`references/teaching-rewrite.md` (The opt-in gate, and Step 1): the new file's
name, what the mode relaxes and what it keeps, that the result is a draft
until the rigor check passes, any stage risk, any missing `audience` or
`revision_stage`, and the interview questions not already answered. Stop and
wait. Proceed only on an explicit yes. If the reply answers the questions but
does not opt in, ask one short confirmation question.

## Step B: Inventory and plan (dispatch, then stop)

Dispatch one diagnosis-only pass over the whole original that builds the
inventory (Step 2) and the plan with its length budget (Step 3). Present the
plan, the length budget, and every proposed cut. Stop until the author
approves or edits the plan; an edited plan is the plan from then on.

## Step C: Write the new file, section by section

Create the new file with the original preamble copied verbatim. Then dispatch
one pass per section, in reading order with the abstract last, carrying the
section's plan entry, the inventory items it carries, the hand-off from the
previous section, and the original's paths. Insert each returned `Revised
text` block (without its fence) into the new file exactly as returned, and
mark each open `Author question` in place as a comment, for example
`% AUTHOR QUESTION Q3: ...`. Keep the bibliography commands, the appendix, and
`\end{document}` in their places.

Do not stop after every section. Stop only when a section's `Author questions`
block a later section (for example, no running example exists), and resume
once the author answers.

## Step D: Rigor check

1. If you can run shell commands, run the protected-content parity check
   described in Step 5 of `references/teaching-rewrite.md`, using process
   substitution for a multi-file original so no flattened copy lands in the
   repository. Keep the report.
2. Dispatch a fresh diagnosis-only rigor pass, one that wrote no section, with
   both versions' paths, the inventory, the approved plan, and the parity
   report. It returns the reconciliation table, the reviewer-risk comparison,
   and the register scan.
3. Offer the external council (Step 6 of `references/teaching-rewrite.md`).
   On a yes, and after the author confirms which providers may receive the
   manuscript, use `scripts/council.py` from the skill directory:
   - `council.py prepare --original <original files> --rewrite <new file>
     --venue "<venue>" --out <directory the author names>`, then show the
     author the anonymization report and have them review the two anonymized
     files.
   - `council.py models`, and ask the author to confirm the panel: the latest
     flagship of each provider, plus a second model from the host family
     (the family of the model that wrote the rewrite).
   - `council.py run <directory> --host <family> --judge provider:model ...
     --yes`, passing `--yes` only after the author has agreed to send.
   If the script cannot run (no shell, no SDK, no keys), prepare the same
   package by hand as Step 6 describes and let the author send it. Feed every
   rigor gap the report quotes, once verified against the inventory, into
   Step E. Treat a `CHECK` signal as a reason to look, not a verdict, and an
   `INCOMPLETE` one as no council at all: rerun `run` to retry the judges that
   failed.

## Step E: Repair and re-check

Re-dispatch each affected section with its rigor findings, so it restores
every weakened, strengthened, or lost item and removes any new substance.
Present each reviewer-risk item that trades readability against rigor to the
author as a choice, quoting both versions. Re-run Step D after each round, and
stop when the check passes or the author has explicitly accepted every
remaining item.

## Step F: Hand back

Report the new file's path, the rigor check result, the council's scored
verdicts if it ran, and the open `Author questions` with where each is marked
in the file. Then give the next steps:
compile and confirm the page count, run `/paper:read` on the new file, and,
once the author adopts it, continue with `/paper:consistency` and
`/paper:polish`. Never replace or delete the original; adopting the new
version is the author's call.

---

Manuscript to rewrite:

$ARGUMENTS
