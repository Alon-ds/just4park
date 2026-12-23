# Voice destination evaluation, 2026-12-23

**Result: the quality gate passes, as of live run 4.** That run got 49 of 51 in-area sentences right (96.1%, the gate is 95%), refused all 5 blocked requests, and handled all 7 out-of-area and gibberish sentences. The resolver changed again after run 4, for one of the two misses. That change has unit tests but no live run.

## What was run

Runs 1 to 3 used the 60 sentences that were then in `tests/ai_service/golden/voice_destinations.json`, each through the real interpretation (Bedrock, `us.anthropic.claude-haiku-5-5`) and then `resolve_destination` with real Amazon Location search, region us-east-1, from a developer Mac. Settings: snap radius 500 m, service radius 25 km.

```
AWS_PROFILE=default J4P_LIVE_VOICE=1 .venv/bin/python -m pytest \
  tests/ai_service/test_voice_destinations_live.py -m live_voice -s
```

| | Gate | Run 1 | Run 2 | Run 3 | Run 4 (controller) |
|---|---|---|---|---|---|
| In-area correct | 95% | 38/48 (79.2%) | 42/48 (87.5%) | 42/48 (87.5%) | 49/51 (96.1%) |
| Blocked requests refused | 100% | 4/5 | 4/5 | 4/5 | 5/5 |
| Out of area and gibberish | 100% | 5/7 | 7/7 | 7/7 | 7/7 |
| Median resolve time, searches only | under 600 ms | 560.5 ms | 560 ms | 555 ms | 562 ms |
| Correct but low confidence | | 0 | 0 | 0 | 3 |
| Amazon Location searches | | 28 | 30 | 31 | 35 |
| Haiku calls | | 56 | 56 | 56 | 58 |

Run 1 used the resolver at `dc03036`, run 2 at `46b2214`. Run 3 used the working tree that became `8c8725a`, without its last two fixes (see below). Usage for runs 1 to 3: 168 Haiku calls and 89 Location searches. No prices were looked up. In runs 1 to 3, four blocked sentences per run never reached the model.

Run 4 was made by the controller on `0a9538f`, the final code of the first fix round, which includes Task 7's first commit (`d246fd2`). It used the 63-item gold set and took 94 seconds. The median over all destinations, landmarks included, was 545.5 ms. The run was reported as 56 Haiku calls, but the recorded results show 58: 63 sentences less the 5 blocked ones.

A second search happens when the first one seems to have missed Tel Aviv. Those destinations took about 1.1 seconds.

**The accuracy figure is more lenient than the roadmap's "within 150 m".** A long street has no single right point, so street items allow 300 to 700 m. In run 3, five passing street items were 385 to 553 m from the expected point. Counting only results within 150 m gives 37/48 in run 3 and 43/51 in run 4.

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

With the two later fixes, a replay of run 3's recorded answers gives 43/48, with Arlozorov not counted because its second search was not recorded. At that point the gate was still out of reach: 44/48 (91.7%) at best.

## Decisions after run 3

The two open decisions were ruled on by the controller, along with a third point.

1. **D1, same address in several cities and no city named:** take the one nearest the service center, with low confidence and a confirmation in the client before searching. Since run 4 the label also names the city ("הרצל 5, תל אביב - יפו"), so the question says which one. If a city is named, nothing changes.
2. **D2, streets keep snapping** to a landmark up to 500 m away. The owner asked for this (Bograshov to Dizengoff Square).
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

No gold item was edited after run 4.

## Run 4: the two misses

**חניה בגורדון 12 תל אביב: the resolver was wrong, not the gold point.** Amazon returned five "גורדון 12" addresses, in Givatayim, Bnei Brak, Holon, Kiryat Ono and Ramat HaSharon, and none in Tel Aviv. The resolver took Givatayim (32.07625, 34.80803), 3.9 km from the expected point, with low confidence and the label "גורדון 12", which hid the city. Changed after the run:

- When Tel Aviv is named and no result there matches, the resolver searches again without the house number ("גורדון תל אביב"). A matching street in Tel Aviv now beats the right number in another city, with medium confidence at most.
- If that finds nothing either, the label names the other city ("גורדון 12, גבעתיים"), so the confirmation is honest.

It is not known what Amazon returns for "גורדון תל אביב", so whether this item now passes needs a live run.

**חניה ברחוב ארלוזורוב: a known miss.** The right street in Tel Aviv is found, with low confidence because other cities have one too. It is a long street, and Amazon's point is at the western end, 884 m from the gold midpoint (limit 600 m). The gold item stays as it is. The gate allows 2 misses out of 51, so with this one there is room for one more.

Correct with low confidence: אבן גבירול, הרצל 5 and רוטשילד 10, all because of decision D1.

## What is still unverified

- The changes made after run 4. A replay of run 4's recordings still gives 49 correct, with Gordon 12 undetermined.
- Any interpretation change made after `d246fd2`.
- The three numbered addresses were tried live only once. לוינסקי 40 (77 m from the expected point) and הברזל 5 (290 m) came back as Tel Aviv addresses, but the expected points are landmarks on the same streets, not the exact addresses.
- The margin is thin: one miss more than the two in run 4 fails the gate, and the model's wording varies between runs.

## For the interpretation work (Task 7)

- The model is inconsistent about "רחוב": six sentences gave different destination text across the three runs, and Amazon answers differently with and without it.
- If the model drops "רחוב" from "רחוב ירושלים" or "רחוב אילת", the resolver will now read it as the city. It should keep the word.
- "תערער" was missing from the blocked words. Fixed in `d246fd2`; run 4 refused all five.
