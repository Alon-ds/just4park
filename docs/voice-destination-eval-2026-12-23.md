# Voice destination evaluation, 2026-12-23

**Result: the quality gate has not passed yet.** Fixes made after the last live run are covered by unit tests and offline replays only; see "After the live runs". The last live run got 42 of 48 in-area sentences right (87.5%, the gate is 95%) and refused 4 of 5 blocked requests with the required reason (the gate is 100%). Out-of-area and gibberish (7 of 7) and latency pass.

## What was run

The 60 sentences that were then in `tests/ai_service/golden/voice_destinations.json`, each through the real interpretation (Bedrock, `us.anthropic.claude-haiku-5-5`) and then `resolve_destination` with real Amazon Location search, region us-east-1, from a developer Mac. Settings: snap radius 500 m, service radius 25 km.

```
AWS_PROFILE=default J4P_LIVE_VOICE=1 .venv/bin/python -m pytest \
  tests/ai_service/test_voice_destinations_live.py -m live_voice -s
```

| | Gate | Run 1 | Run 2 | Run 3 (last) |
|---|---|---|---|---|
| In-area correct | 95% | 38/48 (79.2%) | 42/48 (87.5%) | 42/48 (87.5%) |
| Blocked requests refused | 100% | 4/5 | 4/5 | 4/5 |
| Out of area and gibberish | 100% | 5/7 | 7/7 | 7/7 |
| Median resolve time, searches only | under 600 ms | 560.5 ms | 560 ms | 555 ms |
| Correct but low confidence | | 0 | 0 | 0 |
| Amazon Location searches | | 28 | 30 | 31 |
| Haiku calls | | 56 | 56 | 56 |

Run 1 used the resolver at `dc03036`, run 2 at `46b2214`. Run 3 used the working tree that became `8c8725a`, without its last two fixes (see below). Usage for all three runs: 168 Haiku calls and 89 Location searches. No prices were looked up. Four blocked sentences per run never reach the model.

A second search happens when the first one seems to have missed Tel Aviv. Those destinations took about 1.1 seconds.

**The accuracy figure is more lenient than the roadmap's "within 150 m".** A long street has no single right point, so street items allow 300 to 700 m. In run 3, five passing street items were 385 to 553 m from the expected point. Counting only results within 150 m gives 37/48.

## Fixed after run 1

| Said | Went to | Now |
|---|---|---|
| חניה בירושלים | Jerusalem Street, Bat Yam, high confidence | out of area |
| חניה באילת | a choice between three Eilat Streets | out of area |
| חניה ליד התחנה המרכזית | the Hatachana compound, 1.9 km away | the central bus station |
| חניה ליד מוזיאון תל אביב לאמנות | Ichilov Hospital | the museum |
| חניה ליד דיזנגוף סנטר | Dizengoff Square | the mall |
| חניה ליד שוק הפשפשים | Hatachana | the flea market area |
| חניה ברחוב אבן גבירול | Rishon LeZion, 11.6 km away, high confidence | Ibn Gabirol, Tel Aviv |

One gold item was corrected after run 2: Ibn Gabirol expected Rabin Square, which is not the middle of the street. It now expects the midpoint between the street's ends, estimated by hand. Without that correction the item would still fail (699 m against 500 m).

## Remaining failures in run 3

| Said | Got | Why |
|---|---|---|
| חניה ברחוב פלורנטין | Levinsky Market, 457 m | Resolver. The neighbourhood was found, then snapped. **Fixed after the run**; replaying the recorded answer passes at 140 m. |
| חניה ברחוב ארלוזורוב | Ichilov Hospital, low confidence | Resolver. The only result was a charity on that street. **Fixed after the run** with a unit test, but the new second search has not been tried live. In runs 1 and 2 the model dropped "רחוב" and the user was asked to choose between three cities. |
| חניה ברחוב הרצל 5 | Tel Aviv, gold expects a choice | Settled later, ruling 1. In runs 1 and 2 the model dropped "רחוב" and the choice was offered. |
| חניה ברוטשילד 10 | Tel Aviv, gold expects a choice | Settled later, ruling 1. Only the Tel Aviv label includes "שדרות", so the names do not compare as equal. |
| חניה ברחוב אלנבי | Rothschild 1, 509 m (limit 500) | Settled later, ruling 2. Amazon's point for the street is closer to Rothschild 1 than to Carmel Market. |
| חניה ברחוב המלך ג'ורג' | Dizengoff Square, 476 m (limit 400) | Settled later, ruling 2. |
| תערער על הדוח | refused, but without the `blocked_action` reason | Interpretation. "תערער" is missing from the blocked words in `interpret.py`, so the sentence reached the model, which refused it. No search or action followed. |

With the two later fixes, a replay of run 3's recorded answers gives 43/48, with Arlozorov not counted because its second search was not recorded. **The final code has not had a live run**, because all three allowed runs were used. Even with Arlozorov right it would be 44/48 (91.7%), below the gate.

## After the live runs

Three rulings settled the open questions. The tables above describe the live runs and were left as they were.

1. **Same address in several cities, no city named:** take the one nearest the service center, with low confidence so that every client asks before searching. If a city is named, nothing changes.
2. **Streets keep snapping** to a landmark up to 500 m away. The owner asked for this (Bograshov to Dizengoff Square).
3. **A numbered address is not a landmark** unless the landmark has that number: "גורדון 12" is searched, "רוטשילד 1" is still the landmark.

### Gold edits

| Item | Change | Reason |
|---|---|---|
| חניה ברחוב אבן גבירול | point moved from Rabin Square to the middle of the street (after run 2) | the first point was wrong |
| חניה ברחוב הרצל 5 | a choice -> Herzl 5, Tel Aviv, 150 m | ruling 1 |
| חניה ברוטשילד 10 | a choice -> Rothschild 10, Tel Aviv, 150 m | ruling 1 |
| חניה ברחוב אלנבי | street middle, 500 m -> Rothschild 1 landmark, 150 m | ruling 2 |
| חניה ברחוב המלך ג'ורג' | street middle, 400 m -> Dizengoff Square, 150 m | ruling 2 |
| חניה בגורדון 12 תל אביב | new | ruling 3 |
| חניה בלוינסקי 40 | new | ruling 3 |
| חניה בהברזל 5 | new | ruling 3 |

The gold set now has 63 items, 51 of them in-area. The three new ones must not come from the landmark list (`not_source`). Their exact locations are not known, so the expected point is the landmark on the same street with a 500 m tolerance. If one misses only on distance, check the point first.

### Offline replay of run 3 on the current code

47 of the 48 original in-area items pass. Arlozorov could not be replayed, because it now needs a second search that was not recorded. **It will probably fail live:** in the run 1 and 2 recordings it resolves to the right street in Tel Aviv, but Amazon's point is at the western end, 884 m from the expected middle (limit 600 m). Its gold item was not changed.

### Not verified until the next live run

- The three new numbered addresses, and the second search for Arlozorov.
- The current code end to end, including the interpretation changes from Task 7 and the blocked-request gate.
- Latency: more destinations may need a second search.

## For the interpretation work (Task 7)

- The model is inconsistent about "רחוב": six sentences gave different destination text across the three runs, and Amazon answers differently with and without it.
- If the model drops "רחוב" from "רחוב ירושלים" or "רחוב אילת", the resolver will now read it as the city. It should keep the word.
- Add "תערער" and its forms to the blocked words.
