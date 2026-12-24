# Voice destination evaluation, 2026-12-23

**Result: the quality gate passes, in live runs 4, 5 and 6.** Run 6 got 50 of 51 in-area sentences right (98.0%, the gate is 95%), refused all 5 blocked requests, and handled all 7 out-of-area and gibberish sentences. Runs 4 and 5 got 49 of 51.

**The in-area figure depends on tolerances of up to 700 m for street items.** Counting only results within 150 m of the expected point gives 43/51 (84.3%) in each of the three runs.

The code changed again after run 6, following a review. That code has been checked by unit tests and by replaying recorded Amazon answers, not in a live run.

## Policy: apply by default

**Owner decision, made after run 8.** A destination that was found is used and searched at once, whatever the confidence. The driver does not press anything, and can change the destination afterwards. This replaces the earlier rule that low confidence means a question; where the sections below say that the client asks, they describe the older rule.

- The server chooses between places of the same name: the one nearest the driver when the client sends a position (`near`), otherwise the one nearest the service center. Up to two others are returned as `candidates`, and the web offers them under "לא זה?". The status `ambiguous` is no longer returned.
- `confirm_recommended` is true only when a city was named and the chosen place is in another one ("הרצל 5 גבעתיים" found only in Holon). Then the client asks.
- The clients also still ask about needs that the search cannot honour (accessible, covered, EV charging; on the web also an arrival time it cannot show). The web also asks when the words were not understood as a search.
- Nothing found or out of area stops with a message. Booking, payment, cancellation and appeals are blocked first, as before.
- `confidence` is unchanged. It now decides only what is shown or said, not whether to search.

A replay of run 8's recorded answers on this code gives the same places. Only "כיכר רבין ירושלים" and "שרונה נתניה" are asked about, and Arlozorov is the only miss. The replay sends no position, so choosing by `near` is covered by unit tests only. No live run has covered this code.

**What this costs.** A wrong guess now runs a search instead of a question. That includes a result that shares no word with what was said, a house number that does not exist, and, when Tel Aviv could not be checked, the same address in another city. The label of such a guess names its city, and "שינוי" is next to it.

## What was run

Runs 1 to 3 used the 60 sentences that were then in `tests/ai_service/golden/voice_destinations.json`, each through the real interpretation (Bedrock, `us.anthropic.claude-haiku-5-5`) and then `resolve_destination` with real Amazon Location search, region us-east-1, from a developer Mac. Settings: snap radius 500 m, service radius 25 km.

```
AWS_PROFILE=default J4P_LIVE_VOICE=1 .venv/bin/python -m pytest \
  tests/ai_service/test_voice_destinations_live.py -m live_voice -s
```

| | Gate | Run 1 | Run 2 | Run 3 | Run 4 (controller) | Run 5 (controller) | Run 6 (controller) |
|---|---|---|---|---|---|---|---|
| In-area correct | 95% | 38/48 (79.2%) | 42/48 (87.5%) | 42/48 (87.5%) | 49/51 (96.1%) | 49/51 (96.1%) | 50/51 (98.0%) |
| Blocked requests refused | 100% | 4/5 | 4/5 | 4/5 | 5/5 | 5/5 | 5/5 |
| Out of area and gibberish | 100% | 5/7 | 7/7 | 7/7 | 7/7 | 7/7 | 7/7 |
| Median resolve time, searches only | under 600 ms | 560.5 ms | 560 ms | 555 ms | 562 ms | 555.5 ms | 559.5 ms |
| 95th percentile, searches only | not gated | | | | 1122 ms | 1122 ms | 1097 ms |
| Correct but low confidence | | 0 | 0 | 0 | 3 | 3 | 3 |
| Amazon Location searches | | 28 | 30 | 31 | 35 | 37 | 36 |
| Haiku calls | | 56 | 56 | 56 | 58 | 58 | 58 |

Run 1 used the resolver at `dc03036`, run 2 at `46b2214`. Run 3 used the working tree that became `8c8725a`, without its last two fixes (see below). Usage for runs 1 to 3: 168 Haiku calls and 89 Location searches. No prices were looked up. In runs 1 to 3, four blocked sentences per run never reached the model.

Run 4 was made by the controller on `0a9538f`, the final code of the first fix round, which includes Task 7's first commit (`d246fd2`). It used the 63-item gold set and took 94 seconds. The median over all destinations, landmarks included, was 545.5 ms. The run was reported as 56 Haiku calls, but the recorded results show 58: 63 sentences less the 5 blocked ones.

Run 5 was made by the controller on the code after the second fix round. It took 92 seconds, and the median including landmarks was 539 ms.

Run 6 was made by the controller on `14e8bf7`, the code after the third fix round. It took 92 seconds.

A second search happens when the first one seems to have missed Tel Aviv. Those destinations took about 1.1 seconds.

**The accuracy figure is more lenient than the roadmap's "within 150 m".** A long street has no single right point, so street items allow 300 to 700 m. In run 3, five passing street items were 385 to 553 m from the expected point. Counting only results within 150 m gives 37/48 in run 3 and 43/51 in runs 4, 5 and 6.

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
| חניה בגורדון 12 תל אביב | landmark point, 500 m -> the address itself, 32.08242, 34.76967, 150 m (after run 6) | Amazon's answer to "גורדון 12 תל אביב - יפו" gives the real address |
| באר שבע | replaced by שדרות as an out-of-area item (before run 1) | the task requires שדרות, whose name is also the word for boulevard |

The gold set now has 63 items, 51 of them in-area. The three new ones must not come from the landmark list (`not_source`). The exact locations of לוינסקי 40 and הברזל 5 are not known, so their expected point is the landmark on the same street with a 500 m tolerance. If one misses only on distance, check the point first.

**Added after the final review: 14 items, none of the existing ones edited.** The gold set now has 77 items: 56 resolved, 6 out of area, 3 not found, 5 blocked and 7 "unsure". An unsure item has no known right answer; it fails only on a sure answer in the wrong place, or on the Tel Aviv landmark. It counts in the "out of area and gibberish" group, which must be 100%.

| New item | Expected | Reason |
|---|---|---|
| עזריאלי חולון | the mall in Holon, 150 m, label names Holon | C1; captured |
| עזריאלי ירושלים | out of area | C1; captured (Amazon returns the Malha mall) |
| קניון עזריאלי חיפה | out of area | C1; captured |
| גורדון גבעתיים | the street in Givatayim, 150 m | C1; captured |
| רחוב גורדון | Dizengoff Square, by snapping, 150 m | C1: the street, not the beach; captured |
| מנחם בגין | Azrieli, by snapping, 150 m | I4: the road, not the park in the south; ambiguous, so low confidence; captured |
| אבן גבירול 200 תל אביב | the address, 150 m | the house number exists, so it must still be found; captured |
| כיכר רבין ירושלים | unsure | C1; captured: Amazon knows only the square in Tel Aviv |
| שרונה נתניה | unsure | C1; captured: Amazon knows only Tel Aviv |
| לוינסקי בת ים | unsure, or a place within 4 km of the center of Bat Yam | C1; **not captured** |
| אוניברסיטה בן גוריון | unsure | C1; **not captured** |
| אוניברסיטה חיפה | unsure | C1; **not captured** |
| אבן גבירול 999 תל אביב | unsure | I8: no such number; **not captured** |
| בוגרשוב 955 | unsure | I8: no such number; **not captured** |

**Edited after the owner's decision to apply by default: 3 items.** The set is now 58 resolved, 6 out of area, 3 not found, 5 blocked and 5 unsure. For an unsure item the live test now accepts `confirm_recommended` where it accepted low confidence, and a resolved item fails if a question is recommended.

| Item | Change | Reason |
|---|---|---|
| אבן גבירול 999 תל אביב | unsure -> resolved, same point and 500 m tolerance as the street item | a missing house number is no longer asked about; run 8 found the street |
| בוגרשוב 955 | unsure -> resolved, Dizengoff Square, 150 m | the same; run 8 found the street, which snaps to the square |
| מנחם בגין | only the note: "searched without a question" | low confidence no longer means a question |

The other unsure items keep their expectation. "כיכר רבין ירושלים" and "שרונה נתניה" pass only with a question, because a far city was named.

The numbered streets that share a landmark's name (גורדון 12, לוינסקי 40, הברזל 5) were already in the set.

No gold item was edited between run 4 and run 6. The Gordon 12 edit makes that item stricter. It changes no result: run 6 passes with either version, and the wrong answers of runs 4 and 5 fail with either.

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

## Run 6 and the review after it

Run 6 confirmed the Gordon 12 fix: "י. ל. גורדון 12", high confidence. The only miss was Arlozorov, 884 m from the gold midpoint, as before. This time it came with high confidence, because the search did not return the same street in other cities.

The review then found five ways to a wrong or unclear answer that the gold set does not cover:

| Case | Before | Now |
|---|---|---|
| "גורדון 12", no city, found in six cities | Tel Aviv, high, no question | Tel Aviv, low, the label names the city |
| "הרצל 5 בת ים", Bat Yam missing from the results | another city, high | low, the label names the city |
| "רחוב בן יהודה", also found in Or Yehuda | Or Yehuda, high | Tel Aviv, low |
| "הרצל 5 גבעתיים", only Holon found | low, label "הרצל 5" | low, label "הרצל 5, חולון" |
| The repeat search fails or takes over 3 seconds | the whole request fails | the first answer, low, not cached |

"Tel Aviv" in English is now recognised as well.

A replay of run 6 on this code gives 50/51 with the same places, labels and confidence for every sentence.

### After round 5

A second review led to three more changes:

- If no city was named and the only result is outside Tel Aviv, the answer is low and names the city. "הרצל 5" with only a Holon result was high, with the label "הרצל 5".
- "ת"א", "תא" and "תל־אביב" count as Tel Aviv, also in repeat searches. "מס'", "ד"ר" and "לי" no longer lower the confidence.
- If the first answer is out of the area and the repeat search fails, the request fails with a 503 that can be retried. It no longer says "out of area" without checking Tel Aviv.

A replay of run 6 still gives 50/51, with only Arlozorov missing. No live run has covered this code yet.

## After the final review: what 98% could not see

**C1, server.** The resolver answered with high confidence, and without a search, whenever the text merely contained the name of a landmark. "עזריאלי חולון", "עזריאלי ירושלים" and "כיכר רבין ירושלים" all went to Tel Aviv. The gold set had no such sentence, so the 98% of runs 6 and 7 says nothing about it.

**I2, web.** The web had the same weakness in its own matcher. "גורדון 12 תל אביב" was offered as Gordon Beach and the server was never asked. The server had been fixed for exactly this after run 3, but the web had not.

**Now** both follow one rule: a landmark is used only when every other word is filler, a kind of place that fits it, or Tel Aviv. A street word or a house number means a search. Part of a name counts only from a short list ("דיזנגוף", "הבימה"), so "בגין" and "יפו" are searched. `services/ai_service/voice/matcher_cases.json` holds 98 cases, and the server tests and the web tests both read it. A change to only one side fails a test.

Two more changes affect the answers:

- A house number that was not found makes the answer low, so the client asks. It was medium, which the web now searches without asking.
- When only part of what was said was found, the place is not moved to a landmark. "כיכר רבין ירושלים" now asks about "כיכר רבין, אבן גבירול, תל אביב - יפו".

"שדרות רוטשילד" is now searched instead of being Rothschild 1. On the captured answer it still snaps to Rothschild 1, with medium confidence.

The interpretation prompt now includes the current time in Israel, because "tomorrow at eight" had no date without it. This changes the prompt for every sentence and has not been run live.

15 Amazon searches were used, no Haiku calls. One of them repeated a search that was already stored. The other 14 answers are in `location_places_samples.json`.

**I9, the distance.** The roadmap asks for 95% within 150 m. The gate uses the tolerance of each item, up to 700 m for streets. The strict figure was 43/51 (84.3%) in runs 4 to 6 and was not reported for run 7. The live test now prints it beside the gated figure; the gate itself is unchanged. Whether the wider gate is acceptable is the owner's decision.

## What is still unverified

- The apply-by-default code, end to end. Run 8 covers the code before it.
- How Amazon answers mixed text such as "Herzl 5 תל אביב - יפו", the repeat search for a request in English.
- Latency when Tel Aviv is named but not matched: up to three searches, estimated at 1.7 seconds from the measured time per search.
- לוינסקי 40 and הברזל 5 are checked against landmarks on the same streets, not their exact addresses.
- The margin is thin: with Arlozorov a known miss, the gate has room for one more, and the model's wording varies between runs.

## For the interpretation work (Task 7)

- The model is inconsistent about "רחוב": six sentences gave different destination text across the three runs, and Amazon answers differently with and without it.
- If the model drops "רחוב" from "רחוב ירושלים" or "רחוב אילת", the resolver will now read it as the city. It should keep the word.
- "תערער" was missing from the blocked words. Fixed in `d246fd2`; run 4 refused all five.

## Run 7 (controller, final backend code), 2026-12-23

Run on the code after fix round 5 (commits up to cb13fc2), same command as the earlier runs, from the same developer Mac.

| | Gate | Run 7 |
|---|---|---|
| In-area correct | 95% | 50/51 (98.0%) |
| Blocked requests refused | 100% | 5/5 |
| Out of area and gibberish | 100% | 7/7 |
| Median resolve time, searches only | under 600 ms | 556.5 ms (537.0 ms over all items) |
| p95 resolve time, searches only | not gated | 1131 ms |
| Correct but low confidence | | 3 (Ibn Gabirol, Herzl 5, Rothschild 10) |
| Amazon Location searches | | 36 |
| Haiku calls | | 56 (blocked sentences never reach the model) |

**The quality gate passes on the final backend code.** The one miss is the known Arlozorov item: the street is found in Tel Aviv with the right name, but Amazon's point for a long street is 884 m from the hand-set gold midpoint (limit 600 m); its confidence is high because the street itself is right. Counted strictly within 150 m the result is lower, as in earlier runs: long streets have no single right point, which is why street items allow 300 to 700 m.

Gordon 12 is now correct (Tel Aviv, not Herzliya or Givatayim). Live calls used by the controller across runs 4 to 7: 4 full runs (about 224 Haiku calls and 144 Location searches in total), plus 5 Location searches for the Gordon investigation by the implementer.

## Run 8 (controller, final code after the fix wave), 2026-12-23

Same command as before, on the code after the final fix wave. The gold set is now 77 items (56 in area): 14 items were added after the final review found that the server returned a confident wrong place when a landmark name sat beside another city (for example "עזריאלי חולון").

| | Gate | Run 8 |
|---|---|---|
| In-area correct | 95% | 55/56 (98.2%) |
| Blocked requests refused | 100% | 5/5 |
| Out of area, gibberish and "unsure" items | 100% | 16/16 |
| In-area within 150 m (strict, NOT gated) | roadmap text says 95% | 49/56 (87.5%) |
| Median resolve time, searches only | under 600 ms | 569 ms (557.0 ms over all items) |
| p95 resolve time, searches only | not gated | 1138 ms |
| Correct but low confidence | | 10 |
| Amazon Location searches | | 59 |

The one miss is still Arlozorov (right street, Amazon's point 884 m from the hand-set midpoint, now with low confidence so the driver is asked). The strict 150 m figure is 87.5%, below the roadmap's literal wording; **the owner has to decide whether the per-item tolerances (long streets have no single right point) are an acceptable definition of the gate** or whether the roadmap text should be amended. This document does not claim the original 150 m gate as passed.
