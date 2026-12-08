"""Thin wrappers for OpenAI, Gemini and Anthropic with token/cost logging."""
import json, os, time, pathlib
import anthropic, openai
from google import genai
from google.genai import types as gtypes

WORK = pathlib.Path(os.environ.get("TNP_WORK", "work")).resolve()
LOG = WORK / "out/usage.jsonl"
LOG.parent.mkdir(parents=True, exist_ok=True)

# Conservative per-million-token rates (USD) used only for the running spend estimate.
RATES = {
    "gpt-5.5": (5.0, 40.0),
    "gemini-3.1-pro-preview": (4.0, 18.0),
    "claude-sonnet-5-5": (3.0, 15.0),
    "claude-opus-5-5": (5.0, 25.0),
}

MODELS = {
    "carbon": "gemini-4-carbon",
    "neon": "gemini-4-neon",
    "gpt": "gpt-5.5",
    "gemini": "gemini-3.1-pro-preview",
    "claude": "claude-sonnet-5-5",
}


def _log(model, tin, tout, tag):
    rin, rout = RATES.get(model, (5.0, 40.0))
    cost = tin / 1e6 * rin + tout / 1e6 * rout
    with LOG.open("a") as f:
        f.write(json.dumps({"t": time.time(), "model": model, "in": tin, "out": tout, "usd": cost, "tag": tag}) + "\n")
    return cost


def spent():
    if not LOG.exists():
        return 0.0
    return sum(json.loads(l)["usd"] for l in LOG.open())


def call(which, system, user, tag="", max_tokens=16000, budget=None):
    budget = budget or float(os.environ.get("BUDGET", "25"))
    if spent() > budget * 0.9:
        raise RuntimeError(f"Budget guard: spent ~${spent():.2f}")
    model = MODELS[which]
    for attempt in range(3):
        try:
            if which == "gpt":
                c = openai.OpenAI()
                r = c.responses.create(model=model, instructions=system, input=user,
                                       max_output_tokens=max_tokens, reasoning={"effort": "medium"})
                _log(model, r.usage.input_tokens, r.usage.output_tokens, tag)
                return r.output_text
            if which in ("gemini", "carbon", "neon"):
                c = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=gtypes.HttpOptions(api_version="v1beta"))
                parts, u = [], None
                for ch in c.models.generate_content_stream(model=model, contents=user,
                                                           config=gtypes.GenerateContentConfig(system_instruction=system, max_output_tokens=max_tokens)):
                    if ch.text:
                        parts.append(ch.text)
                    if ch.usage_metadata:
                        u = ch.usage_metadata
                _log(model, (u.prompt_token_count or 0) if u else 0, ((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0, tag)
                return "".join(parts)
            if which == "claude":
                c = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_CLAUDE_KEY"])
                with c.messages.stream(model=model, system=system, max_tokens=max_tokens,
                                       messages=[{"role": "user", "content": user}]) as s:
                    r = s.get_final_message()
                _log(model, r.usage.input_tokens, r.usage.output_tokens, tag)
                return "".join(b.text for b in r.content if b.type == "text")
        except Exception as e:  # retry transient failures
            if attempt == 2:
                raise
            print(f"[{which}] retry after error: {e}")
            time.sleep(5 * (attempt + 1))


def parse_json(text):
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    s, e = t.find("{"), t.rfind("}")
    try:
        return json.loads(t[s:e + 1])
    except json.JSONDecodeError:
        # fall back: find the first position where a JSON object decodes
        dec = json.JSONDecoder()
        for i, ch in enumerate(t):
            if ch == "{":
                try:
                    return dec.raw_decode(t[i:])[0]
                except json.JSONDecodeError:
                    continue
        raise
