# Teaching rewrite

Load this file for a whole-paper teaching rewrite: a `/paper:teach` dispatch,
or an explicit request to rewrite the whole paper from scratch, into a new
file, so that it teaches. It is the only mode in this skill that rewrites a
whole paper, and it runs only on the author's explicit opt-in. It writes a new
file beside the original and never edits the original.

Some drafts cannot be repaired section by section: the material is right, but
the order, the motivation, and the explanations follow the author's path to
the result rather than the reader's, and every per-section pass inherits that
order. A rewrite from scratch fixes the order at a known cost. With no
sentence-level correspondence to the original, it loses the per-change record
that normally catches a weakened claim or a dropped detail, and readability is
easy to buy with rigor. A reviewer who meets a more readable paper with thinner
formal content, softer positioning against prior work, or a missing robustness
check scores it lower. So this mode pairs the rewrite with an inventory of the
original and a rigor check against it, and the rewrite is a draft until that
check passes.

## The opt-in gate

Run this mode only when the author asks for a whole-paper rewrite into a new
file, by invoking `/paper:teach` or in plain words, and then confirms the
opt-in message. A general request to make the paper clearer, more readable, or
more educational is not an opt-in: route it to `/paper:clarify` per section or
to `/paper:loop` for the whole paper.

The opt-in message, sent once together with the interview, states:

- the new file's name (default: the root file's name with `-rewrite` before
  the extension, for example `paper-rewrite.tex`), and that the original files
  are not modified;
- what this mode relaxes and what it keeps (next section);
- that the result is a draft until the rigor check passes, and that the check
  compares the new version against the original item by item.

The stored `revision_stage` does not gate this mode, because the original
stays untouched. At `response to reviewers` or `final polish`, though, the
opt-in message names the risk: rewriting a reviewed or accepted paper from
scratch reopens what the reviewers already accepted, and any response letter
must then account for every change. At those stages, proceed only on a
confirmation that acknowledges the risk.

## What this mode relaxes, and what it keeps

Relaxed, for the new file only:

- **Restraint.** Prose is rewritten even where it passes the restraint checks,
  because the order and framing around it change.
- **The per-change ledger.** `before -> after` lines cannot describe a rewrite
  with no sentence correspondence. The inventory accounting below replaces
  them.
- **Sentence-level voice.** Rhythm and phrasing may change.
- **The one-question cap.** The interview asks up to six questions in one
  message.
- **The one-section unit and the order.** The plan spans the whole paper and
  may reorder paragraphs and sections, though the writing still proceeds one
  section at a time.

Kept, without exception:

- **The master rule and every constraint in `SKILL.md`.** No new claim,
  example, mechanism, definition, implication, or justification. Numbers,
  citations, equations, quotes, labels, and cross-references carry over
  verbatim. The em-dash ban and the banned-phrase list hold.
- **The author's names for things.** Terminology, notation, symbol names,
  abbreviations, and pronoun policy (`we`, `I`, or impersonal) stay as they
  are, so a reader moving between the two versions finds the same objects
  under the same names.
- **The author's framing (constraint 8).** Which result leads, which
  limitations are acknowledged, and how contributions are framed change only
  as plan items the author approves. A title change is an `Author question`,
  never an edit.
- **The template.** The preamble, document class, style files, packages,
  macros, bibliography commands, and every figure and table environment carry
  over verbatim. LaTeX comments move with the material they annotate; a
  comment whose material no longer exists is listed for the author, not
  dropped.
- **The venue's section structure.** Reorder and merge within the structure
  the venue expects (an Introduction, a Related Work section, any section the
  venue requires). Do not replace it with a tutorial arc.

## Step 1: Interview

At most six questions, in the opt-in message. Skip any that `<paper_context>`
or the request already answers.

1. Who is the reader? Default: the skill's reader model, a researcher trained
   in the venue's broad area but not expert in this exact topic
   (`references/exposition.md`).
2. What should that reader be able to explain to a colleague after reading the
   paper? If `core_thesis` is set, confirm it instead of asking.
3. Which constraints are fixed: target venue, page limit, required sections,
   anonymization?
4. What may move to an appendix, and what must stay in the body (for example
   the statement of the main theorem, or the main results table)?
5. Which example, case, or dataset already in the paper can serve as the
   running example? If none exists, that is an `Author question`; never invent
   one.
6. Is any part off-limits (a section a coauthor owns, a passage reviewers
   already accepted)?

## Step 2: Inventory the original

Before planning, inventory the original front to back. The inventory is the
contract the new version must honor and the basis of the rigor check. Give
every item an ID and its location in the original.

- **Protected tokens.** Numbers, statistics, citation keys, equations,
  `\label` and `\ref` keys, figures, tables, and environments. The mechanical
  check in Step 5 covers these, so list them per section rather than one by
  one.
- **C, claims.** Each contribution claim and each finding, at its exact
  strength: the verb (shows, suggests, is consistent with), the scope
  qualifiers (on the held-out set, in our sample), the hedges, and the
  evidence it rests on.
- **D, definitions and notation.** Each formal definition and each symbol.
- **A, assumptions.** Model and identification assumptions, theorem
  hypotheses, and the conditions under which each result holds.
- **T, formal results.** Each theorem, proposition, lemma, and corollary, with
  its proof or proof sketch and where that proof lives.
- **M, method and replication detail.** Data sources, sample construction,
  preprocessing, hyperparameters, protocols, statistical tests, robustness
  checks, and ablations: what a reviewer needs to judge or replicate the work.
- **R, positioning.** Each contrast with prior work ("unlike X, we..."), each
  baseline, and each statement of what is new.
- **L, limitations.** Each limitation, threat to validity, negative or null
  result, and scope condition.
- **V, venue elements.** Required statements and checklists (ethics,
  reproducibility, data availability, limitations), anonymization, and any
  mandated format.

## Step 3: Plan the paper like a well-planned lecture

Plan the new version the way a good lecturer plans a talk: each part opens a
question, gives the reader what they need to answer it, answers it, and hands
the next question to the part that follows. Write one plan entry per section
and subsection:

- **Question.** What this part answers, and why the reader wants the answer
  at this point.
- **Brings in.** What the reader already knows from earlier parts.
- **Defines.** The new objects, in order, each with its role before its name.
- **Explains.** The intuition, then the full formal or technical statement,
  then the running example applied to it.
- **Hands off.** What the reader now understands, and the question the next
  part answers.
- **Carries.** The inventory IDs this part holds.

Every inventory item gets a destination: a section of the new body, or the
appendix. An item with no destination is a proposed cut, listed for the
author's approval; a C, A, T, R, or L item is never cut without it.

The plan also sets a length budget. A teaching rewrite tends to grow, because
motivation and examples take space, and a paper over the page limit is
rejected however readable it is. Name where the space comes from: detail moved
to the appendix within the Step 1 answers, restatements merged, signposts cut.

The author approves the plan before any writing. Lecture vocabulary belongs in
the plan, never in the paper (see Register below).

## Step 4: Write, one section at a time

Write each section from its plan entry, in reading order, except the abstract,
which is written last so it summarizes the body as written. Inside each
section, follow the plan's rhythm: motivate, define, explain, connect. These
steps schedule existing passes at section grain; they add no new rules:

| Step | Existing rule |
|---|---|
| Motivate | The knowledge gap and the OCAR arc (`references/narrative-spine.md`); the puzzle-first opening (`references/edit-checks.md`) |
| Define | Role before name, one new object at a time, no definition debt (`references/exposition.md`) |
| Explain | Question before machinery, intuition before formalism, a concrete anchor from the manuscript (`references/exposition.md`) |
| Connect | A payoff at the end of each paragraph, and a question carried into the next part (`references/reader-pleasure.md`, `references/cold-read.md`) |

Then run the per-section revision sweep from `SKILL.md` on the new text at its
first-draft setting. Altitude and the precision budget still govern the
abstract and introduction: an early simplification must pass the
refinement-vs-retraction test and be discharged in full where the claim is
established. The style scrub and copyediting run last.

Four rules protect rigor while writing:

- **Intuition goes before the formal statement, never in place of it.** Every
  D, A, and T item reappears at the precision it had in the original.
- **The contribution arrives no later than it did.** Keep the motivation
  short: the introduction states the contribution at least as early as the
  original did, counted in words from the start. Reviewers form their view on
  the first page.
- **Teach the paper, not the field.** Explain what is new or specific to this
  paper, not what the venue's readers already know. Textbook definitions of
  the field's standard concepts and methods read as unfamiliarity with the
  field and make the contribution look smaller.
- **Each claim keeps its strength.** A clearer sentence carries the same verb,
  scope, and hedges as its inventory entry, unless the precision budget moves
  a scope hedge to the section that establishes the claim.

## Register: a research paper, not lecture notes

The lecture is the shape of the plan, and it must be invisible in the text.
The new version reads as a research paper written for the target venue, in
the venue's register, and nothing in it points to a classroom or to a
revision. Never write, in the new file:

- **Classroom nouns:** lecture, lesson, student, syllabus, homework, quiz,
  learning objective, tutorial, exercise for the reader, and class or course
  in their classroom sense (a technical "class label", "model class", or "of
  course" is not a hit).
- **Classroom moves:** "today we will", "in this section we will learn",
  "let's", "you will see", any address to the reader as "you", "think of it
  as", "don't worry", "spoiler", "before we dive in", "a gentle
  introduction", "a quick recap".
- **Study aids:** "key takeaways" or "the takeaway", "TL;DR", "in a
  nutshell", recap or summary boxes, question headings ("Why should we
  care?").
- **Comments on the rewrite:** "in this revised version", "rewritten for
  clarity", or any reference to an earlier draft.

The one exemption is domain use: when the paper studies education, these
words keep their research meaning ("students in the treatment arm").
`references/ai-tells-to-avoid.md` applies in full; its manufactured-hook ban
covers the "Imagine..." opener a teaching rewrite is tempted to add.

## Step 5: Rigor check against the original

Run the check in a fresh pass that did not write the rewrite, reading both
versions, so it does not inherit the writer's intentions. It has four parts.

1. **Protected-content parity.** Where a shell is available, run the code
   grader that ships with the skill on the original and the new version:
   `python3 -I <skill dir>/evals/protected.py <original> <new>`. It compares
   citations, numbers, math, cross-references, environments, quotes, and
   comments as multisets, so moving a section does not register as a change.
   For an original split across `\input` files, pass the files concatenated in
   reading order through process substitution (`<(cat intro.tex method.tex)`),
   so no extra file lands in the repository. Every reported difference is an
   approved cut, an `AUTHOR QUESTION` marker comment, or a defect. Without a
   shell, compare the inventory's protected tokens by reading, and label the
   result a self-check rather than a verified one.
2. **Inventory reconciliation.** Give every C, D, A, T, M, R, L, and V item one
   verdict, with its location in the new version:
   - *kept* or *moved* (name the new location);
   - *weakened*: a scope qualifier or hedge dropped, a condition omitted, a
     formal statement replaced by an informal one, a method detail summarized
     past what replication needs;
   - *strengthened*: a claim made broader, more causal, or more certain than
     in the original;
   - *lost*;
   - *cut by approval* (name the plan item).

   Then check the other direction. A claim, example, mechanism, or definition
   in the new version that traces to no inventory item is new substance under
   constraint 1, and it comes out.
3. **Reviewer-risk comparison.** Read both versions as a skeptical reviewer at
   the target venue would, and list each objection the new version invites
   that the original did not:
   - the contribution looks smaller or arrives later;
   - the positioning against prior work is softer or vaguer;
   - the formal content looks thinner, for example a definition, assumption,
     or proof moved out of the body where the venue expects it;
   - a claim overreaches;
   - a required section, statement, or checklist is missing;
   - the paper exceeds the length limit (estimate from the word count against
     the original, and ask the author to compile and confirm the page count);
   - the tone reads as a tutorial or as lecture notes;
   - field basics are over-explained.

   List also what the original did well that the new version lost, and the
   objections the original invited that the new version removes, so the author
   sees the trade in both directions.
4. **Register scan.** Grep the new file for the Register lexicon and report
   each hit with its line, separating violations from domain and technical
   uses ("students in the treatment arm", "class label").

The check passes when no item is weakened, strengthened, lost, or new; every
cut was approved; the parity report is clean or fully explained; the register
scan is clean; and every reviewer-risk item is fixed or explicitly accepted by
the author. A fix restores the original's content in the new file, since that
content is the author's. It never re-hedges the abstract or introduction to
pay a precision debt (`references/precision-budget.md`). Re-run the check after
each round of fixes.

## Step 6: External council (optional, run by the author)

The Step 5 check is still one model family judging a rewrite it wrote. A panel
of other models gives an outside read on the two questions reviewers decide:
which version is easier to follow, and which is likelier to be accepted at the
target venue. This skill makes no network calls and sends nothing anywhere. It
prepares the package and scores the replies; the author, or tooling the author
names, sends it. Sending an unpublished manuscript to a third-party service is
the author's decision, so confirm it for each provider before preparing
anything. Where a shell and the provider keys are available,
`scripts/council.py` runs steps 1 (for LaTeX sources), 4, 5, and 6, and
enforces step 3; its docstring gives the commands.

1. **Anonymize both versions the same way.** Remove author names,
   affiliations, acknowledgments, funding and grant numbers, self-identifying
   phrasing ("our earlier work [12]"), every LaTeX comment (the `AUTHOR
   QUESTION` markers included), file names, and anything that shows which
   version is the rewrite. Label the two at random as Version A and Version B,
   and give both in the same form (both compiled PDFs, or both flattened
   sources).
2. **Choose the panel at run time.** Use the latest flagship model of each
   provider the author uses (for example Claude, ChatGPT, and Gemini). Never
   take model names from a list written in advance, since the lineups change.
   Record each exact model ID and the date.
3. **Control for self-model bias.** The family that wrote the rewrite (the
   host family) may prefer text in its own style. Fill the host family's seat
   with at least two current models of that family, the writing model and a
   sibling, and report their verdicts beside the other families' verdicts,
   not merged into them. A preference for the rewrite that only the host
   family expresses is not a win.
4. **Ask every judge the same question.** `scripts/council.py` reads this
   block and sends it verbatim, with the two placeholders filled in:

   ```
   You are reviewing two versions of the same research paper, labeled
   Version A and Version B, for <target venue>. Its intended readers are
   <audience>. Read both versions in full before answering, and judge them as
   a careful reviewer for that venue would, on what each version says and how
   it says it.

   Return only a JSON object, with no other text, in exactly this shape:
   {
     "readability": "A" or "B" or "tie",
     "readability_reason": "two sentences",
     "acceptance": {"A": integer from 0 to 100, "B": integer from 0 to 100},
     "objections": {"A": ["...", "...", "..."], "B": ["...", "...", "..."]},
     "rigor_gaps": [
       {"item": "what differs", "weaker": "A" or "B",
        "quote_A": "...", "quote_B": "..."}
     ]
   }

   "readability" names the version a reader of this venue can follow with
   less effort. "acceptance" is your estimate, in percent, of each version's
   chance of acceptance at <target venue>. "objections" lists the three
   strongest objections a reviewer would raise to each version.
   "rigor_gaps" lists every claim scope or strength, assumption, formal
   result, method detail, or comparison with prior work that one version
   states and the other omits or weakens. Quote the passage from each
   version, or write "absent" for the version that omits it. Use an empty
   list when there are none.
   ```

5. **Run two rounds per judge, with the A and B order swapped.** This is the
   rule the skill's own evaluation harness uses (`evals/README.md`): a
   readability preference counts only if it survives the swap; one that
   follows position is a tie. Average each judge's two acceptance estimates
   and report the spread between rounds.
6. **Score the replies.** Tabulate per judge and per round: the readability
   verdict after the swap, the acceptance estimates with their spread, and the
   objections. Report the cross-family verdict (host family excluded) and the
   host family's verdicts separately. Every rigor gap a judge quotes goes into
   the Step 5 reconciliation as a candidate defect, and counts only once it is
   verified against the inventory, since a judge can be wrong.

The council informs the author's decision; it does not replace Step 5, and
Step 5 does not replace it. A rewrite that wins on readability across families
but whose acceptance estimate falls below the original's by more than the
judges' own round-to-round spread goes back to Step 5 repairs, starting with
the objections and rigor gaps the judges cited.

## Output conventions

Each pass returns the four-section output from `SKILL.md`, with these
substitutions:

- **Plan pass (Steps 2 and 3).** Diagnosis only. The `Diagnosis` block holds
  the inventory and the plan, with no seven-item cap. `Revised text` reads
  `No rewrite requested.`
- **Section pass (Step 4).** `Diagnosis` opens with the section's plan entry
  and its `Reader map:` line. `Revised text` holds the new section. In `Change
  rationale`, the word-count and `References loaded:` lines stay, and the
  `before -> after` lines are replaced by one `Carries:` line listing the
  inventory IDs the section now holds, plus one line for each planned item the
  section did not place, with the reason.
- **Rigor pass (Step 5).** Diagnosis only. The `Diagnosis` block holds the
  parity report, the reconciliation table, the reviewer-risk comparison, and
  the register scan, with no seven-item cap. `Revised text` reads `No rewrite
  requested.`

Open `Author questions` do not block writing the draft, since the original is
untouched. Each one is marked in place in the new file as a comment that the
build ignores (in LaTeX, `% AUTHOR QUESTION Q3: ...`), so it is found and
resolved before the new version replaces anything.

Once the check passes, the new version is an ordinary manuscript: run
`/paper:read` on it, then continue with `/paper:consistency` and, at the end,
`/paper:polish`.
