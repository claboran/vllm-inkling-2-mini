# Sources for the co-producer test cases

`scripts/build_giraffe_pack.py` builds `giraffe-coproducer-pack.json` from these two files. They are
copies, so this project needs nothing else to build and run the cases.

| File | Copied from | State |
|---|---|---|
| `scribbletune-docs.md` | [scribbletune-mcp-ws](https://github.com/claboran/scribbletune-mcp-ws), `apps/scribbletune-mcp-server/src/mcp/resources/content/index.ts`: `DOC_OVERVIEW`, `DOC_CLIP`, `DOC_NOTES_AND_PATTERNS`, joined by a blank line | `fc41928` plus the docs fix (whole bars, triad arp example), not yet committed there |
| `scribbletune-craft.md` | ai-coproducer-ws (private), `skills/preloaded/scribbletune-craft.md`, unchanged | `cd99182` plus the whole-bar rule, not yet committed there |

When the originals change, copy them again and rebuild. A changed system prompt makes new results
incomparable with older ones, so note the change in `COMPAT.md`.
