# Scribbletune MCP — Overview

This server turns musical ideas into MIDI clips. You call **generate-clip** with
parameters; it returns a `downloadUrl` for a `.mid` file (valid for `ttlSeconds`).
All docs describe **tool parameters**, not the Scribbletune JavaScript API.

## Tools

| Tool | Use for |
|------|---------|
| `generate-clip` | Create a clip: a riff/bassline, block chords or an arpeggio |
| `get-progression` | Turn Roman numeral degrees (or a random progression) into the `progression` value for generate-clip |

## Three ways to say which notes play

| You have | Pass | Needed |
|----------|------|--------|
| A key, want a line from the scale | `command: "riff"`, `root`, `mode` | — |
| A key and Roman numeral degrees | `command: "chord"` or `"arp"`, `root`, `mode`, `progression` | call get-progression for valid degrees |
| Exact notes or chord names | `notes` (any command) | `root`/`mode`/`progression` are **not** needed |

## Rules that cause most failures

1. **One `x` per entry.** Each `x` (or `R`) in `pattern` plays the next chord/note. The pattern is **not** repeated:
   - `command: "chord"` → one `x` per chord (4 chords → at least 4 `x`).
   - `command: "arp"` → chords × `arpCount` `x` (4 chords × 4 → 16 `x`).
   - Too few `x` drops the remaining entries (the response then contains `warnings`).
2. **Chord names in `notes`** are `<Root><Type>_<Octave>`: `Fmaj7_3`, `Gm11_3`, `F9th_3`. See **Chords**.
   A bare `F9` is the **note** F in octave 9, not a chord.
3. **`progression` takes degrees** (`"ii V I"`), never chord names. Chord names go in `notes`.
4. **`arpOrder` digits** must each be less than `arpCount` (default 4 → digits 0–3).
5. **`amp` is a MIDI velocity** (0–127, use 70–100), not a 0–1 multiplier.
6. **Fill whole bars** so the clip loops: 16 steps per bar at `16n`, 8 at `8n`, 4 at `4n`. When the hits do not
   fill the last bar, add rests (`-`). The server does not do this for you.

## Examples

Bassline from a scale:
```json
{ "command": "riff", "root": "F2", "mode": "minor", "pattern": "x-x--x-xx-x--x-x", "subdiv": "16n", "bpm": 124 }
```

Four chords from degrees, one per bar:
```json
{ "command": "chord", "root": "C3", "mode": "major", "progression": "I V vi IV", "pattern": "x___x___x___x___", "subdiv": "4n", "bpm": 90 }
```

Jazz pad from chord names (no root/mode):
```json
{ "command": "chord", "notes": "Gm11_3 C9th_3 Fmaj7_3 Bm7b5_3", "pattern": "x___x___x___x___", "subdiv": "4n", "bpm": 84 }
```

Arpeggio, 2 chords × 4 notes = 8 hits:
```json
{ "command": "arp", "notes": "Am_3 Fmaj7_3", "arpCount": 4, "arpOrder": "0123", "pattern": "xxxxxxxx", "subdiv": "8n", "bpm": 120 }
```

Triad arpeggio, 2 chords × 3 notes = 6 hits, rests fill the bar to 16 steps:
```json
{ "command": "arp", "notes": "Dm_3 Bbmaj7_3", "arpCount": 3, "arpOrder": "012", "pattern": "x-x-x---x-x-x---", "subdiv": "16n", "bpm": 122 }
```

## Docs

| Resource | Contents |
|----------|----------|
| `scribbletune://docs/clip` | Every generate-clip parameter and the response |
| `scribbletune://docs/notes-and-patterns` | Note names, pattern syntax, counting hits |
| `scribbletune://docs/chords` | Chord names for `notes` and every valid chord type |
| `scribbletune://docs/progression` | get-progression and Roman numeral degrees |
| `scribbletune://docs/scales` | Valid `mode` values |
| `scribbletune://docs/genre-scale-guide` | Genre → mode, bpm, pattern, subdiv |


# generate-clip — Parameters

## Parameters

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `command` | `"riff"` \| `"chord"` \| `"arp"` | required | riff = single-note line; chord = block chords; arp = chords played one note at a time |
| `bpm` | integer 20–300 | required | Tempo |
| `pattern` | string | required | Rhythm, one character per `subdiv` step. See **Notes & Patterns** |
| `subdiv` | string | `"8n"` | Length of one pattern step |
| `root` | string | — | Root with octave, e.g. `"F2"`. Required unless `notes` is given |
| `mode` | string | — | Scale name from **Scales**. Required unless `notes` is given |
| `progression` | string | — | Roman numeral degrees, e.g. `"ii V I"`. Required for chord/arp without `notes` |
| `notes` | string | — | Explicit notes and/or chord names, space-separated. Replaces root/mode/progression |
| `arpCount` | integer 2–8 | `4` | Notes per chord for arp (above the chord size, notes continue an octave up) |
| `arpOrder` | digit string | ascending | Order of the arp notes, e.g. `"3210"`. Each digit < `arpCount` |
| `amp` | 0–127 | `100` | Peak velocity. Use 70–100; below 20 is rejected as inaudible |
| `sizzle` | `"sin"` \| `"cos"` \| `"rampUp"` \| `"rampDown"` | — | Velocity envelope over the clip |
| `sizzleReps` | integer | `1` | How often the sizzle envelope repeats |
| `accent` | string | — | Accent pattern, e.g. `"x--x"`: x = accented (`amp`), - = `accentLow` |
| `accentLow` | 0–127 | — | Velocity of non-accented steps. Ignored when `sizzle` is set |

## subdiv values

`"16n"` `"8n"` `"4n"` `"2n"` `"1n"` `"1m"` `"2m"` `"3m"` `"4m"`

`4n` = quarter note, `8n` = eighth, `16n` = sixteenth, `1m` = one bar (4/4).
Clip length = pattern length × subdiv, e.g. 16 steps of `16n` = 1 bar.

## sizzle shapes

`amp` is the **ceiling** of the envelope.

| Shape | Velocity curve | Best for |
|-------|----------------|----------|
| `"sin"` | near-0 → amp → near-0 | Organic swell; first and last notes nearly silent |
| `"cos"` | amp → near-0 → amp | Loud ends, dip in the middle |
| `"rampUp"` | near-0 → amp | Builds |
| `"rampDown"` | amp → near-0 | Fades |

`accentLow` has no effect with `sizzle`; use either sizzle or accent.

## Response

| Field | Meaning |
|-------|---------|
| `downloadUrl` | Link to the `.mid` file for the user |
| `ttlSeconds` | How long the link stays valid |
| `meta.eventCount` | Number of note events written |
| `chordNamesRewritten` | Only if chord names in `notes` were respelled, e.g. `"F9_3 → F9th_3"` |
| `warnings` | Only if something was dropped, e.g. the pattern had too few `x` |


# Notes & Patterns

## Notes

A note is `<Pitch><Octave>`: `C4`, `Eb3`, `G#5` (one digit octave; middle C = `C4`).
Pitches `C D E F G A B`, sharps `#`, flats `b`. Bass lives in octaves 1–3, pads in 3–4.

## The notes parameter

Space-separated notes and/or chord names. When `notes` is set, `root`, `mode`
and `progression` are not needed.

- Melody or bassline: `"F2 F2 Ab2 C3 Eb3"` with `command: "riff"`
- Chords: `"Fm7_3 Bbm7_3 Eb9th_3 Abmaj7_3"` with `command: "chord"` (see **Chords** for names)
- Arpeggios: chord names only, with `command: "arp"`
- Each entry is one step of the sequence; repeat an entry to play it again.

## Pattern syntax

One character per `subdiv` step:

| Char | Meaning |
|------|---------|
| `x` | Play the next entry |
| `-` | Rest |
| `_` | Hold the previous hit for one more step |
| `R` | Play a random entry |
| `[xx]` | Split one step into equal parts (here two hits) |

Brackets keep the global `subdiv` and change the feel inside one step:

| Pattern | Feel |
|---------|------|
| `x[xx]x[xx]` | two hits inside every other step (16ths on an `8n` grid) |
| `xx[xxx]` | triplet in the last step |
| `x[x-]x[x-]` | swing: hit, then hit + rest |
| `x[-x]x[-x]` | late offbeat inside each step |

Each hit inside brackets counts as one `x` for the rules below.

## How many x?

Every `x`/`R` consumes the next entry. The pattern is played **once and not repeated**.

| Clip | Entries | Hits needed |
|------|---------|-------------|
| `command: "chord"`, 4 chords | 4 | ≥ 4 |
| `command: "arp"`, 4 chords, `arpCount` 4 | 16 | ≥ 16 |
| `command: "riff"`, `notes` with 8 notes | 8 | ≥ 8 |
| `command: "riff"` from `root`+`mode` | scale notes | any; extra hits continue through the scale |

- Fewer hits than entries: the rest is **dropped** (response contains `warnings`).
- More hits than entries: playback wraps around to the first entry.

## Recipes

| Goal | pattern | subdiv |
|------|---------|--------|
| 4 chords, one per bar | `"x___x___x___x___"` | `4n` |
| 4 chords, one per bar | `"xxxx"` | `1m` |
| 4 chords, two bars each | `"x_______x_______x_______x_______"` | `4n` |
| Arp, 4 chords × 4 notes, one chord per bar | `"xxxxxxxxxxxxxxxx"` | `4n` |
| Triad arp, 2 chords × 3 notes, rests fill the bar | `"x-x-x---x-x-x---"` | `16n` |
| Arp, 2 chords × 8 notes | 16 × `x` | `8n` |
| Straight 8ths | `"xxxxxxxx"` | `8n` |
| Off-beat house bass | `"-x-x-x-x"` | `8n` |
| Syncopated bass | `"x-x--x-x"` | `16n` |
| Sparse sub | `"x---x---"` | `8n` |
