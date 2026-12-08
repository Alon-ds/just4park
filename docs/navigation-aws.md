# Amazon Location route estimates

The public lots service calls Amazon Location Routes v2 using its normal AWS credential chain. No AWS key is sent to the browser. Set `AWS_REGION` to a supported region; the verified development account uses `us-east-1`.

The runtime identity needs `geo-routes:CalculateRoutes` on `arn:aws:geo-routes:us-east-1::provider/default`. Give this permission to the deployed service role or instance profile. Terminal credentials alone do not grant the deployed service access.

The endpoint `POST /v1/navigation/driving-eta` requires an authenticated user. With no explicit departure time, it sends `DepartNow=true` and `UseTrafficData`; a deliberately scheduled trip sends `DepartureTime` instead. It returns a duration and arrival time in UTC. The search screen defaults to departure now and explicit recalculation fetches a fresh estimate. No traffic-free comparison is requested. Each click on Calculate Arrival requests a fresh browser location and then calls this endpoint through FastAPI. The user may override the arrival time manually. When location permission is denied or the provider is unavailable, the field stays editable.

## Server-side provider controls

Search V2 and the direct endpoint both call the provider through `routing_policy`. Routing is off unless `SEARCH_V2_ROUTING_ENABLED=true`.

| Setting | Default | Meaning |
| --- | --- | --- |
| `SEARCH_V2_ROUTE_CONCURRENCY` | 4 | Provider calls running at once, across all requests |
| `SEARCH_V2_ROUTE_TIMEOUT_SECONDS` | 8 | Deadline for queue wait, client initialisation and the call |
| `SEARCH_V2_ROUTE_CALLS_PER_USER_PER_MINUTE` | 100 | Per authenticated user; one search uses up to 20 calls |
| `SEARCH_V2_ROUTE_CALLS_PER_DAY` | 2000 | Shared sliding 24-hour budget |

All four limits, request coalescing and the counters at `GET /v1/navigation/usage` (internal key required) are **per process**. Several workers or replicas multiply the effective totals, and a restart resets the budget. Distributed enforcement needs a shared store and is not implemented.

A thread already inside the AWS SDK cannot be interrupted. If it outlives its deadline it keeps its concurrency slot until the SDK returns (bounded by the 3 s connect and 5 s read timeouts, with no retries).

Concurrent identical requests share one call. Completed results are not cached; caching needs a review of the provider terms first.

## Cost

Calls are billable under Amazon Location Routes Core. Production should also use an AWS budget alert and service quota; the current process-local navigation limit of 10 requests per minute per client IP is not a distributed spending cap.

The current origin control uses browser geolocation. Manual origin entry and address autocomplete require separate implementation.
