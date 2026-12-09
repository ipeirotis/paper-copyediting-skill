"""Prolific launcher for the teach-not-preach reading study. Dry run by default; nothing is published without --publish.
Env: PROLIFIC_TOKEN, STUDY_URL (the Space URL), QUAL_CODE, MAIN_CODE, PROLIFIC_WORKSPACE (workspace id).
Steps:
  python prolific.py filters                       # list filter ids matching education / subject
  python prolific.py qual   [--publish]            # create qualification study (200 places, ~5 min, $1.25)
  python prolific.py group  passers.txt            # create participant group of qualified people and add them
  python prolific.py main   GROUP_ID [--publish]   # create main study (60 places, ~25 min, $6.25), allowlist = group
"""
import os, sys, json, requests

API = "https://api.prolific.com/api/v1"
H = {"Authorization": f"Token {os.environ.get('PROLIFIC_TOKEN', '')}"}
URL = os.environ.get("STUDY_URL", "https://example.hf.space")
PARAMS = "PROLIFIC_PID={{%PROLIFIC_PID%}}&STUDY_ID={{%STUDY_ID%}}&SESSION_ID={{%SESSION_ID%}}"
PUBLISH = "--publish" in sys.argv

# Screeners for the qualification study. Filter ids differ by account and change over time,
# so run `filters` first and fill these in from its output.
# Graduate or doctoral degree, specialization in AI/ML/NLP/data science/statistics (4,931 eligible on 2026-12-07).
SCREEN = [
    {"filter_id": "highest-education-level-completed", "selected_values": ["5", "6"]},
    {"filter_id": "degree-specialization", "selected_values": ["13", "208", "251", "78", "140", "134", "352", "237", "53", "176"]},
]
QUAL_PLACES = int(os.environ.get("QUAL_PLACES", "36"))
MAIN_PLACES = int(os.environ.get("MAIN_PLACES", "12"))
MAIN_MIN = int(os.environ.get("MAIN_MINUTES", "12"))
MAIN_CENTS = int(os.environ.get("MAIN_CENTS", "300"))


def req(method, path, **kw):
    r = requests.request(method, API + path, headers=H, timeout=60, **kw)
    if r.status_code >= 300:
        sys.exit(f"{method} {path} -> {r.status_code}: {r.text[:500]}")
    return r.json() if r.text else {}


def study(name, desc, mode, places, minutes, cents, code, filters):
    body = {
        "name": name, "internal_name": name, "description": desc,
        "external_study_url": f"{URL}/?mode={mode}" + (f"&paper={os.environ['PAPER']}" if os.environ.get("PAPER") else "") + f"&{PARAMS}",
        "prolific_id_option": "url_parameters",
        "completion_codes": [{"code": code, "code_type": "COMPLETED", "actions": [{"action": "MANUALLY_REVIEW"}]}],
        "total_available_places": places, "estimated_completion_time": minutes, "reward": cents,
        "device_compatibility": ["desktop"], "filters": filters,
    }
    if os.environ.get("PROLIFIC_PROJECT"):
        body["project"] = os.environ["PROLIFIC_PROJECT"]
    print(json.dumps(body, indent=1))
    if not PUBLISH:
        print("\nDry run. Add --publish to create and publish."); return
    s = req("POST", "/studies/", json=body)
    req("POST", f"/studies/{s['id']}/transition/", json={"action": "PUBLISH"})
    print("published", s["id"])


cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "filters":
    for f in req("GET", "/filters/").get("results", []):
        t = (f.get("title") or "") + " " + (f.get("question") or "")
        if any(k in t.lower() for k in ("education", "degree", "subject", "student", "programming", "expert")):
            print(f.get("filter_id") or f.get("id"), "|", f.get("title"), "|", [c.get("label") if isinstance(c, dict) else c for c in (f.get("choices") or [])][:40] if isinstance(f.get("choices"), list) else f.get("choices"))
elif cmd == "qual":
    study("Reading test: machine-learning research (5 min)",
          "Read a short passage about machine learning and answer 9 questions. For people with graduate training in a quantitative field. Those who do well may be invited to a paid 25-minute follow-up study.",
          "qual", QUAL_PLACES, 5, int(os.environ.get("QUAL_CENTS", "100")), os.environ.get("QUAL_CODE", "QUALDONE"), SCREEN)
elif cmd == "group":
    ids = [l.strip() for l in open(sys.argv[2]) if l.strip()]
    g = req("POST", "/participant-groups/", json={"name": "tnp-qualified", "workspace_id": os.environ["PROLIFIC_WORKSPACE"]})
    req("POST", f"/participant-groups/{g['id']}/participants/", json={"participant_ids": ids})
    print("group", g["id"], len(ids), "participants")
elif cmd == "main":
    study(f"Which version of a research passage reads better? ({MAIN_MIN} min)" + (f" [{os.environ['PAPER']}]" if os.environ.get("PAPER") else ""),
          "Read short passages from a machine-learning paper, answer 2 questions on each, then compare two versions of each passage.",
          "main", MAIN_PLACES, MAIN_MIN, MAIN_CENTS, os.environ.get("MAIN_CODE", "MAINDONE"),
          [{"filter_id": "participant_group_allowlist", "selected_values": [sys.argv[2]]}])
else:
    print(__doc__)
