# tzdm-p-mult

Passive multiple for Takazudo Modular (tzdm), in two variants:

| Variant | Format | Jacks | Board |
| --- | --- | --- | --- |
| [`tzdm-p-mult-1u`](hardware/tzdm-p-mult-1u/README.md) | Intellijel 1U, 5HP | One group of 4 connected jacks | 24.8 × 21.6 mm |
| [`tzdm-p-mult-3u`](hardware/tzdm-p-mult-3u/README.md) | Eurorack 3U, 2HP | Two separate groups of 4 connected jacks | 9.0 × 109.8 mm |

The digital design is complete and on physical hold: nothing is ordered, built or measured.

- [Documentation site with 3D viewers](https://tzdm-p-mult.zudolab.dev/) ([source](doc/src/content/docs/project/index.mdx), [deployment](circuit/WORKFLOW.md#deployment))
- [Shared hardware and tools](hardware/shared/README.md)
- [Workflow](circuit/WORKFLOW.md)

```sh
pnpm install
pnpm dev                       # documentation site
bash verification/validate.sh  # offline checks
bash verification/kicad.sh     # KiCad 10.0.9 checks
node verification/browser.mjs  # 3D viewers and page screenshots, after pnpm build; needs Playwright
```
