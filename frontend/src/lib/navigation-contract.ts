/** An estimated driving trip between two points. */
export interface NavigationEta {
  /** Driving time without traffic, in seconds. */
  durationSeconds: number;
  /** Driving time with current traffic, or null when traffic data is unavailable. */
  durationInTrafficSeconds: number | null;
  /** Route length in metres. */
  distanceMeters: number;
  estimatedArrivalAt: string; // ISO-8601 UTC
  calculatedAt: string; // ISO-8601 UTC
  /** Name of the routing provider that produced the estimate. */
  provider: string;
  /** How reliable the route is: best, a rough estimate, or unavailable. */
  routeQuality: "best" | "estimate" | "unavailable";
}

/** Anything that can estimate a driving trip (the contract a routing source must meet). */
export interface NavigationProvider {
  /** Estimates the trip from origin to destination for the given departure time. */
  getEta(
    originLat: number,
    originLon: number,
    destLat: number,
    destLon: number,
    departureAt: Date
  ): Promise<NavigationEta>;
}
