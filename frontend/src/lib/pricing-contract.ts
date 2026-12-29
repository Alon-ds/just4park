/** Request for a price: which lot or listing, and the arrival and exit times. */
export interface PriceQuoteRequest {
  lot_or_listing_id: string;
  arrival_at: string;
  exit_at: string;
  /** Specific tariff version to price against; the latest is used when omitted. */
  tariff_version?: number;
}

/** One line of a price breakdown. */
export interface PriceLineItem {
  label: string;
  /** Amount in agorot (1/100 shekel). */
  amount_agorot: number;
}

/** A computed price for a stay, with its breakdown and how trustworthy the tariff is. */
export interface PriceQuote {
  id: string;
  lot_or_listing_id: string;
  arrival_at: string;
  exit_at: string;
  /** Total price in agorot, or null when it cannot be calculated. */
  total_agorot: number | null;
  currency: "ILS";
  line_items: PriceLineItem[];
  /** Where the tariff comes from. */
  tariff_source: string;
  tariff_source_url: string | null;
  tariff_effective_from: string | null;
  tariff_effective_until: string | null;
  tariff_verified_at: string | null;
  tariff_observed_at: string | null;
  /** The tariff rules that were applied to compute the price. */
  applied_tariff_rules: string[];
  /** Caveats the user should know about this price. */
  limitations: string[];
  duration_minutes: number | null;
  /** How the stay is billed: per hour, per rolling 24 hours, or a single entry fee. */
  billing_policy: "hourly" | "rolling_24_hours" | "entry" | null;
  calculated_at: string | null;
  spans_midnight: boolean;
  spans_weekend: boolean;
  /** Whether the price is exact, an estimate, or could not be computed. */
  calculation_status: "exact" | "estimated" | "unavailable";
  /** How well the tariff is verified, from verified to unknown. */
  tariff_confidence: "verified" | "published_estimate" | "partial" | "unknown";
  /** Until when this quote can be used (ISO). */
  valid_until: string;
  /** Why no price is available, when it is not. */
  unavailable_reason: string | null;
}
