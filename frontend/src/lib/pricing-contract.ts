export interface PriceQuoteRequest {
  lot_or_listing_id: string;
  arrival_at: string;
  exit_at: string;
  tariff_version?: number;
}

export interface PriceLineItem {
  label: string;
  amount_agorot: number;
}

export interface PriceQuote {
  id: string;
  lot_or_listing_id: string;
  arrival_at: string;
  exit_at: string;
  total_agorot: number | null;
  currency: "ILS";
  line_items: PriceLineItem[];
  tariff_source: string;
  tariff_source_url: string | null;
  tariff_effective_from: string | null;
  tariff_effective_until: string | null;
  tariff_verified_at: string | null;
  tariff_observed_at: string | null;
  applied_tariff_rules: string[];
  limitations: string[];
  duration_minutes: number | null;
  billing_policy: "hourly" | "rolling_24_hours" | "entry" | null;
  calculated_at: string | null;
  spans_midnight: boolean;
  spans_weekend: boolean;
  calculation_status: "exact" | "estimated" | "unavailable";
  tariff_confidence: "verified" | "published_estimate" | "partial" | "unknown";
  valid_until: string;
  unavailable_reason: string | null;
}
