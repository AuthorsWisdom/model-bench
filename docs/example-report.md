# Example report (not a real benchmark)

**Example output.** The numbers in this file are fictional. They show the
shape of `report.md`. They were not produced by calling Grok, Claude, OpenAI,
or any other model, and they are not a benchmark result.

> This report is the output of one local run. It is not a published leaderboard and it does not describe models beyond the rows below.

- Generated: 2026-12-05T00:00:00+00:00
- model-bench: 0.1.0
- Repair attempts allowed after the first try: 1

## Models

| Provider | Model | Tasks | Pass@1 | Passed after repairs | Pass@1 rate | Pass rate | Input tokens | Output tokens | Cost (USD) | Cost source | Wall time |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| example | placeholder-a | 8 | 5/8 | 7/8 | 62.5% | 87.5% | 12,400 | 3,100 | 0.043200 | estimate | 18.40s |
| example | placeholder-b | 8 | 4/8 | 6/8 | 50.0% | 75.0% | 11,200 | 2,800 | 0.039200 | api | 21.10s |

## Tasks

| Provider | Model | Task | Pass@1 | Passed after repairs | Attempts | Input tokens | Output tokens | Cost (USD) | Wall time |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| example | placeholder-a | gb-2bpp-tile | yes | yes | 1 | 1,500 | 400 | 0.005400 | 2.10s |
| example | placeholder-a | palette-quantize | no | yes | 2 | 1,800 | 520 | 0.006720 | 3.40s |
| example | placeholder-b | gb-2bpp-tile | no | no | 2 | 1,400 | 360 | 0.004900 | 2.80s |
| example | placeholder-b | palette-quantize | yes | yes | 1 | 1,350 | 340 | 0.004700 | 2.20s |
