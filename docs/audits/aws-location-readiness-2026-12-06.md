# Amazon Location readiness — 2026-12-06

## Local verification

| Check | Result |
| --- | --- |
| Host Python SDK | `boto3 1.44.16`, `botocore 1.44.16` installed in `.venv`; both include `geo-routes` and `geo-places` service models. |
| Running public-lots service | No explicit AWS/provider environment overrides. Defaults: `AWS_REGION=us-east-1`, `SEARCH_V2_ROUTING_ENABLED=false`, `ROUTING_PROVIDER=amazon_location_routes_v2`, `AMAZON_PLACES_ENABLED=false`, `GEOCODING_PROVIDER=disabled`, `PUBLIC_LOT_FORECASTS_ENABLED=false`, `PREDICTION_MODE=disabled`. |
| Credential availability | AWS CLI reports: `Your session has expired. Please reauthenticate using 'aws login'.` Boto3 cached-login expiry is `2026-12-02 21:58:48+00:00`. Do not use this session for provider calls. |
| IAM permission | Not verified: expired credentials prevent `sts:GetCallerIdentity` and policy evaluation. No permissions are inferred from the installed SDK. |
| Provider request | None made as part of this audit. |

## Required opt-in configuration

Server-side environment only; never put AWS credentials in Vite or browser code:

```text
AWS_REGION=us-east-1
SEARCH_V2_ROUTING_ENABLED=true
ROUTING_PROVIDER=amazon_location_routes_v2
AMAZON_PLACES_ENABLED=true
GEOCODING_PROVIDER=amazon_places_v2
```

`PREDICTION_MODE` must remain `disabled` until the existing real-data release gate and model registration both pass. Do not set `PREDICTION_RELEASE_GATE_PASSED` as a substitute for validation.

## IAM actions to verify

Grant only the actions used by the backend role and region. The current code paths require:

- Routes: `geo-routes:CalculateRoutes`.
- Places: `geo-places:Autocomplete`, `geo-places:Geocode`, `geo-places:GetPlace`, and `geo-places:ReverseGeocode`.
- If matrix routing is implemented later: `geo-routes:CalculateRouteMatrix`.

Use a newly authenticated profile or workload identity, then verify caller identity and the effective policy before enabling flags. Keep permissions scoped to the chosen region and account policy. IAM remains unverified until that check is performed with fresh credentials.

## Request volume and budget

The current route shortlist is capped at 10 lots. One Search V2 with origin can use up to 10 car routes (origin to each lot) and 10 pedestrian routes (each lot to destination). The separate origin-to-destination arrival calculation adds one car route. Budget for **20 route calls per search** when Search V2 alone is counted, or **21** when the UI also calculates the direct ETA. The configured process-local daily cap is 2,000 route requests, giving a hard theoretical ceiling of 100 Search V2 searches/day (or 95 search-plus-direct-ETA journeys/day) per process if every candidate is routed. The 100/user/minute cap and four concurrent requests are also process-local; replicas multiply those limits. These are request limits, not a shared account-wide billing guard.

Places autocomplete is debounced by 350 ms in the frontend, but there is currently no server-side Places budget. Each completed suggestion request can be billable; selecting a result adds one `GetPlace`, while typed-address confirmation adds one `Geocode`. A 5–10-character query entered slowly can produce several autocomplete calls. Add per-user and account-level limits before opening the provider to broad traffic.

Route matrix can reduce request overhead to roughly one car matrix plus one pedestrian matrix for the 10-candidate shortlist. It does **not** reduce route-calculation billing: AWS charges each origin-destination cell, so the matrices still calculate 10 + 10 routes. The direct point-to-point arrival route remains a separate calculation. Matrix support is documented but is not implemented in this branch.

AWS currently lists a temporary Free Tier allowance of 10,000 Places Autocomplete/Suggest Label calls and 20,000 Geocode/ReverseGeocode/GetPlace Core calls per month for three months, plus 10,000 Routes calculations/month for three months. These are temporary allowances, not a steady-state budget. Places has Label, Core, Advanced, and Stored pricing buckets; basic Autocomplete may use Label, while `GetPlace`, Geocode, and ReverseGeocode use Core under the current request fields. Results from Label/Core cannot be stored permanently; use Stored intent/pricing if future product requirements persist provider results. Route matrix billing is per matrix cell. Check the account's current regional price and free-tier eligibility before authorization.

## Owner actions

1. Reauthenticate with `aws login` or provide the approved workload identity. Do not paste credentials into chat or repository files.
2. Verify caller account, `us-east-1` policy permissions, service quotas, and billing alarms for the four Places actions and `CalculateRoutes`.
3. Approve a small provider-call budget and expected daily search volume; the Places path currently needs a budget implementation before production use.
4. Only after approval, set the server-side flags above and exercise one Autocomplete, one resolve, one Geocode, and one route request while checking provider usage and spend.
5. Keep the synthetic demo flags separate from real provider settings; never enable real calls by copying a demo environment.

## References

- [Amazon Location Places APIs](https://docs.aws.amazon.com/location/latest/developerguide/places.html)
- [Places pricing and storage tiers](https://docs.aws.amazon.com/location/latest/developerguide/places-pricing.html)
- [Places quotas](https://docs.aws.amazon.com/location/latest/developerguide/places-quota-usage.html)
- [Routes API overview](https://docs.aws.amazon.com/location/latest/developerguide/routes.html)
- [CalculateRouteMatrix API and cell limits](https://docs.aws.amazon.com/location/latest/APIReference/API_CalculateRouteMatrix.html)
- [Routes pricing](https://docs.aws.amazon.com/location/latest/developerguide/routes-pricing.html)
- [Amazon Location pricing and temporary Free Tier](https://aws.amazon.com/location/pricing/)
