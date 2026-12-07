# Parking tariff source collection — 2026-12-07

## Scope and method

This is an evidence snapshot of ten existing `public_lots` records. Lot IDs and
municipal GIS `code_achoza` values were matched by the existing `tlv_{source_id}`
convention and checked against each source's displayed name and address. The
GIS layer returned 94 features; its `UniqueId` snapshot time was
2026-12-07 18:23:06 Asia/Jerusalem and its per-record `date_import` field was
null. Operator-page observations were read on 2026-12-07. The full source-level
observations are preserved separately in
`tariff-source-observations-2026-12-07.csv`.

The recovered lot database was queried read-only. Its 145 lot rows had zero
verified numeric tariffs and zero verified rates eligible for calculation.
The existing all-lot inventory is
`tariff-coverage-2026-12-07.csv`; it remains the full coverage report. No source
observation was written to a production or historical database.

## Ten-lot sample

| Lot ID | Area | Evidence classification | Why no exact quote is enabled |
| --- | --- | --- | --- |
| `tlv_13` | Golda, Habima/Azrieli | Conflicting | GIS lists ILS 16 plus quarter-hour increments and ILS 24 evening entry; operator page lists ILS 24 hourly and ILS 36 evening entry. |
| `tlv_42` | Culture Hall, Habima | Conflicting | GIS lists ILS 16 plus quarter-hour increments and ILS 24 night entry; operator page lists ILS 24 hourly and ILS 36 night entry. |
| `tlv_11` | Tel Nordau, Dizengoff area | Conflicting | GIS and operator hourly/night tariffs differ; published resident discounts differ as well. |
| `tlv_23` | Factory of Lottery, Sarona | Identity conflict | GIS address is Leonardo da Vinci 6; operator page says Leonardo da Vinci 5. The prices also differ. |
| `tlv_170` | Rothschild Edge of Boulevard | Conflicting | GIS quarter-hour and night-entry amounts differ from the operator page. |
| `tlv_22` | The Station, near HaTachana | Conflicting | GIS lists ILS 24 per 24-hour entry; operator page lists ILS 36 per 24-hour entry. |
| `tlv_48` | Carmel 1, Carmel Market | Conflicting | GIS quarter-hour/day tariff differs from the operator hourly/night tariff. |
| `tlv_66` | Sheraton, Tel Aviv Port | Conflicting | GIS and operator daytime/night prices differ; resident discounts also differ. |
| `tlv_21` | Arlozorov Park and Ride | Conflicting | GIS lists ILS 24 per 24-hour entry; operator page lists ILS 36 per 24-hour entry. |
| `tlv_19` | Solalim, Azrieli area | Published but incomplete | GIS has a day/night schedule, but no exact official operator page was matched and the effective date is absent. |

**Result: 0/10 verified and calculable.** Nine records have separate municipal
GIS and operator-page observations preserved; Solalim has a municipal GIS
observation only. These are source conflicts and evidence gaps, not a license to
choose the newest value. The tariff resolver now abstains when concurrently
effective verified observations from different sources disagree.

## Other requested areas

Givon was checked separately. The Central Park operator page publishes multiple
time- and payment-method-dependent rates and states that the entrance tariff
controls. Ahuzot's Givon project page identifies Tel Aviv Parking as operator.
The current GIS layer and the recovered `public_lots` database have no matching
Givon/Aranya lot record, so no stable application lot ID can be assigned and it
is not counted among the ten existing rows. Do not create a placeholder ID.

The other requested areas are represented by Golda/Culture Hall, Tel Nordau,
The Station, Rothschild, Solalim and Carmel 1, and Sheraton. Givon and any
additional Central Park lots need an explicit inventory identity before they
can be priced by Search V2.

## Common missing evidence

- Exact current entrance-sign price and operator confirmation for the GIS/page
  conflicts.
- Per-tariff effective-from and effective-until dates. The GIS `date_import`
  value was null; the operator pages do not establish an effective date for
  every row.
- Whether listed prices include all applicable taxes and fees; the pages do not
  state a tax treatment in the tariff summaries reviewed.
- Whether discounts apply to this specific user and stay, and exact discount
  caps/eligibility. Resident discounts cannot be applied without eligibility
  proof and complete rules.
- Matching stable GIS and operator IDs for the Factory of Lottery address
  discrepancy and the Givon inventory gap.
- Holiday-specific schedules and applicable calendar definitions where not
  stated explicitly.

## Source notes

- The [municipal parking page](https://www.tel-aviv.gov.il/Residents/Transportation/Pages/Parking.aspx)
  states that Ahuzot tariffs changed from 2026-08-01 and that rates and resident
  discounts are published at each lot. It directs users to follow posted signs.
- The [Ahuzot tariff information page](https://www.ahuzot.co.il/Parking/All/default.aspx)
  says the entrance sign is controlling and website information is informational
  and non-binding.
- The [municipal GIS layer metadata and query endpoint](https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/IView2/MapServer/970)
  exposes the lot codes, names, addresses, tariff text and import timestamp.
- The [Central Park Givon page](https://centralpark.co.il/parking/46-%D7%90%D7%A8%D7%A0%D7%99%D7%94-32%D7%AA%D7%9C%D7%90%D7%91%D7%99%D7%91%D7%99%D7%A4%D7%95)
  lists time- and payment-dependent rates and also says the posted lot tariff
  controls.
- The [Ahuzot Givon project page](https://www.ahuzot.co.il/Projects/ProjectDetails/?ID=504&dep=1)
  identifies Tel Aviv Parking as operator; it does not supply a current tariff.

## Decision

Do not populate verified production tariffs from these observations. Store both
source records as unverified evidence after an explicit stable operator and lot
identity is available. Keep all affected quote totals null until an operator or
on-site confirmation resolves each conflict and the missing rules are recorded.
