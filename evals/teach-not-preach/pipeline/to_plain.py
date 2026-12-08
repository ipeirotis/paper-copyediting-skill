"""Convert flattened LaTeX to plain text (abstract + body) for Pangram and judges.
Usage: python to_plain.py in.tex out.txt"""
import re, sys, subprocess, pathlib
t = pathlib.Path(sys.argv[1]).read_text()
pl = lambda s: subprocess.run(['pandoc', '-f', 'latex', '-t', 'plain', '--wrap=none'], input=s, capture_output=True, text=True).stdout
m = re.search(r'\\begin\{abstract\}(.*?)\\end\{abstract\}', t, re.S)
body = pl(t)
if m and not body.lstrip().startswith('Abstract'):
    body = 'Abstract\n\n' + pl(m.group(1)).strip() + '\n\n' + body
pathlib.Path(sys.argv[2]).write_text(body)
print(sys.argv[2], len(body.split()))
