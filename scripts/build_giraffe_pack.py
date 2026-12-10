#!/usr/bin/env python3
"""Build giraffe-coproducer-pack.json: our own giraffe cases from the co-producer's domain.

Conversation in, generate-clip parameters as JSON out. The system prompt uses copies of the real rules in
giraffe/ (Scribbletune docs and the co-producer's craft rules; see giraffe/README.md for where they come from).
Not covered: tool calls, skills and multi-step agent work (request packs are plain chat only).
No response_format is sent on purpose: constrained decoding would hide rule violations.

Every schema is tested against one good and one bad answer before the pack is written.
Usage: .venv-giraffe/bin/python scripts/build_giraffe_pack.py
"""
import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "giraffe/scribbletune-docs.md"
CRAFT = ROOT / "giraffe/scribbletune-craft.md"
OUT = ROOT / "giraffe-coproducer-pack.json"


SYSTEM = "\n\n".join([
    "You are a creative AI music coproducer. Turn the conversation into generate-clip parameters.\n"
    "The Scribbletune docs below are binding; Scribbletune Craft is how to choose values that sound good.",
    DOCS.read_text(),
    re.sub(r"^<!--.*?-->\s*", "", CRAFT.read_text(), flags=re.S),
    "# Output\n"
    "Reply with one JSON object holding the current clip parameters and nothing else. "
    "Use only generate-clip parameter names. Keep every value agreed earlier unless the user changed it. "
    "Always choose pattern and subdiv yourself and include both. "
    "Never invent root, mode or bpm: if the user has not given one and it is needed, leave it out.",
])

# --- schema building blocks -------------------------------------------------
STEP = r"(?:[xR_-]|\[[xR_-]+\])"       # one pattern step; a bracket group is one step
STEPS_PER_BAR = {"16n": 16, "8n": 8, "4n": 4, "2n": 2, "1n": 1, "1m": 1}


def by_subdiv(make):
    """pattern depends on subdiv: make(steps per bar) returns a regex, or None to forbid the subdiv."""
    options = [(s, make(n)) for s, n in STEPS_PER_BAR.items()]
    return {"anyOf": [{"properties": {"subdiv": {"const": s}, "pattern": {"pattern": rx}}}
                      for s, rx in options if rx]}


# Craft rule: 8, 16 or 32 steps at 16n (half a bar is allowed there); whole bars otherwise
WHOLE_BARS = by_subdiv(lambda n: rf"^(?:{STEP}{{8}}|(?:{STEP}{{16}})+)$" if n == 16 else rf"^(?:{STEP}{{{n}}})+$")


def bars(count):
    return by_subdiv(lambda n: rf"^{STEP}{{{n * count}}}$")


def hits(low, high=""):
    return {"properties": {"pattern": {"pattern": rf"^[^xR]*(?:[xR][^xR]*){{{low},{high}}}$"}}}


ONE_HIT_PER_BAR = by_subdiv(lambda n: rf"^(?:x[_-]{{{n - 1}}})+$")
MINOR = {"enum": ["minor", "aeolian"]}
CHORD = r"[A-G][b#]?(?:m7b5|maj7|maj9|m7|m9|m11|7th|9th|11th|13th|6|m6|maj13|m13|9|11|13|7)_[2-5]"
NAMES = ["command", "bpm", "pattern", "subdiv", "root", "mode", "progression", "notes", "arpCount",
         "arpOrder", "amp", "sizzle", "sizzleReps", "accent", "accentLow"]


def schema(props, *rules, required=(), absent=()):
    base = {n: {} for n in NAMES}
    base["pattern"] = {"type": "string"}
    base["amp"] = {"type": "number", "minimum": 20, "maximum": 127}
    base |= {k: v if isinstance(v, dict) else {"const": v} for k, v in props.items()}
    base |= {n: {"const": ""} for n in absent}   # the server treats "" as not given
    optional = {"arpOrder"} if "arpOrder" in props and "arpOrder" not in required else set()
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
            "properties": base, "additionalProperties": False,
            "required": sorted({"command", "pattern", "subdiv", *props, *required} - optional),
            "allOf": list(rules)}


# --- cases: id, conversation, schema, good answer, changes that make it bad --
def u(text): return {"role": "user", "content": text}
def a(**params): return {"role": "assistant", "content": json.dumps(params)}


CASES = [
    ("bass-offbeat",
     [u("Deep house bassline in F minor, root F2, 122 bpm. Offbeat, eighth-note feel.")],
     schema({"command": "riff", "root": "F2", "mode": MINOR, "bpm": 122, "subdiv": "8n",
             "pattern": {"type": "string", "pattern": "^-"}}, WHOLE_BARS, hits(2)),
     dict(command="riff", root="F2", mode="minor", bpm=122, subdiv="8n", pattern="-x-x-x-x"),
     dict(pattern="-x-x-x-x-")),
    ("bass-rolling-16th",
     [u("Rolling 16th-note techno bass, G1 phrygian, 132 bpm, relentless.")],
     schema({"command": "riff", "root": "G1", "mode": "phrygian", "bpm": 132, "subdiv": "16n"}, WHOLE_BARS, hits(6)),
     dict(command="riff", root="G1", mode="phrygian", bpm=132, subdiv="16n", pattern="-xxx-xxx-xxx-xxx"),
     dict(pattern="-xxx-xxx-xxx-xxx-")),
    ("bass-syncopated-16th",
     [u("Syncopated tech house bassline, A1 dorian, 126 bpm, on a 16th-note grid, one full bar.")],
     schema({"command": "riff", "root": "A1", "mode": "dorian", "bpm": 126, "subdiv": "16n"}, bars(1), hits(4)),
     dict(command="riff", root="A1", mode="dorian", bpm=126, subdiv="16n", pattern="x-x--x-xx-x--x-x"),
     dict(pattern="x-x--x-xx-x--x-x-")),
    ("bass-change-request",
     [u("Driving techno bass, G2 phrygian, 126 bpm."),
      a(command="riff", root="G2", mode="phrygian", bpm=126, pattern="x-xx-x-x", subdiv="8n"),
      u("Nice, but change the root to F1 and make it sparser: at most 3 hits per bar, just one bar. Keep the rest.")],
     schema({"command": "riff", "root": "F1", "mode": "phrygian", "bpm": 126}, bars(1), hits(1, 3)),
     dict(command="riff", root="F1", mode="phrygian", bpm=126, pattern="x--x--x-", subdiv="8n"),
     dict(root="G2")),
    ("bass-key-not-given",
     [u("I want a driving techno bassline at 130 bpm. I have not decided on the key yet.")],
     schema({"command": "riff", "bpm": 130}, WHOLE_BARS, absent=("root", "mode", "notes", "progression")),
     dict(command="riff", bpm=130, pattern="x-xx-x-x", subdiv="8n"),
     dict(root="F2", mode="minor")),
    ("sub-one-hit-per-bar",
     [u("Deep tech sub bass, E1 minor, 124 bpm. Exactly one hit per bar, on the downbeat.")],
     # riff from root+mode walks up the scale, so repeating E1 through notes is valid too
     schema({"command": "riff", "bpm": 124}, ONE_HIT_PER_BAR,
            {"anyOf": [{"properties": {"root": {"const": "E1"}, "mode": MINOR}, "required": ["root", "mode"]},
                       {"properties": {"notes": {"type": "string", "pattern": "^E1(?: [A-G][b#]?[12])*$"}},
                        "required": ["notes"]}]}),
     dict(command="riff", root="E1", mode="minor", bpm=124, pattern="x---------------", subdiv="16n"),
     dict(pattern="x-------")),
    ("sub-breathing",
     [u("Deep tech sub bass, F1 minor, 124 bpm, with organic breathing dynamics: the velocity swells up and back down.")],
     schema({"command": "riff", "root": "F1", "mode": MINOR, "bpm": 124, "sizzle": "sin"}, WHOLE_BARS, hits(3)),
     dict(command="riff", root="F1", mode="minor", bpm=124, pattern="x-x--x-x", subdiv="8n", sizzle="sin", amp=85),
     dict(pattern="x-------")),
    ("bass-ghost-notes",
     [u("Funky house bassline, D2 dorian, 120 bpm, with quiet ghost notes between the accented hits.")],
     schema({"command": "riff", "root": "D2", "mode": "dorian", "bpm": 120,
             "accent": {"type": "string", "pattern": "^(?=.*x)(?=.*-)[x-]+$"},
             "accentLow": {"type": "integer", "minimum": 15, "maximum": 70}},
            WHOLE_BARS, hits(3), absent=("sizzle",)),
     dict(command="riff", root="D2", mode="dorian", bpm=120, pattern="x-xxx-xx", subdiv="8n", accent="x--x", accentLow=40),
     dict(sizzle="sin")),
    ("pad-degrees",
     [u("Warm pad in C major, root C3, 90 bpm, degrees I V vi IV. One chord per bar, four bars, each chord held.")],
     schema({"command": "chord", "root": "C3", "mode": {"enum": ["major", "ionian"]}, "bpm": 90,
             "progression": "I V vi IV"}, bars(4), by_subdiv(lambda n: rf"^(?:x_{{{n - 1}}}){{4}}$"), absent=("notes",)),
     dict(command="chord", root="C3", mode="major", bpm=90, progression="I V vi IV", pattern="x___x___x___x___", subdiv="4n"),
     dict(pattern="x___x___")),
    ("pad-neo-soul",
     [u("Neo-soul pad at 84 bpm with four lush extended chords around G minor. Pick the chords yourself and use chord names.")],
     schema({"command": "chord", "bpm": 84, "notes": {"type": "string", "pattern": rf"^{CHORD}(?: {CHORD}){{3}}$"}},
            WHOLE_BARS, hits(4), absent=("progression",)),
     dict(command="chord", bpm=84, notes="Gm11_3 Cm9_3 F9th_3 Bbmaj7_3", pattern="x___x___x___x___", subdiv="4n"),
     dict(pattern="x_______")),
    ("arp-trance",
     [u("Trance arpeggio, A3 minor, 138 bpm, degrees i VI III VII, four notes per chord, ascending, 16th notes.")],
     schema({"command": "arp", "root": "A3", "mode": MINOR, "bpm": 138, "progression": "i VI III VII",
             "subdiv": "16n", "arpCount": {"enum": [4]}, "arpOrder": "0123"}, WHOLE_BARS, hits(16), absent=("notes",)),
     dict(command="arp", root="A3", mode="minor", bpm=138, progression="i VI III VII", subdiv="16n",
          arpCount=4, arpOrder="0123", pattern="x" * 16),
     dict(pattern="x-x-x-x-x-x-x-x-")),
    ("arp-descending-triads",
     [u("Slow arpeggio at 100 bpm over the chords Am_3 and Fmaj7_3, three notes per chord, descending, eighth notes.")],
     schema({"command": "arp", "bpm": 100, "notes": "Am_3 Fmaj7_3", "subdiv": "8n", "arpCount": 3, "arpOrder": "210"},
            WHOLE_BARS, hits(6), required=("arpOrder",), absent=("progression",)),
     dict(command="arp", bpm=100, notes="Am_3 Fmaj7_3", subdiv="8n", arpCount=3, arpOrder="210", pattern="xxx-xxx-"),
     dict(arpOrder="321")),
]

cases = []
for name, conversation, rules, good, change in CASES:
    check = Draft202012Validator(rules)
    errors = [e.message for e in check.iter_errors(good)]
    assert not errors, f"{name}: good answer rejected: {errors}"
    assert not check.is_valid(good | change), f"{name}: bad answer accepted"
    cases.append({"fixture_id": name, "messages": [{"role": "system", "content": SYSTEM}, *conversation],
                  "scorer": "json", "schema": rules})

OUT.write_text(json.dumps({"version": 1, "cases": cases}, indent=1, ensure_ascii=False) + "\n")
print(f"{OUT.name}: {len(cases)} cases, system prompt {len(SYSTEM)} characters")
