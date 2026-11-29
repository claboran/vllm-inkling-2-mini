#!/usr/bin/env python3
"""Functional checks against a running vLLM OpenAI-compatible server (stdlib only).

Usage: scripts/smoke_test.py [--base-url http://127.0.0.1:8001/v1] [--api-key KEY] [--model NAME]
Defaults come from .env and BASE_URL / API_KEY / SERVED_MODEL_NAME / PORT environment variables.
Exit code = number of failed checks.
"""
import argparse
import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request
import zlib


def load_dotenv():
    """Defaults from ../.env (KEY=VALUE lines); variables already in the environment win."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
    if os.path.exists(path):
        for line in open(path):
            k, sep, v = line.strip().partition("=")
            if sep and not k.startswith("#"):
                os.environ.setdefault(k.strip(), v.strip())


load_dotenv()

p = argparse.ArgumentParser()
p.add_argument("--base-url", default=os.environ.get("BASE_URL") or f"http://127.0.0.1:{os.environ.get('PORT', '8001')}/v1")
p.add_argument("--api-key", default=os.environ.get("API_KEY", ""))
p.add_argument("--model", default=os.environ.get("SERVED_MODEL_NAME", "inkling-2-mini"))
p.add_argument("--skip-image", action="store_true", default=os.environ.get("MAX_IMAGES") == "0",
               help="skip the vision check (default when MAX_IMAGES=0)")
a = p.parse_args()

PASS = FAIL = 0


def ok(msg):
    global PASS
    PASS += 1
    print(f"PASS: {msg}")


def bad(msg):
    global FAIL
    FAIL += 1
    print(f"FAIL: {msg}")


def request(path, body=None, timeout=900):
    req = urllib.request.Request(a.base_url + path, method="POST" if body is not None else "GET")
    req.add_header("Content-Type", "application/json")
    if a.api_key:
        req.add_header("Authorization", f"Bearer {a.api_key}")
    data = json.dumps(body).encode() if body is not None else None
    return urllib.request.urlopen(req, data, timeout=timeout)


def call(path, body=None):
    t = time.time()
    with request(path, body) as r:
        return json.load(r), time.time() - t


def effort(thinking):  # Inkling: reasoning_effort "none" = thinking off, "high" = thinking on
    return {"reasoning_effort": "high" if thinking else "none"}


def chat(messages, thinking, **kw):
    body = {"model": a.model, "messages": messages, "temperature": 0, "max_tokens": 8192,
            "chat_template_kwargs": effort(thinking), **kw}
    return call("/chat/completions", body)


def reasoning_of(msg):  # field was renamed reasoning_content -> reasoning in newer vLLM
    return msg.get("reasoning") or msg.get("reasoning_content") or ""


def show(r, dt):
    m = r["choices"][0]["message"]
    u = r.get("usage", {})
    print(f"  content: {(m.get('content') or '')[:300]!r}")
    print(f"  reasoning chars: {len(reasoning_of(m))}, completion tokens: {u.get('completion_tokens')}, "
          f"{dt:.1f}s, {u.get('completion_tokens', 0) / dt:.1f} tok/s, finish: {r['choices'][0]['finish_reason']}")
    return m


def step(title):
    print(f"\n=== {title}")


def png(width, height, rgb_at):
    """Minimal RGB PNG encoder (no Pillow needed)."""
    raw = b"".join(b"\x00" + b"".join(bytes(rgb_at(x, y)) for x in range(width)) for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


INVOICE_TEXT = """Muster Software GmbH · Hauptstr. 1 · 10115 Berlin
Rechnung Nr. 2026-1142    Rechnungsdatum: 03.11.2026
An: Example Consulting, Lindenweg 7, 80331 München
Pos  Beschreibung                         Menge  Einzelpreis   Gesamt
1    Cloud Hosting Paket M (November)        1      49,00 €    49,00 €
2    Zusätzlicher Speicher 100 GB            2       5,50 €    11,00 €
Nettobetrag                                                   60,00 €
zzgl. 19 % USt.                                               11,40 €
Rechnungsbetrag                                               71,40 €
Zahlbar bis 17.11.2026 per SEPA-Lastschrift."""

INVOICE_SCHEMA = {
    "type": "object",
    "properties": {
        "vendor": {"type": "string"},
        "invoiceNumber": {"type": "string"},
        # descriptions are NOT shown to the model by vLLM; a pattern is enforced by the grammar
        "invoiceDate": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
        "netAmount": {"type": "number"},
        "vatRate": {"type": "number", "description": "percent, e.g. 19"},
        "vat": {"type": "number"},
        "totalAmount": {"type": "number"},
        "currency": {"type": "string"},
        "remark": {"type": "string"},
    },
    "required": ["vendor", "invoiceNumber", "invoiceDate", "netAmount", "vatRate", "vat", "totalAmount", "currency", "remark"],
    "additionalProperties": False,
}
EXPECTED = {"invoiceNumber": "2026-1142", "invoiceDate": "2026-11-03", "netAmount": 60.0, "vatRate": 19,
            "vat": 11.40, "totalAmount": 71.40}


def check_invoice(content, label):
    try:
        d = json.loads(content)
    except Exception as e:  # noqa: BLE001
        bad(f"{label}: content is not JSON ({e})")
        return
    wrong = {k: (d.get(k), v) for k, v in EXPECTED.items()
             if (abs(float(d.get(k, -1)) - v) > 0.001 if isinstance(v, float | int) else d.get(k) != v)}
    if "muster" not in str(d.get("vendor", "")).lower():
        wrong["vendor"] = (d.get("vendor"), "Muster Software GmbH")
    if wrong:
        bad(f"{label}: wrong fields {wrong}")
    else:
        ok(f"{label}: valid JSON, all fields correct")


try:
    step("1. /v1/models")
    r, _ = call("/models")
    ids = [m["id"] for m in r["data"]]
    print(f"  models: {ids}, max_model_len: {[m.get('max_model_len') for m in r['data']]}")
    ok("models") if a.model in ids else bad(f"{a.model} not in {ids}")

    q = [{"role": "user", "content": "What is the capital of France? Answer in one short sentence."}]

    step("2. chat, reasoning_effort=none")
    m = show(*chat(q, False))
    ok("answer contains Paris") if "paris" in (m.get("content") or "").lower() else bad("reasoning_effort=none")

    step("3. chat, reasoning_effort=high")
    m = show(*chat(q, True))
    ok("answer contains Paris, reasoning separated") if "paris" in (m.get("content") or "").lower() and reasoning_of(m) \
        else bad("reasoning_effort=high: expected answer in content and reasoning in reasoning field")

    step("4. streaming (recipe smoke: 'Reply with exactly the word READY.')")
    body = {"model": a.model, "messages": [{"role": "user", "content": "Reply with exactly the word READY."}],
            "chat_template_kwargs": effort(False), "max_tokens": 128, "temperature": 0,
            "stream": True, "stream_options": {"include_usage": True}}
    text, done, usage, t = "", False, None, time.time()
    with request("/chat/completions", body) as resp:
        for line in resp:
            line = line.decode().strip()
            if not line.startswith("data: "):
                continue
            if line == "data: [DONE]":
                done = True
                break
            ev = json.loads(line[6:])
            usage = ev.get("usage") or usage
            for c in ev.get("choices", []):
                text += c.get("delta", {}).get("content") or ""
    print(f"  content: {text!r}, usage: {usage}, {time.time() - t:.1f}s")
    ok("stream complete, answer READY") if done and usage and text.strip().upper().rstrip(".") == "READY" \
        else bad("streaming: incomplete stream or answer != READY")

    msgs = [{"role": "system", "content": "Extract the invoice data. Dates as YYYY-MM-DD, amounts as numbers, vatRate in percent. "
                                          "If something is unclear, say so in remark, else empty string."},
            {"role": "user", "content": INVOICE_TEXT}]
    rf = {"type": "json_schema", "json_schema": {"name": "invoice", "strict": True, "schema": INVOICE_SCHEMA}}

    step("5. structured output (json_schema, strict), reasoning_effort=none")
    m = show(*chat(msgs, False, response_format=rf))
    check_invoice(m.get("content") or "", "json_schema/effort none")

    step("6. structured output (json_schema, strict), reasoning_effort=high")
    m = show(*chat(msgs, True, response_format=rf))
    check_invoice(m.get("content") or "", "json_schema/effort high")

    tools = [{"type": "function", "function": {
        "name": "get_exchange_rate", "description": "Get the exchange rate between two currencies",
        "parameters": {"type": "object", "properties": {"base": {"type": "string"}, "quote": {"type": "string"}},
                       "required": ["base", "quote"]}}}]
    tq = [{"role": "user", "content": "How many US dollars is one euro today? Use the tool."}]

    def check_tool(r, dt, label):
        c = r["choices"][0]
        tc = c["message"].get("tool_calls") or []
        print(f"  tool_calls: {[(t['function']['name'], t['function']['arguments']) for t in tc]}  "
              f"({dt:.1f}s, {r['usage']['completion_tokens']} tokens, finish: {c['finish_reason']})")
        if len(tc) == 1 and tc[0]["function"]["name"] == "get_exchange_rate" and c["finish_reason"] != "length" \
                and {"base", "quote"} <= set(json.loads(tc[0]["function"]["arguments"])):
            ok(label)
        else:
            bad(label)
        return tc

    step("7a. tool calling, tool_choice=auto, reasoning_effort=high")
    tc = check_tool(*chat(tq, True, tools=tools, tool_choice="auto"), "tool call (auto, effort high)")

    step("7b. tool calling, tool_choice=auto, reasoning_effort=none")
    check_tool(*chat(tq, False, tools=tools, tool_choice="auto"), "tool call (auto, effort none)")

    step("7c. tool result round trip")
    if tc:
        follow = tq + [{"role": "assistant", "content": None, "tool_calls": tc},
                       {"role": "tool", "tool_call_id": tc[0]["id"],
                        "content": json.dumps({"base": "EUR", "quote": "USD", "rate": 1.0873})}]
        m = show(*chat(follow, False, tools=tools))
        ok("answer uses tool result 1.0873") if "1.08" in (m.get("content") or "") else bad("tool result not used")
    else:
        bad("no tool call from 7a to continue")

    step("8. vision: image input")
    if a.skip_image:
        print("  skipped (MAX_IMAGES=0 or --skip-image)")
    else:
        # left half red, right half blue
        img = png(64, 32, lambda x, y: (220, 20, 20) if x < 32 else (20, 40, 220))
        url = "data:image/png;base64," + base64.b64encode(img).decode()
        vm = [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": url}},
            {"type": "text", "text": "The image has two halves. Name the colour of the left half and of the right half, "
                                     "as 'left: <colour>, right: <colour>'."}]}]
        m = show(*chat(vm, False, max_tokens=512))
        c = (m.get("content") or "").lower()
        ok("image understood (red left, blue right)") if "red" in c and "blue" in c and c.find("red") < c.find("blue") \
            else bad("vision: expected red then blue")

    step("9. authentication")
    if a.api_key:
        try:
            urllib.request.urlopen(urllib.request.Request(a.base_url + "/models"), timeout=10)
            bad("request without API key was accepted")
        except urllib.error.HTTPError as e:
            ok(f"request without key rejected ({e.code})") if e.code == 401 else bad(f"unexpected {e.code}")
    else:
        print("  skipped (API_KEY empty)")

except urllib.error.HTTPError as e:
    bad(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}")
except urllib.error.URLError as e:
    bad(f"server not reachable at {a.base_url}: {e}")

print(f"\n{PASS} passed, {FAIL} failed")
raise SystemExit(FAIL)
