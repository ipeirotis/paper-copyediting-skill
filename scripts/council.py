#!/usr/bin/env python3
"""Council of models: compare two versions of a paper with judges from several providers.

This runs Step 6 of references/teaching-rewrite.md (the external council) for a
teaching rewrite, or for any two versions of one paper. It sends the same
anonymized pair to the latest models of several providers, asks each which
version is easier to follow and how likely each is to be accepted at the
target venue, runs every judge twice with the order of the versions swapped,
and reports the host family (the family of the model that wrote the rewrite)
separately from the others.

Subcommands:

  prepare   Flatten and anonymize both versions, give them neutral labels,
            and write the package to a directory. No network.
              council.py prepare --original paper.tex --rewrite paper-rewrite.tex \\
                  --venue "ICML 2027" --out council/
            Review council/anonymization-report.txt and the anonymized files
            before sending anything.

  models    List the models each provider offers, to pick the latest flagship
            of each at run time.
              council.py models [--provider anthropic]

  run       Send the package to the judges, two rounds per judge with the
            order swapped, then score. Replies are saved as they arrive, so a
            rerun retries only the judges that gave no valid reply.
              council.py run council/ --host anthropic \\
                  --judge anthropic:<writing model> --judge anthropic:<sibling model> \\
                  --judge openai:<model> --judge gemini:<model>

  score     Score the saved replies again. No network.
              council.py score council/

Keys are read from ANTHROPIC_API_KEY (or ANTHROPIC_CLAUDE_KEY), OPENAI_API_KEY,
and GEMINI_API_KEY (or GOOGLE_API_KEY); --key-env provider=NAME overrides.
Each provider's SDK is imported only when that provider is used:

  pip install anthropic openai google-genai

Sending an unpublished manuscript to a third-party service is the author's
decision. `run` lists every provider that will receive the package and asks
before sending; pass --yes only after the author has agreed.
"""

import argparse
import base64
import concurrent.futures
import datetime
import hashlib
import json
import os
import random
import re
import sys
import textwrap
import time
from pathlib import Path

PROVIDERS = ("anthropic", "openai", "gemini")
KEY_ENVS = {
    "anthropic": ["ANTHROPIC_API_KEY", "ANTHROPIC_CLAUDE_KEY"],
    "openai": ["OPENAI_API_KEY"],
    "gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
}
# Effort is a judgment-quality setting: the default asks the models that take it to
# reason at length about two whole papers. "none" leaves the provider's default.
DEFAULT_EFFORT = {"anthropic": "high", "openai": "high", "gemini": "none"}
DEFAULT_AUDIENCE = ("researchers trained in the venue's broad area who are not "
                    "experts in this paper's exact topic")
ORDERS = ("12", "21")  # "12": paper-1 is Version A; "21": paper-2 is Version A.
REFERENCE = Path(__file__).resolve().parent.parent / "references" / "teaching-rewrite.md"
TEXT_SUFFIXES = {".tex", ".md", ".txt"}


# --------------------------------------------------------------------------
# Prompt


def load_prompt_template(reference=REFERENCE):
    """Return the judge prompt from references/teaching-rewrite.md (its Step 6 block)."""
    text = Path(reference).read_text()
    m = re.search(r"^([ \t]*)```[ \t]*\n((?:[ \t]*You are reviewing two versions).*?)^[ \t]*```",
                  text, re.M | re.S)
    if not m:
        sys.exit(f"could not find the judge prompt block in {reference}")
    return textwrap.dedent(m.group(2)).strip() + "\n"


def fill_prompt(template, venue, audience):
    return template.replace("<target venue>", venue).replace("<audience>", audience)


def sha(data):
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()[:16]


# --------------------------------------------------------------------------
# LaTeX flattening and anonymization

# Literal text: verbatim-like environments and \verb spans print as written, so nothing
# inside them is a comment, a heading, an \input, or an identity macro. Every step that
# rewrites LaTeX masks them first and restores them unchanged afterwards.
_VERB_INLINE = re.compile(r"\\verb\*?([^A-Za-z\s*])[^\n]*?\1")
_LITERAL = re.compile(r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted)\}.*?\\end\{\1\}"
                      r"|\\verb\*?([^A-Za-z\s*])[^\n]*?\2", re.S)
_MASK = re.compile("\x00(\\d+)\x00")
_ENV_OPEN = re.compile(r"\\begin\{(verbatim\*?|Verbatim|lstlisting|minted|comment)\}")


def mask_literal(text, pattern=_LITERAL):
    """Replace each literal region with a placeholder. Returns (masked text, regions)."""
    regions = []

    def keep(m):
        regions.append(m.group(0))
        return f"\x00{len(regions) - 1}\x00"

    return pattern.sub(keep, text), regions


def unmask_literal(text, regions):
    return _MASK.sub(lambda m: regions[int(m.group(1))], text)


def strip_comments(text):
    """Remove LaTeX comments, keep escaped \\%, and drop lines that were only a comment.

    Lines inside verbatim-like environments are kept as they are, except that a
    comment environment is removed whole. A % inside \\verb is literal, not a comment.
    """
    out, env, removed = [], None, 0
    for line in text.split("\n"):
        if env:
            if re.search(r"\\end\{" + re.escape(env) + r"\}", line):
                if env != "comment":
                    out.append(line)
                env = None
            elif env != "comment":
                out.append(line)
            continue
        masked, spans = mask_literal(line, _VERB_INLINE)
        live = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        # Look for an opener only in the live part of the line: "% \begin{comment}" is
        # itself a comment, and the text after it is still in the compiled paper.
        m = _ENV_OPEN.search(live)
        if m:
            env = m.group(1)
            if env == "comment":
                removed += 1
                continue
            out.append(line)  # a verbatim opener line: % has no comment meaning after it
            continue
        new = unmask_literal(live, spans)
        if new != line:
            removed += 1
            if not new.strip():
                continue
        out.append(new)
    return "\n".join(out), removed


def _group_end(text, i, open_ch="{", close_ch="}"):
    """Index just past the balanced group that opens at text[i]."""
    depth = 0
    j = i
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return len(text)


def drop_macro(text, name, nargs=1, replacement=""):
    """Remove every \\name[opt]{arg}... (nargs brace groups). Returns (text, count)."""
    pat = re.compile(r"\\" + re.escape(name) + r"(?![A-Za-z@])\*?")
    pos, count, parts = 0, 0, []
    while True:
        m = pat.search(text, pos)
        if not m:
            break
        j = m.end()
        k = j
        while k < len(text) and text[k] in " \t\n":
            k += 1
        if k < len(text) and text[k] == "[":
            k = _group_end(text, k, "[", "]")
        got = 0
        while got < nargs:
            while k < len(text) and text[k] in " \t\n":
                k += 1
            if k < len(text) and text[k] == "{":
                k = _group_end(text, k)
                got += 1
            else:
                break
        if got < nargs:  # not a call with arguments (a definition, say): leave it
            parts.append(text[pos:j])
            pos = j
            continue
        parts.append(text[pos:m.start()])
        parts.append(replacement)
        pos = k
        count += 1
    parts.append(text[pos:])
    return "".join(parts), count


def drop_env(text, name, log=None):
    pat = re.compile(r"\\begin\{" + re.escape(name) + r"\}.*?\\end\{" + re.escape(name) + r"\}", re.S)
    if log is not None:
        log.extend(m.group(0) for m in pat.finditer(text))
    return pat.subn("", text)


_LEVELS = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4,
           "paragraph": 5, "subparagraph": 6}
_ACK_HEAD = re.compile(
    r"\\(part|chapter|section|subsection|subsubsection|paragraph|subparagraph)\*?\s*"
    r"\{\s*Acknowledge?ments?\s*\}|\\acknowledge?ments?(?![A-Za-z])", re.I)
_HEADING = re.compile(r"\\(part|chapter|section|subsection|subsubsection|paragraph|subparagraph)(?![A-Za-z])")
_ACK_STOP = re.compile(r"\\(?:appendix|bibliography|bibliographystyle|printbibliography)(?![A-Za-z])"
                       r"|\\begin\{(?:thebibliography|document)\}|\\end\{document\}")
_DEF_START = re.compile(
    r"\\(?:(?:re|provide)?newcommand|DeclareRobustCommand|(?:New|Renew|Provide|Declare)DocumentCommand"
    r"|(?:re)?newenvironment)\*?(?![A-Za-z@])|\\[egx]?def(?![A-Za-z@])")


def _definition_end(text, m):
    """Index just past the macro or environment definition that m starts, or None."""
    k = m.end()
    while k < len(text) and text[k] in " \t\n":
        k += 1
    if k < len(text) and text[k] == "{":  # {\name} or {envname}
        k = _group_end(text, k)
    else:  # \name
        n = re.match(r"\\(?:[A-Za-z@]+|.)", text[k:])
        if not n:
            return None
        k += n.end()
    word = m.group(0)
    if re.match(r"\\[egx]?def", word):  # parameter text, then the body
        j = text.find("{", k)
        return _group_end(text, j) if 0 <= j - k <= 200 else None
    bodies = 2 if ("DocumentCommand" in word or "environment" in word) else 1
    while bodies:
        while k < len(text) and text[k] in " \t\n":
            k += 1
        if k < len(text) and text[k] == "[":  # [n] and [default]
            k = _group_end(text, k, "[", "]")
        elif k < len(text) and text[k] == "{":
            k = _group_end(text, k)
            bodies -= 1
        else:
            return None
    return k


def _definition_spans(text):
    spans = []
    for m in _DEF_START.finditer(text):
        if spans and m.start() < spans[-1][1]:
            continue
        end = _definition_end(text, m)
        if end is not None:
            spans.append((m.start(), end))
    return spans


def drop_ack_sections(text, log=None):
    """Remove each acknowledgment heading and its body, up to the next heading of the same
    or higher rank (a \\subsection acknowledgment stops at the next \\subsection), the
    appendix, the bibliography, \\begin{document}, or the end of the document. The
    \\acknowledgments command form counts as a section. A heading inside a macro
    definition (a preamble helper that typesets the acknowledgments) is not one."""
    count, pos = 0, 0
    spans = _definition_spans(text)
    while True:
        m = _ACK_HEAD.search(text, pos)
        if not m:
            return text, count
        if any(s <= m.start() < e for s, e in spans):
            pos = m.end()
            continue
        level = _LEVELS[m.group(1).lower()] if m.group(1) else _LEVELS["section"]
        stop_m = _ACK_STOP.search(text, m.end())
        stop = stop_m.start() if stop_m else len(text)
        for h in _HEADING.finditer(text, m.end(), stop):
            if _LEVELS[h.group(1)] <= level:
                stop = h.start()
                break
        if log is not None:
            log.append(text[m.start():stop])
        text = text[:m.start()] + text[stop:]
        pos = m.start()
        spans = _definition_spans(text)
        count += 1


# Identity macros: name -> number of brace arguments. \author is replaced, the rest dropped.
_ID_MACROS = {
    "thanks": 1, "affiliation": 1, "affil": 1, "institute": 1, "address": 1, "email": 1,
    "orcid": 1, "authornote": 1, "additionalaffiliation": 1, "IEEEauthorblockN": 1,
    "IEEEauthorblockA": 1, "icmlauthor": 2, "icmlaffiliation": 2,
    "icmlcorrespondingauthor": 2, "aistatsauthor": 1, "aistatsaddress": 1, "pdfinfo": 1,
}
_ID_ENVS = ("ack", "acks", "acknowledgment", "acknowledgments", "acknowledgement",
            "acknowledgements", "icmlauthorlist")


_SCIENCE = re.compile(r"\\begin\{(?:theorem|lemma|proposition|corollary|proof|definition|equation|align"
                      r"|figure|table)\*?\}|\\(?:cite[a-z]*|ref|eqref)\{")


def describe_removal(snippet):
    """One report line for removed acknowledgment text, marked CHECK when it is long or holds
    what looks like scientific content, so an over-deletion is visible before sending."""
    flat = " ".join(snippet.split())
    check = len(snippet) > 1500 or _SCIENCE.search(snippet)
    return (f"removed as acknowledgments, {len(snippet):,} characters"
            + ("; CHECK, it may hold more than acknowledgments" if check else "") + f": {flat[:160]}")


def anonymize_tex(text, log=None):
    """Remove comments, author identity, and acknowledgments. Returns (text, removed counts).
    When log is a list, the removed acknowledgment text is appended to it."""
    counts = {}
    text, counts["comments"] = strip_comments(text)
    text, literal = mask_literal(text)  # an example in a listing is not the paper's own markup
    text, counts["author"] = drop_macro(text, "author", 1, r"\author{Anonymous}")
    for name, nargs in _ID_MACROS.items():
        text, n = drop_macro(text, name, nargs)
        if n:
            counts[name] = n
    for env in _ID_ENVS:
        text, n = drop_env(text, env, log if env.startswith("ack") else None)
        if n:
            counts["env:" + env] = n
    text, counts["acknowledgment sections"] = drop_ack_sections(text, log)
    text, n = re.subn(r"pdfauthor\s*=\s*\{[^{}]*\}\s*,?", "", text)
    if n:
        counts["pdfauthor"] = n
    return unmask_literal(text, literal), {k: v for k, v in counts.items() if v}


def anonymize_plain(text):
    text, n = re.subn(r"<!--.*?-->", "", text, flags=re.S)
    return text, ({"html comments": n} if n else {})


# \input and \include take one brace group; \import and \subimport take exactly two. A
# shared optional second group would swallow a following "{\bfseries ...}" and delete it.
# The plain TeX form "\input results" takes a file name ended by a space or line end.
_INPUT = re.compile(r"\\(?:(input|include)(?![A-Za-z])\s*\{([^{}]*)\}"
                    r"|(import|subimport)(?![A-Za-z])\s*\{([^{}]*)\}\s*\{([^{}]*)\}"
                    r"|(input)(?![A-Za-z])[ \t]+([^\s{}\\%\x00]+))")
_ANY_INCLUSION = re.compile(r"\\(?:input|include|import|subimport)(?![A-Za-z])")


def flatten_tex(path, depth=0, warnings=None, root=None, base=None, only=None):
    """Inline \\input, \\include, \\import, and \\subimport recursively, after stripping
    comments, so a commented-out \\input is not followed.

    Paths follow LaTeX and the import package: \\input and \\include resolve from the
    current import directory, which is the root file's directory until an \\import
    changes it; \\import{dir}{file} sets it to dir under the root, and \\subimport{dir}{file}
    to dir under the current import directory, for everything the imported file includes.
    An \\include that the root's \\includeonly leaves out is dropped, as in the compiled paper.
    """
    warnings = [] if warnings is None else warnings
    path = Path(path)
    root = Path(root) if root else path.parent
    base = Path(base) if base else root
    text, _ = strip_comments(path.read_text())
    if depth > 20:
        sys.exit(f"\\input nesting deeper than 20 levels at {path}")
    # An \input inside verbatim text is an example, not an inclusion.
    masked, literal = mask_literal(text)
    if depth == 0:
        io = re.search(r"\\includeonly\s*\{([^{}]*)\}", masked)
        only = {s.strip() for s in io.group(1).split(",") if s.strip()} if io else None

    # Any inclusion command in a form the patterns do not know would silently leave its
    # file out of the package: say so in the report rather than send an incomplete paper.
    known = {m.start() for m in _INPUT.finditer(masked)}
    for c in _ANY_INCLUSION.finditer(masked):
        if c.start() not in known:
            snippet = masked[c.start():c.start() + 80].split("\n")[0]
            warnings.append(f"unrecognized inclusion, left as is, so its content is missing "
                            f"from the package: {unmask_literal(snippet, literal)}")

    def resolve(m):
        if m.group(1) == "include" and only is not None and m.group(2).strip() not in only:
            warnings.append(f"excluded by \\includeonly, left out: {m.group(0)}")
            return ""
        if m.group(6):  # \input results: the plain TeX form
            target, new_base = base / m.group(7), base
        elif m.group(1):  # \input{a} or \include{a}: the import directory stays as it is
            target, new_base = base / m.group(2), base
        else:  # \import{dir}{file} or \subimport{dir}{file}: the file's inclusions follow dir
            kind, a, b = m.group(3), m.group(4), m.group(5)
            new_base = (base if kind == "subimport" else root) / a
            target = new_base / b
        cands = [target] if target.suffix else [target.with_suffix(".tex"), target]
        for c in cands:
            if c.is_file():
                return flatten_tex(c, depth + 1, warnings, root, new_base, only)[0]
        warnings.append(f"not found, left as is: {m.group(0)}")
        return m.group(0)

    return unmask_literal(_INPUT.sub(resolve, masked), literal), warnings


_FLAGS = [
    ("self-reference", re.compile(
        r"\b(?:our|my)\s+(?:own\s+)?(?:prior|previous|earlier|recent|past|companion)\s+"
        r"(?:work|paper|papers|study|studies|results|findings|analysis)\b"
        r"|\bwe\s+(?:have\s+)?(?:previously|earlier|recently)\s+\w+"
        r"|\bin\s+our\s+(?:prior|previous|earlier)\b|\bour\s+(?:group|lab|team)\b", re.I)),
    ("funding", re.compile(r"\b(?:grant|award)\s+(?:no\.?|number|#)|\bfunded by\b|\bsupported (?:in part )?by\b", re.I)),
    ("url", re.compile(r"https?://\S+|\\url\{[^}]*\}|\\href\{[^}]*\}")),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("revision marker", re.compile(
        r"\b(?:revised version|this revision|rewritten|previous draft|earlier draft|AUTHOR QUESTION)\b", re.I)),
]


def flag_lines(text):
    hits = []
    for no, line in enumerate(text.split("\n"), 1):
        for label, pat in _FLAGS:
            if pat.search(line):
                hits.append((label, no, line.strip()[:160]))
    return hits


# --------------------------------------------------------------------------
# prepare


def _load_version(paths):
    paths = [Path(p) for p in paths]
    for p in paths:
        if not p.is_file():
            sys.exit(f"no such file: {p}")
    suffixes = {p.suffix.lower() for p in paths}
    if suffixes == {".pdf"}:
        if len(paths) != 1:
            sys.exit("give one PDF per version")
        return "pdf", paths[0].read_bytes(), {}, []
    if not suffixes <= TEXT_SUFFIXES:
        sys.exit(f"unsupported input type(s): {sorted(suffixes)}; use .tex, .md, .txt, or one .pdf")
    if suffixes == {".tex"}:
        chunks, warnings, removed, log = [], [], {}, []
        for p in paths:
            flat, warnings = flatten_tex(p, warnings=warnings)
            chunks.append(flat)
        text, removed = anonymize_tex("\n\n".join(chunks), log)
        warnings.extend(describe_removal(s) for s in log)
        return "tex", text, removed, warnings
    text, removed = anonymize_plain("\n\n".join(p.read_text() for p in paths))
    return "text", text, removed, []


def cmd_prepare(args):
    out = Path(args.out)
    if out.exists() and any(out.iterdir()) and not args.force:
        sys.exit(f"{out} is not empty; choose a new directory or pass --force")
    out.mkdir(parents=True, exist_ok=True)
    loaded = {role: _load_version(paths) for role, paths in
              (("original", args.original), ("rewrite", args.rewrite))}
    kinds = {v[0] for v in loaded.values()}
    if len(kinds) != 1:
        sys.exit("both versions must be in the same form (both LaTeX, both text, or both PDF)")
    kind = kinds.pop()
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**31)
    roles = ["original", "rewrite"]
    random.Random(seed).shuffle(roles)
    ext = {"tex": ".tex", "text": ".txt", "pdf": ".pdf"}[kind]
    papers, report = {}, []
    for i, role in enumerate(roles, 1):
        pid = f"paper-{i}"
        _, content, removed, warnings = loaded[role]
        fname = pid + ext
        if kind == "pdf":
            (out / fname).write_bytes(content)
        else:
            (out / fname).write_text(content)
        papers[pid] = {"role": role, "file": fname,
                       "sha256": sha(content), "sources": [str(Path(p).resolve()) for p in
                                                            (args.original if role == "original" else args.rewrite)]}
        report.append(f"== {fname} ==")
        if kind == "pdf":
            report.append("PDF input: anonymize it yourself before sending (compile in the venue's "
                          "anonymous review mode, and check the PDF metadata).")
        else:
            report.append("Removed: " + (", ".join(f"{k} x{v}" for k, v in sorted(removed.items())) or "nothing"))
            for w in warnings:
                report.append("Warning: " + w)
            hits = flag_lines(content)
            report.append(f"Lines to review by hand ({len(hits)}):")
            report.extend(f"  {fname}:{no} [{label}] {line}" for label, no, line in hits)
        report.append("")
    prompt = fill_prompt(load_prompt_template(), args.venue, args.audience)
    (out / "prompt.txt").write_text(prompt)
    report.insert(0, "Anonymization report. The removals below are mechanical; self-references in prose, "
                     "acknowledgment text outside the usual commands, and identifying figures are not. "
                     "Read both files before sending.\n")
    (out / "anonymization-report.txt").write_text("\n".join(report) + "\n")
    manifest = {
        "prepared": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "kind": kind, "venue": args.venue, "audience": args.audience, "seed": seed,
        "prompt_sha256": sha(prompt), "papers": papers,
        "note": "The role of each paper is recorded here for scoring only; judges never see this file.",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Package written to {out}/ ({kind}).")
    print(f"Review {out}/anonymization-report.txt and both {ext} files before running the council.")


# --------------------------------------------------------------------------
# Providers


def provider_key(provider, overrides):
    names = [overrides[provider]] if provider in overrides else KEY_ENVS[provider]
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    sys.exit(f"no API key for {provider}: set {' or '.join(names)}")


def _dump(obj):
    if obj is None:
        return None
    for attr in ("to_dict", "model_dump"):
        f = getattr(obj, attr, None)
        if callable(f):
            try:
                return f()
            except Exception:
                pass
    return str(obj)


def _labels(order):
    return ("paper-1", "paper-2") if order == "12" else ("paper-2", "paper-1")


def call_anthropic(model, key, kind, docs, prompt, effort):
    import anthropic
    client = anthropic.Anthropic(api_key=key, max_retries=4, timeout=1800.0)
    content = []
    for label, data in docs:
        if kind == "pdf":
            content.append({"type": "text", "text": f"Version {label}:"})
            content.append({"type": "document", "title": f"Version {label}", "source": {
                "type": "base64", "media_type": "application/pdf",
                "data": base64.b64encode(data).decode()}})
        else:
            content.append({"type": "text", "text": f"=== Version {label} ===\n{data}\n=== End of Version {label} ==="})
    content.append({"type": "text", "text": prompt})
    kwargs = {"model": model, "max_tokens": 32000, "messages": [{"role": "user", "content": content}]}
    if effort:
        kwargs["output_config"] = {"effort": effort}
    with client.messages.stream(**kwargs) as stream:
        msg = stream.get_final_message()
    text = "".join(b.text for b in msg.content if b.type == "text")
    return {"text": text, "model_reported": msg.model, "stop_reason": msg.stop_reason,
            "stop_details": _dump(msg.stop_details), "usage": _dump(msg.usage),
            "request_id": getattr(msg, "_request_id", None)}


def call_openai(model, key, kind, docs, prompt, effort):
    import openai
    client = openai.OpenAI(api_key=key, max_retries=4, timeout=1800.0)
    content = []
    for label, data in docs:
        if kind == "pdf":
            content.append({"type": "input_text", "text": f"Version {label}:"})
            content.append({"type": "input_file", "filename": f"version-{label}.pdf",
                            "file_data": "data:application/pdf;base64," + base64.b64encode(data).decode()})
        else:
            content.append({"type": "input_text",
                            "text": f"=== Version {label} ===\n{data}\n=== End of Version {label} ==="})
    content.append({"type": "input_text", "text": prompt})
    kwargs = {"model": model, "input": [{"role": "user", "content": content}]}
    if effort:
        kwargs["reasoning"] = {"effort": effort}
    resp = client.responses.create(**kwargs)
    return {"text": resp.output_text or "", "model_reported": resp.model, "stop_reason": resp.status,
            "usage": _dump(resp.usage), "request_id": getattr(resp, "_request_id", None)}


def call_gemini(model, key, kind, docs, prompt, effort):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=1_800_000, retry_options=types.HttpRetryOptions(attempts=5)))
    parts = []
    for label, data in docs:
        if kind == "pdf":
            parts.append(f"Version {label}:")
            parts.append(types.Part.from_bytes(data=data, mime_type="application/pdf"))
        else:
            parts.append(f"=== Version {label} ===\n{data}\n=== End of Version {label} ===")
    parts.append(prompt)
    config = {"response_mime_type": "application/json"}
    if effort:
        config["thinking_config"] = {"thinking_level": effort}
    resp = client.models.generate_content(model=model, contents=parts,
                                          config=types.GenerateContentConfig(**config))
    finish = resp.candidates[0].finish_reason if resp.candidates else None
    return {"text": resp.text or "", "model_reported": resp.model_version,
            "stop_reason": str(finish) if finish is not None else _dump(resp.prompt_feedback),
            "usage": _dump(resp.usage_metadata), "request_id": getattr(resp, "response_id", None)}


CALLERS = {"anthropic": call_anthropic, "openai": call_openai, "gemini": call_gemini}


# --------------------------------------------------------------------------
# Replies


def extract_json(text):
    """The first JSON object in a reply, tolerating code fences and surrounding prose."""
    text = (text or "").strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except ValueError:
        pass
    dec = json.JSONDecoder()
    for i, c in enumerate(text):
        if c == "{":
            try:
                obj, _ = dec.raw_decode(text, i)
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj
    return None


def validate(obj):
    """Normalize a judge reply; return (reply, None) or (None, reason)."""
    if not isinstance(obj, dict):
        return None, "no JSON object"
    r = str(obj.get("readability", "")).strip().strip(".").lower()
    if r not in ("a", "b", "tie"):
        return None, f"readability is {obj.get('readability')!r}"
    out = {"readability": r.upper() if r != "tie" else "tie",
           "readability_reason": str(obj.get("readability_reason", ""))}
    acc = obj.get("acceptance")
    if not isinstance(acc, dict):
        return None, "acceptance missing"
    out["acceptance"] = {}
    for k in ("A", "B"):
        try:
            v = float(acc.get(k))
        except (TypeError, ValueError):
            return None, f"acceptance.{k} is {acc.get(k)!r}"
        if not 0 <= v <= 100:
            return None, f"acceptance.{k} = {v} outside 0-100"
        out["acceptance"][k] = v
    obj_ = obj.get("objections")
    if not isinstance(obj_, dict) or not all(isinstance(obj_.get(k), list) for k in ("A", "B")):
        return None, "objections must hold lists for A and B"
    out["objections"] = {k: [str(x) for x in obj_[k]] for k in ("A", "B")}
    # The prompt asks for [] when the judge found no gaps; a missing field is an unanswered
    # part of the comparison, not a clean result.
    if "rigor_gaps" not in obj:
        return None, "rigor_gaps missing"
    gaps = obj["rigor_gaps"]
    if not isinstance(gaps, list):
        return None, "rigor_gaps is not a list"
    out["rigor_gaps"] = []
    for g in gaps:
        if not isinstance(g, dict) or str(g.get("weaker", "")).strip().upper() not in ("A", "B"):
            return None, "a rigor gap lacks weaker: A or B"
        out["rigor_gaps"].append({"item": str(g.get("item", "")),
                                  "weaker": str(g["weaker"]).strip().upper(),
                                  "quote_A": str(g.get("quote_A", "")),
                                  "quote_B": str(g.get("quote_B", ""))})
    return out, None


def parse_judge(spec):
    if ":" not in spec:
        sys.exit(f"--judge takes provider:model, got {spec!r}")
    provider, model = spec.split(":", 1)
    provider = provider.strip().lower()
    if provider not in PROVIDERS:
        sys.exit(f"unknown provider {provider!r}; use one of {', '.join(PROVIDERS)}")
    return provider, model.strip()


def check_panel(judges, host):
    """Enforce the self-model-bias control: two host-family judges and at least one other family."""
    if host != "none":
        host_models = {m for p, m in judges if p == host}
        if len(host_models) < 2:
            sys.exit(f"the host family ({host}) needs at least two judges, the model that wrote the rewrite "
                     "and a sibling, to control for self-model bias (references/teaching-rewrite.md, Step 6)")
    others = {p for p, _ in judges if p != host}
    if not others:
        sys.exit("the panel has no judge outside the host family, so there is no cross-family verdict")


def _reply_path(out, provider, model, order):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", model)
    return out / "replies" / f"{provider}__{safe}__order-{order}.json"


def run_job(out, manifest, prompt, kind, papers, provider, model, order, key, effort, attempts, caller=None):
    caller = caller or CALLERS[provider]
    a, b = _labels(order)
    docs = [("A", papers[a]), ("B", papers[b])]
    record = {"provider": provider, "model": model, "order": order, "A": a, "B": b,
              "prompt_sha256": manifest["prompt_sha256"],
              "papers_sha256": {p: manifest["papers"][p]["sha256"] for p in ("paper-1", "paper-2")},
              "effort": effort, "tries": []}
    for n in range(1, attempts + 1):
        started = time.time()
        try:
            res = caller(model, key, kind, docs, prompt, effort)
        except Exception as e:  # noqa: BLE001  any provider error is recorded, not raised
            record["tries"].append({"error": f"{type(e).__name__}: {e}"[:2000],
                                    "seconds": round(time.time() - started, 1)})
            status = getattr(e, "status_code", None) or getattr(e, "code", None)
            if status in (400, 401, 403, 404):
                break  # not retryable: wrong model name, bad key, rejected parameter
            continue
        parsed, why = validate(extract_json(res["text"]))
        res["seconds"] = round(time.time() - started, 1)
        res["timestamp"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        res["invalid_reason"] = why
        record["tries"].append(res)
        if parsed:
            record.update(valid=True, reply=parsed, model_reported=res.get("model_reported"))
            break
    record.setdefault("valid", False)
    path = _reply_path(out, provider, model, order)
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2) + "\n")
    tmp.replace(path)
    return record


def _load_package(out):
    out = Path(out)
    mpath = out / "manifest.json"
    if not mpath.is_file():
        sys.exit(f"{out} has no manifest.json; run `council.py prepare` first")
    manifest = json.loads(mpath.read_text())
    prompt = (out / "prompt.txt").read_text()
    if sha(prompt) != manifest["prompt_sha256"]:
        manifest["prompt_sha256"] = sha(prompt)  # the author edited the prompt: replies must match the new one
    kind = manifest["kind"]
    papers = {}
    for pid, info in manifest["papers"].items():
        f = out / info["file"]
        papers[pid] = f.read_bytes() if kind == "pdf" else f.read_text()
        if sha(papers[pid]) != info["sha256"]:
            info["sha256"] = sha(papers[pid])  # edited during review; replies are keyed to the new text
    return out, manifest, prompt, kind, papers


def _reusable(path, manifest, effort):
    """A saved reply is reused only for the same prompt, papers, and requested effort."""
    if not path.is_file():
        return False
    try:
        rec = json.loads(path.read_text())
    except ValueError:
        return False
    return (rec.get("valid") and rec.get("prompt_sha256") == manifest["prompt_sha256"]
            and rec.get("papers_sha256") == {p: manifest["papers"][p]["sha256"] for p in ("paper-1", "paper-2")}
            and rec.get("effort") == effort)


def parse_kv(items, what):
    out = {}
    for it in items or []:
        if "=" not in it:
            sys.exit(f"{what} takes provider=value, got {it!r}")
        k, v = it.split("=", 1)
        k = k.strip().lower()
        if k not in PROVIDERS:
            sys.exit(f"unknown provider {k!r} in {what}")
        out[k] = v.strip()
    return out


def cmd_run(args, caller=None):
    out, manifest, prompt, kind, papers = _load_package(args.dir)
    judges = list(dict.fromkeys(parse_judge(j) for j in args.judge))
    check_panel(judges, args.host)
    key_over = parse_kv(args.key_env, "--key-env")
    effort = dict(DEFAULT_EFFORT)
    effort.update(parse_kv(args.effort, "--effort"))
    effort = {p: (None if v.lower() == "none" else v) for p, v in effort.items()}
    (out / "council-run.json").write_text(json.dumps(
        {"host": args.host, "judges": [f"{p}:{m}" for p, m in judges]}, indent=2) + "\n")
    jobs = [(p, m, o) for p, m in judges for o in ORDERS]
    todo = [j for j in jobs if not _reusable(_reply_path(out, *j), manifest, effort[j[0]])]
    if todo:
        providers = sorted({p for p, _, _ in todo})
        keys = {p: provider_key(p, key_over) for p in providers} if caller is None else {p: "" for p in providers}
        size = sum(len(v) for v in papers.values())
        print(f"About to send the anonymized package in {out}/ ({kind}, {size:,} "
              f"{'bytes' if kind == 'pdf' else 'characters'} for the two versions) to:")
        for p in providers:
            models = sorted({m for q, m, _ in todo if q == p})
            tag = " (host family)" if p == args.host else ""
            print(f"  {p}{tag}: {', '.join(models)}")
        if kind != "pdf":
            print(f"{len(todo)} requests, roughly {len(todo) * size // 4:,} input tokens in total.")
        else:
            print(f"{len(todo)} requests.")
        if not args.yes:
            if not sys.stdin.isatty():
                sys.exit("not sending: pass --yes once the author has reviewed the package and agreed "
                         "to send it to these providers")
            if input("Send? [y/N] ").strip().lower() not in ("y", "yes"):
                sys.exit("not sent")
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(run_job, out, manifest, prompt, kind, papers, p, m, o, keys[p],
                                effort[p], args.attempts, caller): (p, m, o) for p, m, o in todo}
            for f in concurrent.futures.as_completed(futs):
                p, m, o = futs[f]
                rec = f.result()
                last = rec["tries"][-1] if rec["tries"] else {}
                status = "ok" if rec["valid"] else ("error: " + (last.get("error") or last.get("invalid_reason") or "?"))
                print(f"  {p}:{m} order {o}: {status[:200]}")
    else:
        print("All replies already saved; scoring.")
    report = score(out, manifest, judges, args.host)
    print(report["summary_text"])
    return report


# --------------------------------------------------------------------------
# Scoring


def _role(manifest, paper_id):
    return manifest["papers"][paper_id]["role"]


def judge_result(manifest, recs):
    """Combine one judge's two rounds. recs maps order -> record (or None)."""
    res = {"rounds": {}, "readability": "incomplete", "acceptance": {}, "objections": [], "rigor_gaps": []}
    picks = {}
    for order in ORDERS:
        rec = recs.get(order)
        if not rec or not rec.get("valid"):
            res["rounds"][order] = "no valid reply"
            continue
        rep = rec["reply"]
        slot = {"A": rec["A"], "B": rec["B"]}
        pick = rep["readability"]
        picks[order] = "tie" if pick == "tie" else _role(manifest, slot[pick])
        res["rounds"][order] = f"Version {pick}" + ("" if pick == "tie" else f" = {picks[order]}")
        for k in ("A", "B"):
            role = _role(manifest, slot[k])
            res["acceptance"].setdefault(role, []).append(rep["acceptance"][k])
            res["objections"].extend({"against": role, "order": order, "text": t} for t in rep["objections"][k])
        for g in rep["rigor_gaps"]:
            res["rigor_gaps"].append({
                "order": order, "weaker": _role(manifest, slot[g["weaker"]]), "item": g["item"],
                "quote_" + _role(manifest, slot["A"]): g["quote_A"],
                "quote_" + _role(manifest, slot["B"]): g["quote_B"]})
    if len(picks) == 2:
        p1, p2 = picks["12"], picks["21"]
        if p1 == p2:
            res["readability"] = p1
        elif "tie" in (p1, p2):
            res["readability"] = "tie"
        else:
            res["readability"] = "position"  # the same slot won both rounds: a tie by the swap rule
    acc = res["acceptance"]
    if len(acc.get("original", [])) == 2 and len(acc.get("rewrite", [])) == 2:
        mo, mr = sum(acc["original"]) / 2, sum(acc["rewrite"]) / 2
        spread = (abs(acc["original"][0] - acc["original"][1]) + abs(acc["rewrite"][0] - acc["rewrite"][1])) / 2
        res["acceptance_summary"] = {"original": mo, "rewrite": mr, "delta": mr - mo, "spread": spread}
    return res


def _family_verdict(verdicts):
    """Majority over one family's models, counting position and incomplete as no preference."""
    counted = [v for v in verdicts if v in ("original", "rewrite")]
    if not counted:
        return "tie" if any(v in ("tie", "position") for v in verdicts) else "incomplete"
    o, r = counted.count("original"), counted.count("rewrite")
    return "rewrite" if r > o else "original" if o > r else "split"


def score(out, manifest, judges=None, host=None):
    out = Path(out)
    recs = {}
    for path in sorted((out / "replies").glob("*.json")) if (out / "replies").is_dir() else []:
        rec = json.loads(path.read_text())
        if (rec.get("prompt_sha256") != manifest["prompt_sha256"] or rec.get("papers_sha256")
                != {p: manifest["papers"][p]["sha256"] for p in ("paper-1", "paper-2")}):
            continue  # a reply to an earlier prompt or package
        recs.setdefault((rec["provider"], rec["model"]), {})[rec["order"]] = rec
    if judges is None:
        judges = sorted(recs)
    if host is None:
        host = manifest.get("host", "none")
    manifest["host"] = host
    per = {}
    for p, m in judges:
        mine = recs.get((p, m), {}).values()
        per[f"{p}:{m}"] = dict(judge_result(manifest, recs.get((p, m), {})), provider=p, model=m,
                               model_reported=sorted({r.get("model_reported") for r in mine if r.get("model_reported")}),
                               effort=sorted({str(r.get("effort") or "default") for r in mine}))
    fams = {}
    for jid, r in per.items():
        fams.setdefault(r["provider"], []).append(r["readability"])
    fam_verdict = {p: _family_verdict(v) for p, v in fams.items()}
    non_host = {p: v for p, v in fam_verdict.items() if p != host}
    deltas = [r["acceptance_summary"] for r in per.values()
              if r["provider"] != host and "acceptance_summary" in r]
    mean_delta = sum(d["delta"] for d in deltas) / len(deltas) if deltas else None
    mean_spread = sum(d["spread"] for d in deltas) / len(deltas) if deltas else None
    gaps = [dict(g, judge=jid) for jid, r in per.items() for g in r["rigor_gaps"]]
    # The council counts only when every judge on the panel answered in both rounds:
    # a failed judge silently removes the host-family comparison or a whole family.
    incomplete = [jid for jid, r in per.items() if r["readability"] == "incomplete"]
    reasons = []
    if incomplete:
        reasons.append(f"{len(incomplete)} judge(s) lack a valid reply in both rounds ({', '.join(incomplete)}); "
                       "rerun `council.py run` to retry them")
    if any(v == "original" for v in non_host.values()):
        reasons.append("a family outside the host prefers the original's readability")
    if non_host and not any(v == "rewrite" for v in non_host.values()):
        reasons.append("no family outside the host prefers the rewrite's readability")
    if mean_delta is not None and mean_delta < 0 and -mean_delta > mean_spread:
        reasons.append(f"acceptance falls by {-mean_delta:.1f} points, more than the round-to-round spread "
                       f"of {mean_spread:.1f}")
    if mean_delta is None:
        reasons.append("no judge outside the host gave valid acceptance estimates in both rounds")
    host_fav = fam_verdict.get(host) == "rewrite"
    if host != "none" and host_fav and not any(v == "rewrite" for v in non_host.values()):
        reasons.append("only the host family prefers the rewrite: possible self-model bias")
    against_rewrite = sum(1 for g in gaps if g["weaker"] == "rewrite")
    if against_rewrite:
        reasons.append(f"{against_rewrite} rigor gap(s) quoted against the rewrite; verify each against the inventory")
    summary = {
        "families": fam_verdict, "host": host,
        "non_host_readability": non_host,
        "acceptance_delta_mean": mean_delta, "acceptance_spread_mean": mean_spread,
        "rigor_gaps_against_rewrite": against_rewrite,
        "rigor_gaps_against_original": sum(1 for g in gaps if g["weaker"] == "original"),
        "incomplete_judges": incomplete,
        "signal": "INCOMPLETE" if incomplete else "OK" if not reasons else "CHECK", "reasons": reasons,
    }
    report = {"package": str(out), "venue": manifest["venue"], "audience": manifest["audience"],
              "prepared": manifest["prepared"], "kind": manifest["kind"],
              "scored": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "summary": summary, "judges": per, "rigor_gaps": gaps}
    md = render_markdown(report)
    (out / "council-report.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "council-report.md").write_text(md)
    report["summary_text"] = md.split("\n## Judges")[0] + f"\nFull report: {out}/council-report.md\n"
    return report


def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def _fmt(x):
    return "n/a" if x is None else f"{x:+.1f}" if isinstance(x, float) else str(x)


def render_markdown(rep):
    s = rep["summary"]
    host = s["host"]
    lines = [f"# Council report", "",
             f"Package `{rep['package']}` ({rep['kind']}), prepared {rep['prepared']}, scored {rep['scored']}.",
             f"Venue: {rep['venue']}. Audience: {rep['audience']}.",
             (f"Host family: {host} (reported separately)." if host != "none"
              else "Host family: none (no model on the panel wrote the rewrite)."), "",
             "## Signal", ""]
    nh = s["non_host_readability"]
    lines.append("- Readability, families outside the host: "
                 + (", ".join(f"{p}: {v}" for p, v in sorted(nh.items())) or "none"))
    if host != "none":
        lines.append(f"- Readability, host family ({host}): {s['families'].get(host, 'no judges')}")
    spread = s["acceptance_spread_mean"]
    lines.append(f"- Acceptance, judges outside the host: rewrite minus original = "
                 f"{_fmt(s['acceptance_delta_mean'])} points (mean), round-to-round spread "
                 + ("n/a." if spread is None else f"{spread:.1f}."))
    lines.append(f"- Rigor gaps quoted: {s['rigor_gaps_against_rewrite']} against the rewrite, "
                 f"{s['rigor_gaps_against_original']} against the original. Each is a candidate; "
                 "verify it against the inventory before acting on it.")
    lines.append(f"- Council signal: **{s['signal']}**" + ("" if not s["reasons"] else ": " + "; ".join(s["reasons"]) + "."))
    lines += ["", "A readability preference counts only if it survives the order swap; `position` means the "
              "same slot won both rounds, which the swap rule scores as a tie.", "",
              "## Judges", "",
              "| Judge | Model reported | Effort | Readability | Order 1 (paper-1 as A) | Order 2 (paper-2 as A) "
              "| Acceptance original | Acceptance rewrite | Delta | Spread |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for jid, r in rep["judges"].items():
        a = r.get("acceptance_summary")
        tag = " (host)" if r["provider"] == host else ""
        lines.append("| " + " | ".join(_cell(x) for x in [
            jid + tag, ", ".join(r["model_reported"]) or "n/a", ", ".join(r.get("effort", [])) or "n/a",
            r["readability"],
            r["rounds"].get("12", "n/a"), r["rounds"].get("21", "n/a"),
            "n/a" if not a else f"{a['original']:.1f}", "n/a" if not a else f"{a['rewrite']:.1f}",
            "n/a" if not a else f"{a['delta']:+.1f}", "n/a" if not a else f"{a['spread']:.1f}"]) + " |")
    for role in ("rewrite", "original"):
        lines += ["", f"## Objections to the {role}", ""]
        items = [(jid, o) for jid, r in rep["judges"].items() for o in r["objections"] if o["against"] == role]
        lines += [f"- [{jid}, order {o['order']}] {o['text']}" for jid, o in items] or ["None."]
    lines += ["", "## Rigor gaps (candidates)", ""]
    if rep["rigor_gaps"]:
        lines += ["| Judge | Order | Weaker | Item | Original says | Rewrite says |", "|---|---|---|---|---|---|"]
        for g in rep["rigor_gaps"]:
            lines.append("| " + " | ".join(_cell(x) for x in [
                g["judge"], g["order"], g["weaker"], g["item"], g.get("quote_original", ""),
                g.get("quote_rewrite", "")]) + " |")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def cmd_score(args):
    out, manifest, _, _, _ = _load_package(args.dir)
    last = out / "council-run.json"
    saved = json.loads(last.read_text()) if last.is_file() else {}
    specs = args.judge or saved.get("judges")
    judges = list(dict.fromkeys(parse_judge(j) for j in specs)) if specs else None
    host = args.host or saved.get("host")
    if host is None:
        sys.exit("no saved run in this package: pass --host (and --judge) to score")
    rep = score(out, manifest, judges, host)
    print(rep["summary_text"])


# --------------------------------------------------------------------------
# models


_OPENAI_SKIP = re.compile(r"embed|whisper|tts|dall-e|image|audio|realtime|transcribe|moderation|search|"
                          r"babbage|davinci|computer-use|codex", re.I)


def cmd_models(args):
    key_over = parse_kv(args.key_env, "--key-env")
    providers = [args.provider] if args.provider else [p for p in PROVIDERS
                                                       if any(os.environ.get(n) for n in
                                                              ([key_over[p]] if p in key_over else KEY_ENVS[p]))]
    if not providers:
        sys.exit("no provider keys found in the environment")
    for p in providers:
        key = provider_key(p, key_over)
        print(f"== {p} ==")
        try:
            if p == "anthropic":
                import anthropic
                rows = [(m.id, getattr(m, "display_name", ""), str(getattr(m, "created_at", "")))
                        for m in anthropic.Anthropic(api_key=key).models.list()]
            elif p == "openai":
                import openai
                ms = sorted(openai.OpenAI(api_key=key).models.list(), key=lambda m: m.created, reverse=True)
                rows = [(m.id, "", datetime.datetime.fromtimestamp(m.created, datetime.timezone.utc).date().isoformat())
                        for m in ms if args.all or not _OPENAI_SKIP.search(m.id)]
            else:
                from google import genai
                client = genai.Client(api_key=key)  # keep a reference: the pager closes with the client
                rows = [(m.name.removeprefix("models/"), m.display_name or "", "")
                        for m in client.models.list()
                        if args.all or ("generateContent" in (m.supported_actions or [])
                                        and not re.search(r"embed|aqa|imagen|veo|tts|image|audio|live", m.name))]
        except Exception as e:  # noqa: BLE001
            print(f"  could not list models: {type(e).__name__}: {e}")
            continue
        for row in rows[:args.limit]:
            print("  " + "  ".join(x for x in row if x))
    print("\nPick the latest flagship of each provider, and for the host family the writing model plus a "
          "sibling. Record the exact IDs; the report also records the model each reply says served it.")


# --------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prepare", help="anonymize both versions and write the package (no network)")
    p.add_argument("--original", nargs="+", required=True, help="original root file, section files, or one PDF")
    p.add_argument("--rewrite", nargs="+", required=True, help="rewritten root file, section files, or one PDF")
    p.add_argument("--venue", required=True, help="target venue, as the judges should see it")
    p.add_argument("--audience", default=DEFAULT_AUDIENCE)
    p.add_argument("--out", required=True, help="new directory for the package")
    p.add_argument("--seed", type=int, help="seed for the paper-1/paper-2 assignment (random by default)")
    p.add_argument("--force", action="store_true", help="write into a non-empty directory")

    p = sub.add_parser("models", help="list the models each provider offers")
    p.add_argument("--provider", choices=PROVIDERS)
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--all", action="store_true", help="do not filter out non-text models")
    p.add_argument("--key-env", action="append", metavar="PROVIDER=NAME")

    p = sub.add_parser("run", help="send the package to the judges and score the replies")
    p.add_argument("dir")
    p.add_argument("--judge", action="append", required=True, metavar="PROVIDER:MODEL")
    p.add_argument("--host", required=True, choices=PROVIDERS + ("none",),
                   help="family of the model that wrote the rewrite ('none' if a person wrote it)")
    p.add_argument("--effort", action="append", metavar="PROVIDER=LEVEL",
                   help="reasoning effort per provider, or 'none' for the provider default "
                        f"(defaults: {', '.join(f'{k}={v}' for k, v in DEFAULT_EFFORT.items())})")
    p.add_argument("--attempts", type=int, default=3, help="tries per request for a valid JSON reply")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--key-env", action="append", metavar="PROVIDER=NAME")
    p.add_argument("--yes", action="store_true", help="send without asking (the author has agreed)")

    p = sub.add_parser("score", help="score the saved replies again (no network)")
    p.add_argument("dir")
    p.add_argument("--judge", action="append", metavar="PROVIDER:MODEL")
    p.add_argument("--host", choices=PROVIDERS + ("none",))

    args = ap.parse_args(argv)
    {"prepare": cmd_prepare, "models": cmd_models, "run": cmd_run, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
