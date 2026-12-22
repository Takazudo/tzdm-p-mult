# tzdm-p-mult

Passive multiple for Takazudo Modular (tzdm), in two variants:

| Variant | Format | Jacks |
| --- | --- | --- |
| `tzdm-p-mult-1u` | Intellijel 1U | One group of 4 connected jacks |
| `tzdm-p-mult-3u` | Eurorack 3U | Two separate groups of 4 connected jacks |

Work in progress. This is digital design on physical hold: nothing is ordered, built or measured.

- [Project documentation](doc/src/content/docs/project/index.mdx) (site planned at tzdm-p-mult.zudolab.dev, not deployed)
- [Shared hardware and tools](hardware/shared/README.md)
- [Workflow](circuit/WORKFLOW.md)

```sh
pnpm install
pnpm dev                       # documentation site
bash verification/validate.sh  # offline checks
bash verification/kicad.sh     # KiCad 10.0.9 checks
```
