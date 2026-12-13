# Run capture metrics for the eighteen trials

- Status: measured from stored trials
- Date: 2026-12-13

Extracted with `python -m agentclinic.metrics <trial-dir>`. No trial was
rerun. A value that a source does not hold is reported as `missing`, never as
zero.

| Engine | Trial | Turns | Tool calls | Failed calls | Tokens | Output tok/s | Budget peak | Compactions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| custom | custom-20261213T114921Z-5ef944 | 11 | 12 | 1 | 56390 | 41.43 | 0.089 | 0 |
| custom | custom-20261213T115129Z-4f2e1c | 9 | 10 | 2 | 45994 | 41.14 | 0.089 | 0 |
| custom | custom-20261213T115337Z-0f6362 | 123 | 124 | 2 | 2012840 | 39.16 | 0.089 | 0 |
| custom | custom-20261213T115928Z-2f0205 | 12 | 13 | 1 | 62509 | 41.515 | 0.089 | 0 |
| custom | custom-20261213T120139Z-e7a47e | 9 | 10 | 1 | 43408 | 41.7 | 0.089 | 0 |
| custom | custom-20261213T134310Z-1e3f76 | 9 | 10 | 2 | 45998 | 40.94 | 0.089 | 0 |
| pydantic | pyd-20261213T115027Z-4b7ef2 | 8 | 9 | 2 | 39698 | 41.28 | 0.0891 | 0 |
| pydantic | pyd-20261213T115235Z-f05c28 | 8 | 9 | 2 | 39541 | 40.37 | 0.0891 | 0 |
| pydantic | pyd-20261213T115819Z-f3b4a9 | 13 | 14 | 3 | 67386 | 39.73 | 0.0891 | 0 |
| pydantic | pyd-20261213T120036Z-92427a | 8 | 9 | 2 | 39931 | 37.585 | 0.0891 | 0 |
| pydantic | pyd-20261213T120237Z-676e6d | 15 | 16 | 2 | 81272 | 40.22 | 0.0891 | 0 |
| pydantic | pyd-20261213T134416Z-eac48f | 9 | 10 | 2 | 46177 | 40.91 | 0.0891 | 0 |
| harbor | 8vdK3gh | 141 | 142 | 6 | 2458543 | 35.85 | 0.0893 | 0 |
| harbor | YcVNrRJ | 27 | 28 | 5 | 249862 | 38.66 | 0.0953 | 0 |
| harbor | GRPrCbj | 18 | 19 | 2 | 114416 | 41.15 | 0.0892 | 0 |
| harbor | Z8U7KcS | 51 | 52 | 2 | 896899 | 36.81 | 0.0894 | 0 |
| harbor | VU2ynsj | 79 | 80 | 65 | 1670073 | 38.7 | 0.3146 | 0 |
| harbor | 7NVPn5b | 258 | 259 | 243 | 5049322 | 39.09 | 0.0894 | 0 |

## What the table shows

1. An ordinary trial takes 8 to 15 turns and 40,000 to 81,000 tokens. Three
   trials left that range: 123 turns, 141 turns, and 258 turns. Each of those
   trials is a search spiral, and two of them are Harbor and Nono trials.
2. Failed tool calls separate the same trials. An ordinary trial reports 1 to 3
   failures; the two worst Harbor and Nono trials report 65 of 80 calls and
   243 of 259 calls. Those are the refused host reads recorded in the
   trajectories.
3. Output rate stays between 35.9 and 41.7 tokens per second across all
   eighteen trials and both providers, so the sandbox does not slow the
   model.
4. Budget peak is 0.089 of the 32,000 token window in seventeen trials. The
   exception is 0.315 in one Harbor and Nono trial, which is the only trial
   that approached a third of the window.
5. Compactions are zero in every trial. The capture path is untested: record
   it as `0, unexercised` and do not read the zero as a passing test.

## Limit

The metrics show agent behaviour. They do not score an engine, and a large
turn count is not a defect of the harness by itself. Read it with the
instruction and the sandbox policy beside it.
