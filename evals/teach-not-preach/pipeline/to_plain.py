"""Convert flattened LaTeX to plain text (abstract + body) for Pangram and judges.
Usage: python to_plain.py in.tex out.txt
Exits with an error, writing nothing, if pandoc cannot parse the paper: a partial
conversion (for example only the abstract) must never reach the judges."""
import re, sys, subprocess, pathlib
t = pathlib.Path(sys.argv[1]).read_text()


def pl(s):
    r = subprocess.run(['pandoc', '-f', 'latex', '-t', 'plain', '--wrap=none'], input=s, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"to_plain: pandoc failed on {sys.argv[1]}: {r.stderr.strip()[:500]}\n"
                 "Repair the LaTeX (or write the plain text by hand) before judging.")
    return r.stdout


m = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', t, re.S)
body = pl(t)
if m and not body.lstrip().startswith('Abstract'):
    body = 'Abstract\n\n' + pl(m.group(1)).strip() + '\n\n' + body
pathlib.Path(sys.argv[2]).write_text(body)
print(sys.argv[2], len(body.split()))
