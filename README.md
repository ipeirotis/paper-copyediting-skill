# blue-pencil

[![Version](https://img.shields.io/badge/version-3.0.0-blue.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An academic editor for AI coding agents such as [Claude Code](https://claude.com/claude-code). It edits papers you have already written. Give it a section and it diagnoses what is weak, rewrites it, and explains every change. Give it the whole paper and it plans a revision with you, section by section, or, if you ask, rewrites the paper from scratch into a new file and checks the result against the original. Your citations, numbers, math, and voice are never silently changed.

## Install

You need `git` and `bash`. One command installs the skill and adds the `/paper:` commands to Claude Code in every project:

```bash
curl -sSL https://raw.githubusercontent.com/ipeirotis/blue-pencil/main/install.sh | bash -s -- --commands
```

Restart Claude Code (or start a new session) and type `/paper:` to see the commands.

- **Another coding agent?** The same command links the skill into `~/.agents/skills/` for agents that load skills from there. The `/paper:` commands are Claude Code only; elsewhere, ask in plain English.
- **claude.ai or another chat app?** Nothing to install. Paste [`SKILL.md`](SKILL.md) into the conversation along with your section.

## Use

Open Claude Code in your paper's folder and name the file or section:

```text
/paper:revise intro.tex
```

Plain English works too:

> Revise the introduction in `intro.tex` so it flows better.

The first time, it asks two questions: who the paper is for, and what stage it is at (first draft, response to reviewers, or final polish). To answer once per paper, save the answers in an `AGENTS.md` file in the paper's folder:

```bash
cp ~/.local/share/blue-pencil/examples/AGENTS.md.template AGENTS.md
```

Then replace the four `[REPLACE: ...]` lines. If the folder already has an `AGENTS.md`, copy just the `<paper_context>` block into it. `audience` and `revision_stage` are the ones that matter; `target_venue` and `core_thesis` sharpen whole-paper checks but are optional.

A full section edit returns four parts: **Diagnosis**, **Revised text**, **Change rationale**, and **Author questions**. [`examples/worked-example.md`](examples/worked-example.md) shows a complete run, and the other files in `examples/` show more cases.

LaTeX and plain text work directly. From Word or Google Docs, paste the text in and reapply formatting afterwards.

## Commands

If you are unsure, start with `/paper:revise`.

**One section**

| Command | What it does |
|---------|--------------|
| `/paper:revise <section>` | Diagnose, rewrite, and explain every change. The default. |
| `/paper:quick <passage>` | A quick, conservative edit with up to three change notes. |
| `/paper:feedback <section>` | Diagnosis only, no rewrite. |
| `/paper:clarify <section>` | Make it clearer to a reader outside your subfield. |
| `/paper:human <section>` | Give it a narrative line and remove phrasing that reads as AI-written. |
| `/paper:polish <section>` | Sentence-level copyediting once the argument is settled. |

**The whole paper**

| Command | What it does |
|---------|--------------|
| `/paper:read <paper>` | Read it cold, as your intended reader would, and report where that reader stops following. No rewrite. |
| `/paper:loop <paper>` | Revise the paper in stages, one section at a time, pausing for your approval at each step. |
| `/paper:teach <paper>` | Rewrite the paper from scratch into a new file, in an order a reader can follow, then check it against the original. Runs only after you opt in. |
| `/paper:consistency <paper>` | Find places where sections disagree or a summary no longer matches the text. |

**Reviews**

| Command | What it does |
|---------|--------------|
| `/paper:triage <decision letter>` | Rank reviewer comments by severity and map each to a section. |
| `/paper:rebut <comments + section>` | Edit only the paragraphs reviewers flagged. |
| `/paper:letter` | Draft or improve the response-to-reviewers letter. |

`<paper>` is the root `.tex` file (the skill follows its `\input` and `\include` lines) or the section files in reading order. `/paper:loop` also takes the paper's folder.

## Revising a whole paper: `/paper:loop` or `/paper:teach`

Both work on the full paper. Pick by what is wrong with it.

- **The structure works; the prose needs work.** Use `/paper:loop`. It keeps your paper's order and edits in place: a cold read of the whole paper, section-by-section rewrites, a consistency check, a refresh of the abstract and introduction, and a final polish. It stops when further edits would be different rather than better.
- **The content is right, but only the authors can follow the order.** Use `/paper:teach`. It writes a new version from scratch, planned the way a good lecture is: each part raises a question, defines what the reader needs, answers it, and leads into the next part. The text stays a research paper for your venue, with no "lecture", "student", or "let's".

### How `/paper:teach` works

```text
/paper:teach main.tex
```

1. **You opt in.** It names the new file (`main-rewrite.tex` by default), says what it will and will not change, and asks up to six questions: who the reader is, what they should take away, the venue and page limit, what may move to an appendix, which example already in the paper can run through it, and what is off-limits. Nothing is written until you say yes.
2. **You approve a plan.** It inventories the original (each claim at its stated strength, definitions, assumptions, formal results, method details, comparisons with prior work, limitations) and proposes a section plan with a length budget and any cuts. You can edit the plan before it starts.
3. **It writes the new file**, one section at a time. Your preamble, macros, figures, tables, equations, citations, numbers, notation, and terminology carry over unchanged. Open questions are marked in the file as `% AUTHOR QUESTION` comments.
4. **It checks rigor.** The new version is a draft until a check against the original passes: every inventory item is accounted for; nothing is weakened, overstated, or new; and a reviewer comparison asks what a skeptical reviewer at your venue would object to in the new version but not in the old one. It repairs what fails and checks again. Any trade between readability and rigor comes to you as a choice.
5. **Optional: a second opinion from other models.** It can send both versions, anonymized and in random order, to models from Anthropic, OpenAI, and Google, and ask which is easier to follow and which is more likely to be accepted at your venue. Each judge reads the pair twice with the order swapped, and judges from the same family as the model that wrote the rewrite are reported separately. Before anything is sent, it shows you the anonymized files and asks which providers may receive them. This step uses [`scripts/council.py`](scripts/council.py) and needs the provider SDKs (`pip install anthropic openai google-genai`) and your API keys (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`).

Your original files are never modified, and adopting the new version is your decision. Once you adopt it, run `/paper:read` on it, then `/paper:consistency` and `/paper:polish`.

## What it guarantees

- **Diagnosis before editing.** You see what is weak, and every change comes with a reason.
- **Your science stays intact.** Numbers, statistics, citations, equations, and quotes are never silently changed. Anything suspect comes back to you as a question.
- **Your voice stays, and it knows when to stop.** Prose that already works is returned unchanged rather than reworded to look busy. `/paper:teach` is the one mode that rewrites everything, and it writes to a new file.
- **No AI tells.** No em-dashes, no "Furthermore" or "Moreover", no throat-clearing, no manufactured hooks.
- **It shows its work.** Each revision lists the editing passes it ran (logic, section lens, exposition, altitude, hedging, narrative, rhythm, subtraction, style, copyediting) on a `References loaded:` line, so a skipped pass is visible.

## Companion skills

Blue Pencil edits prose. It does not run analyses or look up literature. For those, install these separately:

- [`facts-and-figures`](https://github.com/ipeirotis/facts-and-figures) checks reported numbers against a repository's analysis pipeline, regenerates figures from unchanged data, and runs analyses the author specifies.
- [`citation-needed`](https://github.com/ipeirotis/citation-needed) reads cited sources to audit citations and suggests prior work to look at.

The skills are independent: installing Blue Pencil does not install or call either one.

## Updating, pinning, and uninstalling

The installer clones the skill into `~/.local/share/blue-pencil` and links it into `~/.claude/skills/` and `~/.agents/skills/`. Manage it with that clone's `install.sh`:

```bash
~/.local/share/blue-pencil/install.sh --update
```

| Flag | What it does |
|------|--------------|
| `--update` | Update the skill and the `/paper:` commands. |
| `--check` | Show what is installed, the version, and the tracked ref. |
| `--ref v3.0.0` | Pin to a tag, branch, or commit. The pin stays until you change it. |
| `--commands` | Add the `/paper:` commands to every project. |
| `--init` | Inside a paper's git repo: write `AGENTS.md` from four prompts and add the `/paper:` commands to that repo only. |
| `--uninstall` | Remove the skill links and the global `/paper:` commands. |

Every flag also works through the one-liner: `curl -sSL https://raw.githubusercontent.com/ipeirotis/blue-pencil/main/install.sh | bash -s -- <flag>`. Running the one-liner with no flag installs the skill without the `/paper:` commands.

Use either `--commands` (every project) or `--init` (one repo) for the commands, not both.

<details>
<summary>Upgrades, downgrades, and older installs</summary>

**Upgrading from v2.** The v2 updater cannot run the migration logic added in v3 after it replaces its own checkout. After your first `--update`, run the new `install.sh --init` once inside every paper repo you initialized with v2. This removes the old analyst and scholar commands and refreshes `/paper:loop`.

**Repos set up with `--init`.** `--init` copies the commands into the repo. Running `--update` from inside that repo refreshes them; the installer cannot find your other paper repos on its own, so run it in each one. `--uninstall` leaves these copies in place; to remove them, delete `.claude/commands/paper/` and `.claude/agents/paper-reviser.md` in that repo.

**Pinning to an older release.** A release that predates the bundled commands cannot serve them, so pinning to it removes the registered commands but remembers that you had them. That release's own `install.sh` cannot restore them, and a pin to a tag or commit stays in place, so a plain `--update` selects the old release again. To come back, run the one-liner with an explicit newer ref, `bash -s -- --update --ref main`, or run `--commands` (and `--init` in each initialized paper repo) after updating. The downgrade prints this same note.

**The old name.** If you installed this as `paper-revision-editor`, running any `install.sh` mode once moves the install to the new name. Usage is unchanged.

</details>

## For maintainers

`make bump VERSION=x.y.z` keeps `VERSION`, `SKILL.md`, and the README badge in lockstep; `make test` runs the same checks as CI. See [`scripts/README.md`](scripts/README.md) for the release steps.

## License

MIT. See [`LICENSE`](LICENSE).
