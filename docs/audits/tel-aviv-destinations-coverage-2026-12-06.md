# Tel Aviv destination coverage audit

Snapshot: 2026-12-06. Source: Tel Aviv Municipality ArcGIS public-lots layer 970, 94 point features. Distances are great-circle meters from the curated destination coordinates to GIS point geometry. Counts are distinct `oid_hof` identifiers. This is a coverage snapshot, not a live occupancy guarantee.

GIS endpoint: https://gisn.tel-aviv.gov.il/ArcGIS/rest/services/WM/IView2WM/MapServer/970/query?where=1%3D1&outFields=oid_hof&returnGeometry=true&outSR=4326&f=geojson

| Destination ID | Latitude | Longitude | 300 m | 500 m | 800 m | 1000 m | Max Jaccard at 800 m | Max Jaccard at 1000 m |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| dizengoff | 32.0777000 | 34.7745000 | 0 | 2 | 3 | 7 | 50.0% (gordon-beach) | 45.5% (rabin) |
| rabin | 32.0807000 | 34.7806000 | 0 | 0 | 4 | 9 | 42.9% (habima) | 50.0% (habima) |
| habima | 32.0728000 | 34.7794000 | 1 | 4 | 6 | 6 | 71.4% (sarona) | 55.6% (sarona) |
| carmel | 32.0687000 | 34.7683000 | 3 | 5 | 10 | 13 | 64.3% (rothschild-1) | 70.6% (rothschild-1) |
| sarona | 32.0719000 | 34.7872000 | 1 | 2 | 6 | 8 | 71.4% (habima) | 55.6% (habima) |
| jaffa | 32.0524000 | 34.7506000 | 0 | 0 | 1 | 2 | 25.0% (hatachana) | 25.0% (hatachana) |
| hatachana | 32.0553000 | 34.7594000 | 0 | 2 | 4 | 8 | 25.0% (jaffa) | 50.0% (blumfield) |
| tel-aviv-port | 32.0964000 | 34.7736000 | 2 | 4 | 5 | 8 | 0.0% (tel-aviv-university) | 10.0% (gordon-beach) |
| medinat-hakikar | 32.0868637 | 34.7898471 | 1 | 3 | 5 | 8 | 37.5% (ichilov) | 35.7% (ichilov) |
| ichilov | 32.0803810 | 34.7901550 | 0 | 1 | 6 | 11 | 37.5% (medinat-hakikar) | 35.7% (medinat-hakikar) |
| azrieli | 32.0747036 | 34.7919705 | 0 | 0 | 6 | 8 | 33.3% (sarona) | 45.5% (sarona) |
| gordon-beach | 32.0831606 | 34.7676192 | 0 | 0 | 3 | 3 | 50.0% (dizengoff) | 25.0% (dizengoff) |
| rothschild-1 | 32.0631234 | 34.7689027 | 2 | 6 | 13 | 16 | 64.3% (carmel) | 70.6% (carmel) |
| levinsky-market | 32.0594465 | 34.7731156 | 1 | 4 | 6 | 11 | 35.7% (rothschild-1) | 42.1% (rothschild-1) |
| blumfield | 32.0500976 | 34.7636999 | 1 | 2 | 4 | 4 | 25.0% (jaffa) | 50.0% (hatachana) |
| menora-mivtachim | 32.0611271 | 34.7913062 | 2 | 4 | 5 | 7 | 10.0% (sarona) | 15.4% (sarona) |
| ramat-aviv-mall | 32.1121687 | 34.7957530 | 0 | 1 | 4 | 8 | 22.2% (expo-tel-aviv) | 66.7% (tel-aviv-university) |
| tel-aviv-university | 32.1123577 | 34.8050129 | 1 | 6 | 10 | 12 | 54.5% (expo-tel-aviv) | 66.7% (ramat-aviv-mall) |
| expo-tel-aviv | 32.1054141 | 34.8084224 | 0 | 1 | 7 | 7 | 54.5% (tel-aviv-university) | 50.0% (ramat-aviv-mall) |
| barzel-20 | 32.1078053 | 34.8385920 | 1 | 2 | 2 | 2 | 0.0% (tel-aviv-university) | 0.0% (tel-aviv-university) |
| shuster-center | 32.1250160 | 34.8014870 | 3 | 5 | 6 | 8 | 6.7% (tel-aviv-university) | 17.6% (tel-aviv-university) |
| menachem-begin-park | 32.0392540 | 34.8028537 | 0 | 0 | 0 | 0 | 0.0% (tel-aviv-university) | 0.0% (tel-aviv-university) |

## Findings

- Menachem Begin Park has no layer-970 lot within 1000 m; it remains a requested destination but public-lot search may return no municipal lot. Private listings are separate and were not measured.
- Pairs above 70% Jaccard at 800 m or 1000 m should be reviewed for redundant geographic coverage. Retain the requested destinations until an alternative landmark is verified.
- Hatikva Market is an alternative to the overlapping Carmel Market / Rothschild 1 coverage. Its OpenStreetMap Nominatim point is 32.0527290, 34.7904375; layer 970 has 0/0/1/3 lots within 300/500/800/1000 m, and its maximum 1000 m Jaccard against the current catalog is 11.1% (Menora Mivtachim). This is a coverage candidate, not a replacement in the requested catalog.
- Nominatim text search cross-checked 13 of 15 new points. Tel Aviv Port and Bloomfield were within 309 m and 278 m of the returned OSM feature center; the other 11 matched their exact returned center. Shuster Center did not resolve by English query, but a separate published point (32.12504, 34.80137) is near the catalog point. Menachem Begin Park did not resolve by English query; GeoNames places the park at 32.04205, 34.80268, about 311 m north of the catalog point. The park is an area, so the chosen search point needs visual review of the intended entrance.
- The first seven destination coordinates retain their pre-change values for behavior compatibility.

Nominatim search API: https://nominatim.org/release-docs/latest/api/Search/

Shuster Center corroboration: https://israel.worldplaces.me/shopping-malls-in-tel-aviv/53406416-mrkz-wvstr-shuster-center.html

Menachem Begin Park corroboration: https://www.geonames.org/8427203/parq-menahem-begin.html
