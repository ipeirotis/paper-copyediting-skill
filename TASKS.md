# TASKS: Will's plan to Dec 18

## Goal for this term (by Dec 18)

Find out whether Blue Pencil still beats plain Claude on real papers, not
only on the repo's own examples. Concretely: 10 new passages from openly
licensed papers, run through the existing pilot in `evals/`, with Will's own
verdicts on the pairs, and a one-page summary.

## The bigger goal

An evaluation suite that shows, with numbers, where Blue Pencil helps, where
it changes meaning, and where it makes things worse, so every change to the
skill ships with a before/after measurement. The full plan, tasks A to G, is
in [BACKLOG.md](BACKLOG.md). This term covers a small slice of B2 (real
passages) and D3 (checking the model graders against people).

## How a week works

- **Start of the week:** read your week's section and ask Claude to plan it.
  Correct the plan before any work starts.
- **During the week:** one thing at a time, one pull request per change. Check
  the result yourself before it is merged.
- **Ask Panos first:** any full model run (each Blue Pencil edit costs about
  $0.43), any passage whose license is not CC BY or CC0, and any change to
  `SKILL.md` or `references/`.
- **End of the week:** tick the boxes, add a Notes line, and send Panos a short
  update: what got done, what is stuck, what you plan next.

Budget: about 3 hours a week.

## Where we are

- The pilot in `evals/` works: it edits each passage with and without Blue
  Pencil, three times each, and grades every edit three ways (a code check for
  numbers and citations, a meaning grader, and a blinded quality grader).
- It has 7 passages: 4 from the repo's own examples and 3 written by hand. All
  were written by us, so they say little about real papers.
- Latest result (Oct 16, 7 passages, `evals/results/ste-comparison/`): Blue
  Pencil passed both the code and meaning checks in 13 of 21 edits; plain
  Claude in 8 or 9 of 21.
- The model graders are not checked against people yet. In the first pilot
  (`evals/results/pilot-001/`), Panos agreed with the quality grader on only 4
  of 12 pairs.

## Will

### Nov 30 to Dec 6: get set up

- [ ] Kickoff call with Panos on Monday, Nov 30 at 12 PM.
- [ ] Have Claude walk you through `evals/README.md`, then run one passage end
  to end (run, grade, report). Done when you can read its `report.md` and
  explain each column.
- [ ] Yourself: read `evals/results/pilot-001/review.md`, then pick 10
  passages from arXiv papers under CC BY or CC0, from different fields and
  section types. Send Panos the list (paper, section, license) before adding
  them.

### Dec 7 to 13: ten real passages

- [ ] Have Claude add the 10 passages as cases, each with its paper context,
  an editing request, and its source and license. Done when
  `run_pilot.py --dry-run` lists all 10.
- [ ] Check it yourself: read every case and confirm the passage and context
  match the paper.
- [ ] Once Panos says go, run the pilot on the 10 new cases (3 runs each, with
  `--cases`) and grade it.

### Dec 14 to 18: finals, lighter

- [ ] Yourself: fill in the blinded review sheet for at least 15 of the new
  pairs, before reading the graders' verdicts.
- [ ] Have Claude compare your verdicts with the graders' and write a one-page
  summary in `docs/`: does Blue Pencil still win on real papers, and where do
  you and the graders disagree.
- [ ] Draft the January plan with Panos.

## January

Grow to about 30 real passages (B2), add a second person's labels and measure
grader agreement properly (D3), then the trap and defect cases (B3, B4), and
only then changes to the skill itself (F).
