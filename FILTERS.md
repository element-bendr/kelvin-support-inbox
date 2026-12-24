# Filter test report

[Overview](README.md) · [Test source](sorter.test.js) · [Generated decisions](docs/results.json)

## Expected and observed queue

The expected order comes from the take-home brief. The automated comparison checks both pile and ID at every position. Each of the 24 messages occurs once.

| Priority | Expected | Observed | Observed order |
|---|---:|---:|---|
| 1 Safety | 1 | 1 | m11 |
| 2 Visit due today | 3 | 3 | m01, m07, m15 |
| 3 Serious complaint | 2 | 2 | m03, m20 |
| 4 Act before a visit | 1 | 1 | m13 |
| 5 Needs a look | 0 | 0 | — |
| 6 Visit status | 11 | 11 | m05, m12, m22, m17, m19, m24, m09, m04, m10, m14, m21 |
| 7 Refunds, documents, installation | 4 | 4 | m02, m08, m18, m23 |
| 8 Vendors and sales | 2 | 2 | m06, m16 |

The suite compares complete results across 50 shuffled inputs. The same-day thread stays together. The second message about SR-40099 follows the first even though other requests arrived between them.

## Draft audit

Seven scheduled replies and two follow-ups cover 9 of 24 messages (37.5%). This measures draft eligibility on invented data. It does not estimate time saved or accuracy on future mail.

| Email | Exact ticket | Language | Observed fact |
|---|---|---|---|
| m05 | SR-40087 | English | 12 December, 14:00-17:00 |
| m09 | SR-40155 | English | 15 December, 10:00-13:00 |
| m12, m22 | SR-40099 | English | 12 December, 10:00-13:00 |
| m17 | SR-40144 | English | 12 December, 14:00-17:00 |
| m19 | SR-40118 | English | 13 December, 10:00-13:00 |
| m24 | SR-40133 | Hinglish | 14 December, 14:00-17:00 |
| m04 | SR-40130 | Hinglish | No technician assigned, no confirmed date |
| m10 | SR-40102 | English | Awaiting a part, no confirmed date |

All nine show the export time of 7:00 am, 11 December. Each has two separate reviewer checks, “Confirm the sender owns this ticket” and “Check the ticket hasn't changed”. The other 15 emails have no draft. In particular, m14 has a partial reference and m21 has a missing ticket. Both say “look up ticket”.

## Additional automated examples

| Input or condition | Observed result |
|---|---|
| Merry Xmas! Spread some cheer: 50% off Codex training, book a demo | 8 |
| URGENT!!! Our platform will cut your ticket volume by 60% | 8 |
| Merry Xmas to the whole team | 5 |
| Merry Xmas, my geyser is sparking | 1 |
| Burning through your support budget? Book a demo | 1, accepted false alarm |
| Status question with burning smell | 1 |
| Same-day status with no separator in the ticket | 2 |
| Reschedule a future visit | 4 |
| Demo pitch with an order number | 5 |
| Status on a closed ticket or one awaiting documents | 5 |
| Status plus separate cancellation on the same ticket | Both drafts withheld |

The output check removes separators and looks for the fixture’s full phone and Aadhaar-style numbers in both pages and JSON. It also compares JSON against the sorter. This check covers the supplied numbers only. HTML escaping is implemented in the renderer but has no dedicated injection test.

## Manual Firefox checks

Open both generated pages directly from disk. These observations are separate from the Node suite.

1. Expand all in the inbox. All 24 entries appeared in the order above, with nine draft panels. Dates, slots and the two Hinglish replies matched the table.
2. Enter “sparking” in the playground. Safety appeared first. The safety field was read-only.
3. Enter “status” and select a same-day ticket. The result moved from pile 6 to pile 2.
4. Enter “zebra” and add it to complaint words. The result changed to pile 3. Reset restored the default visit question and pile 6 after a fix to reset timing.

## Remaining coverage

Try misspellings, multilingual variants, forwarded threads, competing requests, interleaved same-day tickets and unusual number formats before expanding use. Compare against decisions from a human reviewer on a separate anonymized sample. Track missed hazards, incorrect drafts and review workload separately.
