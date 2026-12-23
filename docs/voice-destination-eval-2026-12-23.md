# Voice destination evaluation, 2026-12-23

**Result: the quality gate passes, in live runs 4 and 5.** Both got 49 of 51 in-area sentences right (96.1%, the gate is 95%), refused all 5 blocked requests, and handled all 7 out-of-area and gibberish sentences. Run 5 also exposed a wrong answer for "גורדון 12 תל אביב", which was fixed afterwards and tested on real Amazon answers, but not in a full live run.

## What was run

Runs 1 to 3 used the 60 sentences that were then in `tests/ai_service/golden/voice_destinations.json`, each through the real interpretation (Bedrock, `us.anthropic.claude-haiku-5-5`) and then `resolve_destination` with real Amazon Location search, region us-east-1, from a developer Mac. Settings: snap radius 500 m, service radius 25 km.

```
AWS_PROFILE=default J4P_LIVE_VOICE=1 .venv/bin/python -m pytest \
  tests/ai_service/test_voice_destinations_live.py -m live_voice -s
```

| | Gate | Run 1 | Run 2 | Run 3 | Run 4 (controller) | Run 5 (controller) |
|---|---|---|---|---|---|---|
| In-area correct | 95% | 38/48 (79.2%) | 42/48 (87.5%) | 42/48 (87.5%) | 49/51 (96.1%) | 49/51 (96.1%) |
| Blocked requests refused | 100% | 4/5 | 4/5 | 4/5 | 5/5 | 5/5 |
| Out of area and gibberish | 100% | 5/7 | 7/7 | 7/7 | 7/7 | 7/7 |
| Median resolve time, searches only | under 600 ms | 560.5 ms | 560 ms | 555 ms | 562 ms | 555.5 ms |
| Correct but low confidence | | 0 | 0 | 0 | 3 | 3 |
| Amazon Location searches | | 28 | 30 | 31 | 35 | 37 |
| Haiku calls | | 56 | 56 | 56 | 58 | 58 |

Run 1 used the resolver at `dc03036`, run 2 at `46b2214`. Run 3 used the working tree that became `8c8725a`, without its last two fixes (see below). Usage for runs 1 to 3: 168 Haiku calls and 89 Location searches. No prices were looked up. In runs 1 to 3, four blocked sentences per run never reached the model.

Run 4 was made by the controller on `0a9538f`, the final code of the first fix round, which includes Task 7's first commit (`d246fd2`). It used the 63-item gold set and took 94 seconds. The median over all destinations, landmarks included, was 545.5 ms. The run was reported as 56 Haiku calls, but the recorded results show 58: 63 sentences less the 5 blocked ones.

Run 5 was made by the controller on the code after the second fix round. It took 92 seconds, and the median including landmarks was 539 ms.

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

No gold item was edited after run 4 or run 5. Real data now shows that the Gordon 12 point is sound: the address, "י. ל. גורדון 12, תל אביב - יפו" (32.08242, 34.76967), is 210 m from it, inside the 500 m tolerance.

## Run 4: the two misses

**חניה בגורדון 12 תל אביב: the resolver was wrong, not the gold point.** Amazon returned five "גורדון 12" addresses, in Givatayim, Bnei Brak, Holon, Kiryat Ono and Ramat HaSharon, and none in Tel Aviv. The resolver took Givatayim (32.07625, 34.80803), 3.9 km from the expected point, with low confidence and the label "גורדון 12", which hid the city. Changed after the run:

- When Tel Aviv is named and no result there matches, the resolver searches again without the house number ("גורדון תל אביב"). A matching street in Tel Aviv now beats the right number in another city, with medium confidence at most.
- If that finds nothing either, the label names the other city ("גורדון 12, גבעתיים"), so the confirmation is honest.

Run 5 showed that this was not enough. See the next section.

**חניה ברחוב ארלוזורוב: a known miss.** The right street in Tel Aviv is found, with low confidence because other cities have one too. It is a long street, and Amazon's point is at the western end, 884 m from the gold midpoint (limit 600 m). The gold item stays as it is. The gate allows 2 misses out of 51, so with this one there is room for one more.

Correct with low confidence: אבן גבירול, הרצל 5 and רוטשילד 10, all because of decision D1.

## Run 5: why Gordon 12 got worse

The misses were the same two. Arlozorov was unchanged, but Gordon 12 went to a neighbourhood in Herzliya, 11.6 km away, with medium confidence.

**Cause.** The second search, "גורדון תל אביב", returned five places, none of them in the city of Tel Aviv. One was labelled `גורדון, הרצליה, תל אביב, ישראל` (District, 32.15983, 34.85075). Here "תל אביב" is the administrative district and the city is Herzliya. The resolver looked for "תל אביב" anywhere in the label, so it counted this as a full match in Tel Aviv. Only the missing house number kept the confidence at medium instead of high.

**The address was there all along.** Amazon spells the city "תל אביב - יפו". Searching "גורדון 12 תל אביב - יפו" returns "י. ל. גורדון 12" as the first result, while "גורדון 12 תל אביב" returns five other cities.

**Changed:**

- The city is read from its own place in the label, and the district is ignored.
- If the user says Tel Aviv and the result is in another city, confidence is always low and the label names that city. A match in Tel Aviv always wins.
- Repeat searches use Amazon's spelling: first with the house number, then the street alone.

On the captured answers, "גורדון 12 תל אביב" now gives "י. ל. גורדון 12" with high confidence. Tel Aviv also has an "אהרון דוד גורדון 12" about 500 m away; the resolver follows Amazon's order and does not ask.

This investigation used 5 Amazon searches and no Haiku calls. The answers are stored in `tests/ai_service/fixtures/location_places_samples.json`.

## What is still unverified

- The code after run 5, end to end. A replay of run 5's recordings gives 49 correct without Gordon 12, whose new search was not in the recording; its captured answers pass in the unit tests.
- The new city spelling was tried live only for Gordon and Ibn Gabirol. "רחוב הרצל 5" and "רחוב ארלוזורוב" may also need the repeat search.
- Latency when Tel Aviv is named but not matched: up to three searches, estimated at 1.7 seconds from the measured time per search.
- לוינסקי 40 and הברזל 5 are checked against landmarks on the same streets, not their exact addresses.
- The margin is thin: with Arlozorov a known miss, the gate has room for one more, and the model's wording varies between runs.

## For the interpretation work (Task 7)

- The model is inconsistent about "רחוב": six sentences gave different destination text across the three runs, and Amazon answers differently with and without it.
- If the model drops "רחוב" from "רחוב ירושלים" or "רחוב אילת", the resolver will now read it as the city. It should keep the word.
- "תערער" was missing from the blocked words. Fixed in `d246fd2`; run 4 refused all five.
