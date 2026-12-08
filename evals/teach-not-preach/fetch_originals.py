"""Download the arXiv source of each paper in papers.json, flatten it, and check it
against the hash of the file the recorded results were produced from.

The paper texts are not in this repository: every paper in the set is under arXiv's
non-exclusive distribution license, which does not allow redistribution. This script
rebuilds them locally.

Usage (from this folder):
    python3 fetch_originals.py [--work work] [--plain] [--passages] [paper keys...]

Writes:
    <work>/src/<key>/                  unpacked arXiv source (pipeline/run_paper.sh compiles here)
    <work>/flat/<key>_original.tex     flattened LaTeX, the rewriter's input
    <work>/plain/<key>_original.txt    plain text via pandoc (with --plain), the judges' input
    <work>/passages/<pair id>.txt      original-side passages of the human study (with --passages)

Plain text depends on the pandoc version, so --plain output may differ slightly from
the text the judges saw; the flattened LaTeX is checked exactly.
"""
import argparse, gzip, hashlib, io, json, pathlib, re, subprocess, sys, tarfile, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
RESULTS = HERE.parent / "results" / "teach-not-preach"


def flatten(d, name, keep, depth=0):
    """Inline \\input and \\include recursively and drop comment-only lines.
    Same logic as pipeline/flatten.py, plus `keep`: inputs left as they are."""
    p = d / name
    if not p.exists() and (d / (name + ".tex")).exists():
        p = d / (name + ".tex")
    if not p.exists() or depth > 5:
        return None
    t = p.read_text(errors="ignore")
    t = re.sub(r"(?m)^\s*%.*\n", "", t)

    def rep(m):
        target = (m.group(2) or m.group(3)).strip()
        if target in keep:
            return m.group(0)
        sub = flatten(d, target, keep, depth + 1)
        return sub if sub is not None else m.group(0)

    return re.sub(r"\\(input|include)(?:\{([^}]+)\}|[ \t]+([A-Za-z0-9_\-./]+))", rep, t)


def download(arxiv_id, version, dest):
    url = f"https://arxiv.org/e-print/{arxiv_id}v{version}"
    req = urllib.request.Request(url, headers={"User-Agent": "blue-pencil-evals/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    dest.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as tf:
            for m in tf.getmembers():
                # refuse absolute paths and parent-directory escapes
                if m.name.startswith("/") or ".." in pathlib.PurePosixPath(m.name).parts:
                    continue
                if m.isfile() or m.isdir():
                    tf.extract(m, dest)
    except tarfile.ReadError:
        (dest / "main.tex").write_bytes(gzip.decompress(data))


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def study_text(s):
    """The human-study passages show pandoc's bracketed cross-references, such as
    [eq:graph-reg], as (\u2026)."""
    return re.sub(r"\[[A-Za-z]+:[^\]]*\]", "(\u2026)", norm(s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--plain", action="store_true", help="also write plain text with pandoc")
    ap.add_argument("--passages", action="store_true", help="also cut the human-study passages (implies --plain)")
    ap.add_argument("keys", nargs="*")
    a = ap.parse_args()
    work = pathlib.Path(a.work)
    papers = json.loads((HERE / "papers.json").read_text())["papers"]
    if a.keys:
        papers = [p for p in papers if p["key"] in a.keys]
    bad = 0
    for p in papers:
        src = work / "src" / p["key"]
        if not (src / p["main_tex"]).exists():
            print(f"{p['key']}: downloading arXiv:{p['arxiv_id']}v{p['version']}")
            download(p["arxiv_id"], p["version"], src)
            time.sleep(3)  # be polite to arXiv
        flat = flatten(src, p["main_tex"], set(p["keep_inputs"]))
        out = work / "flat" / f"{p['key']}_original.tex"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(flat)
        ok = hashlib.sha256(out.read_bytes()).hexdigest() == p["flattened_sha256"]
        bad += not ok
        print(f"{p['key']}: {'hash OK' if ok else 'HASH MISMATCH'}  {out}")
        if a.plain or a.passages:
            txt = work / "plain" / f"{p['key']}_original.txt"
            txt.parent.mkdir(parents=True, exist_ok=True)
            r = subprocess.run([sys.executable, str(HERE / "pipeline" / "to_plain.py"), str(out), str(txt)])
            if r.returncode != 0:
                print(f"{p['key']}: no plain text (pandoc failed; see README)")
    if a.passages:
        pairs = json.loads((RESULTS / "human" / "pairs.json").read_text())
        for pr in pairs:
            txt = work / "plain" / f"{pr['paper']}_original.txt"
            if not txt.exists():
                continue
            t = study_text(txt.read_text())
            s = t.find(norm(pr["original_start"]))
            e = t.find(norm(pr["original_end"]), s) if s >= 0 else -1
            dest = work / "passages" / f"{pr['id']}.txt"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if s < 0 or e < 0:
                print(f"{pr['id']}: passage anchors not found (pandoc output differs; see README)")
                continue
            passage = t[s:e + len(norm(pr["original_end"]))]
            dest.write_text(passage)
            same = hashlib.sha256(passage.encode()).hexdigest() == pr["original_sha256"]
            print(f"{pr['id']}: {'identical to study text' if same else 'differs slightly from study text'}  {dest}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
