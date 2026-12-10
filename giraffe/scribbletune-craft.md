<!-- Always in the system prompt (agent.service.ts), not a skill: it is needed for every clip. -->

# Scribbletune Craft

The Scribbletune API section (from the MCP server) has the rules: parameter names, pattern
syntax, how many `x` a clip needs, chord name format. This section is taste: which values to
pick for a feel.

## Pattern by intention

| Intention | Pattern | Subdiv |
|-----------|---------|--------|
| Straight 4/4 | `xxxx` | `4n` |
| Offbeat bass | `-x-x-x-x` | `8n` |
| Rolling 16th bass | `-xxx-xxx-xxx-xxx` | `16n` |
| Syncopated groove | `x-x--x-x` | `8n` |
| Driving techno | `x-xx-x-x` | `8n` |
| Minimal pulse | `x-------` | `16n` |
| Swing feel | `x[x-]x[x-]x[x-]x[x-]` | `8n` |
| Triplet groove | `x[xxx]x[xxx]` | `4n` |
| Legato line | `x___x___` | `8n` |
| Human imperfection | `x-xRx--xR-x-----` | `8n` |
| Energy build | `x-x-xx-xxx-xxxx-` | `8n` |

Make the pattern a whole number of bars (8, 16 or 32 steps at `16n`; 8 or 16 at `8n`) so the loop
sits on the grid in the DAW. Count the steps; if the hits end early, fill the bar with `-`. For chords, hold each one with `_` rather than repeating `x`, unless you want stabs.

## Arp contours

| arpOrder | arpCount | Contour |
|----------|----------|---------|
| `0123` | 4 | ascending |
| `3210` | 4 | descending |
| `0213` | 4 | skip contour, classical |
| `1032` | 4 | inverted, jazz voice leading |
| `2031` | 4 | wide leaps, dramatic |
| `0120` | 4 | resolves back to the root, loops well |
| `012` | 3 | plain triad |
| `102` | 3 | triad, third first |

Recipes: trance `arpCount 4, arpOrder 0123, 16n` · jazz phrase `4, 3210, 8n` ·
classical broken chord `3, 021, 8n` · dramatic `4, 2031, 16n`.

## Chord colours (notes)

Reach for chord names in `notes` when degrees can only give triads: jazz, soul, lush house,
ambient.

```
Deep house lush:   Cm9_3 Fm9_3 Bb7th_3 Ebmaj9_3
Neo-soul:          Gm11_3 Cm9_3 F9th_3 Bbmaj7_3
Ambient open:      Asus2_3 Esus2_3 Dsus2_3 Gsus4_3
Tension/release:   Bdim7_3 E7th_3 Am7_3 Dmaj7_3
Dark techno:       Cm_3 Bdim_3 Cm_3 Fm_3
```

## Dynamics

| Goal | Use |
|------|-----|
| Organic breathing | `sizzle: sin`, `amp: 85`; `sizzleReps` = bars for one swell per bar |
| Hard techno | no sizzle, `amp: 100–110` |
| Ghost notes | `accent: x--x`, `accentLow: 40` |
| Energy build | `sizzle: rampUp`, `amp: 100` |
| Fade out | `sizzle: rampDown` |
| Lo-fi imperfection | `sizzle: cos`, `amp: 70`, `R` steps in the pattern |
| Swing ghost hits | `accent: x-x-`, `accentLow: 25`, bracket pattern |

## Scale by mood

The server's genre guide covers genres; for moods:

| Mood | Scale |
|------|-------|
| Dark, hypnotic | `phrygian` · `phrygian dominant` |
| Melancholic, groovy | `dorian` |
| Dreamy, floating | `lydian` · `lydian augmented` |
| Warm, funky | `mixolydian` |
| Eerie, unresolved | `whole tone` · `augmented` |
| Japanese, sparse | `hirajoshi` · `in-sen` · `iwato` |
| Spanish / flamenco | `flamenco` · `phrygian dominant` |
| Bluesy | `minor blues` · `major blues` |
| Jazz | `bebop` · `bebop minor` · `melodic minor` |
| Simple, lo-fi | `minor pentatonic` · `major pentatonic` |
| Eastern European | `hungarian minor` · `romanian minor` |

For chords in a scale that get-progression does not know, use chord names in `notes`.
