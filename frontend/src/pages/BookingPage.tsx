import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { errorCode, errorMessage, errorStatus } from "../api/client";
import { marketplaceApi } from "../api/services";
import { he } from "../i18n/he";
import { formatCountdown, formatDateTime } from "../lib/time";
import { navigateUrl } from "../lib/places";
import type { Booking, Quote } from "../types";

/** How long (ms) the fake payment animation runs before an instant booking is shown. */
export const PAYMENT_ANIMATION_MS = 1200;

/** Where the booking flow stands: getting a quote, ready to confirm, submitting, done, or failed. */
type Phase = "quoting" | "quoted" | "submitting" | "result" | "failed";
/** "instant" books at once; "request" asks the host to approve. */
type BookingMode = "instant" | "request";

/** The idempotency key and mode of a booking attempt, kept so a retry or reload does not book twice. */
interface BookingAttempt {
  key: string;
  mode: BookingMode;
}

/** Reads the saved attempt for a quote from sessionStorage; null when missing or invalid. */
function savedAttempt(quoteId: string): BookingAttempt | null {
  try {
    const saved = sessionStorage.getItem(`j4p_booking_attempt:${quoteId}`);
    if (!saved) return null;
    const attempt: Partial<BookingAttempt> = JSON.parse(saved);
    return typeof attempt?.key === "string" && attempt.key.length > 0 && attempt.key.length <= 200 &&
      (attempt.mode === "instant" || attempt.mode === "request")
      ? { key: attempt.key, mode: attempt.mode }
      : null;
  } catch {
    return null;
  }
}

/** Saves the attempt for a quote to sessionStorage; failures are ignored. */
function saveAttempt(quoteId: string, attempt: BookingAttempt) {
  try {
    sessionStorage.setItem(`j4p_booking_attempt:${quoteId}`, JSON.stringify(attempt));
  } catch {
    // In-memory retries still work if browser storage is unavailable.
  }
}

/** Resolves after `ms` milliseconds. */
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/**
 * Booking flow. Two entry points:
 *  - /book?listing=..&start=..&end=..  (from a listing card): creates a quote first
 *  - /book?quote=..                    (from the AI chat's pending confirm_booking action)
 * Both go through the same confirm step; the AI never books by itself.
 */
export function BookingPage() {
  const [params, setParams] = useSearchParams();
  const listingId = params.get("listing");
  const start = params.get("start");
  const end = params.get("end");
  const quoteParam = params.get("quote");

  const [phase, setPhase] = useState<Phase>("quoting");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [attempt, setAttempt] = useState<BookingAttempt | null>(null);
  const submitting = useRef(false);
  const [booking, setBooking] = useState<Booking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  // The slot was taken (409): retrying the confirm cannot succeed.
  const [conflict, setConflict] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [busyCancel, setBusyCancel] = useState(false);
  const [confirmCancel, setConfirmCancel] = useState(false);

  /** Creates a quote for the listing and time range in the page address. */
  const requestQuote = useCallback(async () => {
    if (!listingId || !start || !end) return;
    setPhase("quoting");
    setError(null);
    setExpired(false);
    setConflict(false);
    try {
      const q = await marketplaceApi.createQuote(listingId, start, end);
      setQuote(q);
      setAttempt(null);
      setParams((previous) => {
        const next = new URLSearchParams(previous);
        next.set("quote", q.id);
        return next;
      }, { replace: true });
      setNow(Date.now());
      setPhase("quoted");
    } catch (e) {
      setError(errorStatus(e) === 409 ? he.booking.conflict : `${he.booking.quoteFailed} ${errorMessage(e)}`);
      setPhase("failed");
    }
  }, [listingId, start, end, setParams]);

  // Existing quote (AI confirm flow): load it so the user sees total, times and expiry first.
  const loadQuote = useCallback(async (id: string) => {
    try {
      const q = await marketplaceApi.getQuote(id);
      setQuote(q);
      setAttempt(savedAttempt(q.id));
      setNow(Date.now());
      setPhase("quoted");
    } catch (e) {
      setError(`${he.booking.quoteFailed} ${errorMessage(e)}`);
      setPhase("failed");
    }
  }, []);

  const quoteRequested = useRef(false);
  useEffect(() => {
    if (quoteRequested.current) return;
    quoteRequested.current = true;
    if (quoteParam) void loadQuote(quoteParam);
    else void requestQuote();
  }, [quoteParam, requestQuote, loadQuote]);

  // Countdown to quote expiry.
  useEffect(() => {
    if (phase !== "quoted" || !quote) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [phase, quote]);
  const msLeft = quote ? new Date(quote.expires_at).getTime() - now : null;
  const isExpired = expired || (!attempt && msLeft !== null && msLeft <= 0);
  const requestModeEnabled = import.meta.env.VITE_REQUEST_BOOKING_ENABLED === "true";

  /** Books from the quote: instantly, or as a request for the host. A retry reuses the same key. Shows expiry (410) and conflict (409) errors. */
  async function confirm(mode: BookingMode) {
    if (!quote || phase !== "quoted" || submitting.current) return;
    submitting.current = true;
    const operation = attempt ?? { key: crypto.randomUUID(), mode };
    setAttempt(operation);
    saveAttempt(quote.id, operation);
    setError(null);
    setPhase("submitting");
    try {
      if (operation.mode === "request") {
        setBooking(await marketplaceApi.requestBooking(quote.id, operation.key));
      } else {
        const [booked] = await Promise.all([
          marketplaceApi.confirmBooking(quote.id, operation.key),
          sleep(PAYMENT_ANIMATION_MS),
        ]);
        setBooking(booked);
      }
      setPhase("result");
    } catch (e) {
      const status = errorStatus(e);
      if (status === 410 || errorCode(e) === "EXPIRED") {
        setExpired(true);
        setError(he.booking.gone);
      } else if (status === 409) {
        setConflict(true);
        setError(he.booking.conflict);
      } else {
        setError(errorMessage(e));
      }
      setPhase("quoted");
    } finally {
      submitting.current = false;
    }
  }

  /** Cancels the booking that was just made. */
  async function cancel() {
    if (!booking) return;
    setBusyCancel(true);
    setError(null);
    try {
      setBooking(await marketplaceApi.cancelBooking(booking.id));
      setPhase("result");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusyCancel(false);
    }
  }

  if (!quoteParam && !(listingId && start && end)) {
    return (
      <section className="narrow">
        <p className="error">{he.booking.missingParams}</p>
        <Link to="/">{he.booking.backToSearch}</Link>
      </section>
    );
  }

  const errorBox = error && (
    <p className="error" role="alert">
      {error}
    </p>
  );

  return (
    <section className="narrow">
      <h1>{he.booking.title}</h1>

      {phase === "quoting" && <p className="muted">{he.booking.quoteLoading}</p>}

      {phase === "failed" && (
        <>
          {errorBox}
          <Link to="/">{he.booking.backToSearch}</Link>
        </>
      )}

      {(phase === "quoted" || phase === "submitting") && (
        <div className="card stack">
          {quote ? (
            <dl className="facts">
              <dt>{he.booking.from}</dt>
              <dd>{formatDateTime(quote.start_at)}</dd>
              <dt>{he.booking.to}</dt>
              <dd>{formatDateTime(quote.end_at)}</dd>
              <dt>{he.booking.total}</dt>
              <dd className="price">
                {he.common.shekel}
                {Number(quote.total).toFixed(2)}
              </dd>
              {msLeft !== null && msLeft > 0 && !isExpired && (
                <>
                  <dt>{he.booking.expiresIn}</dt>
                  <dd aria-live="off" data-testid="countdown">
                    {formatCountdown(msLeft)}
                  </dd>
                </>
              )}
            </dl>
          ) : (
            <p>{he.chat.confirmHint}</p>
          )}

          {errorBox}
          {isExpired && <p className="warning">{he.booking.expired}</p>}

          {phase === "submitting" ? (
            <div className="paying" role="status">
              <span className="spinner" aria-hidden="true" />
              {attempt?.mode === "request" ? he.common.loading : he.booking.paying}
            </div>
          ) : conflict ? (
            <Link to="/">{he.booking.backToSearch}</Link>
          ) : isExpired ? (
            listingId ? (
              <button type="button" onClick={() => void requestQuote()}>
                {he.booking.newQuote}
              </button>
            ) : (
              <Link to="/chat">{he.nav.chat}</Link>
            )
          ) : (
            <>
              <button type="button" onClick={() => void confirm(attempt?.mode ?? "instant")}>
                {attempt ? he.booking.retryConfirm : he.booking.confirm}
              </button>
              {requestModeEnabled && !attempt && (
                <button type="button" className="secondary" onClick={() => void confirm("request")}>
                  {he.booking.requestApproval}
                </button>
              )}
              <p className="muted small">{he.booking.mockNote}</p>
            </>
          )}
        </div>
      )}

      {phase === "result" && booking && (
        <div className="card stack" data-testid="booking-result">
          <h2>
            {booking.status === "confirmed" ? he.booking.confirmed
              : booking.status === "cancelled" && booking.payment_status === "refunded" ? he.booking.cancelled
              : he.booking.statusValues[booking.status] ?? booking.status}
          </h2>
          <dl className="facts">
            <dt>{he.booking.bookingId}</dt>
            <dd dir="ltr">{booking.id.slice(0, 8)}</dd>
            <dt>{he.booking.status}</dt>
            <dd>{he.booking.statusValues[booking.status] ?? booking.status}</dd>
            <dt>{he.booking.from}</dt>
            <dd>{formatDateTime(booking.start_at)}</dd>
            <dt>{he.booking.to}</dt>
            <dd>{formatDateTime(booking.end_at)}</dd>
            <dt>{he.booking.total}</dt>
            <dd className="price">
              {he.common.shekel}
              {Number(booking.total).toFixed(2)}
            </dd>
          </dl>
          {errorBox}
          {(booking.status === "confirmed" || booking.status === "pending") && (
            confirmCancel ? (
              <div className="warning row" role="alertdialog" aria-label={
                booking.status === "pending" ? he.booking.cancelRequest : he.bookings.cancelConfirm
              }>
                <span>{booking.status === "pending" ? he.booking.cancelRequest : he.bookings.cancelConfirm}</span>
                <button type="button" className="danger" disabled={busyCancel} onClick={() => { setConfirmCancel(false); void cancel(); }}>
                  {he.common.yes}
                </button>
                <button type="button" className="secondary" onClick={() => setConfirmCancel(false)}>
                  {he.common.no}
                </button>
              </div>
            ) : (
              <div className="row">
                {booking.status === "confirmed" && (
                  <a className="btn" href={navigateUrl(booking.nav_lat, booking.nav_lon)} target="_blank" rel="noreferrer">
                    {he.booking.navigate}
                  </a>
                )}
                <button type="button" className="danger" disabled={busyCancel} onClick={() => setConfirmCancel(true)}>
                  {he.booking.cancelBooking}
                </button>
              </div>
            )
          )}
          <Link to="/">{he.booking.backToSearch}</Link>
        </div>
      )}
    </section>
  );
}
