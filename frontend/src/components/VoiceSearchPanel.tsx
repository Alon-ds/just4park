import { useEffect, useMemo, useRef, useState } from "react";
import { voiceApi } from "../api/services";
import { getCurrentPosition, type GeoResult } from "../lib/geolocation";
import { filterPlaces, type Place } from "../lib/places";
import { voiceHe } from "../lib/voice";
import { hasBlockedWord, normalizeTranscript, parseVoiceCommand, resolveTypedDestination } from "../lib/voiceCommand";
import { spokenArrival } from "../lib/voiceArrival";
import { parseFollowUp, placeSignal, sortPreference, type FollowUpIntent, type SortPreference } from "../lib/voiceFollowUp";
import { parseSpokenAnswer } from "../lib/voiceConfirm";
import { speak, stopSpeaking } from "../lib/voiceSpeech";
import { VoiceSearchButton } from "./VoiceSearchButton";

const AI_FOLLOW_UP: Record<string, FollowUpIntent> = {
  cheaper: "sort_cheaper", closer: "sort_closer", select_first: "select_first",
};

// The voice trip shows this position as the driver's, so an answer that took longer needs a new one. The browser
// may already return a position that is up to a minute old.
const MAX_POSITION_AGE_MS = 60_000;

const requestPosition = () => ({ requestedAt: Date.now(), position: getCurrentPosition().catch(() => null) });

interface Heard {
  /** False when the model could not be asked, so nothing may be concluded from what is missing here. */
  answered: boolean;
  followUp: FollowUpIntent | null;
  destinationText: string | null;
  /** Null unless the model heard a parking search. */
  prefs: VoicePrefs | null;
  /** What was asked for and will not be respected, in words for the driver. */
  ignored: string[];
  unsure: boolean;
}

// The model only suggests; every result is re-checked by the same local allowlist and place list.
async function interpretFreeForm(transcript: string, hasResults: boolean, signal: AbortSignal): Promise<Heard> {
  const nothing: Heard = { answered: false, followUp: null, destinationText: null, prefs: null, ignored: [], unsure: false };
  try {
    const r = await voiceApi.interpret(transcript, { hasResults, resultCount: hasResults ? 1 : 0 }, signal);
    if (r.reason) return nothing;
    const none = { ...nothing, answered: true };
    if (r.intent === "navigate") return { ...none, followUp: "navigate" as const };
    if (r.intent === "refine_search" || r.intent === "select_result") {
      return { ...none, followUp: (r.follow_up && AI_FOLLOW_UP[r.follow_up]) || null };
    }
    if (r.intent === "search_parking") {
      const prefs: VoicePrefs = {};
      if (r.filters?.includes("private")) prefs.privateOnly = true;
      if (r.duration_minutes) prefs.durationMinutes = r.duration_minutes;
      if (r.max_price_per_hour) prefs.maxPricePerHour = r.max_price_per_hour;
      if (r.follow_up === "cheaper") prefs.sortBy = "price";
      if (r.follow_up === "closer") prefs.sortBy = "distance";
      const ignored: string[] = [];
      const arrival = r.start_at ? spokenArrival(r.start_at, new Date()) : null;
      if (arrival?.kind === "at") prefs.arrivalAt = arrival.arrivalAt;
      if (arrival?.kind === "unsupported") ignored.push(voiceHe.timeIgnored);
      for (const filter of r.filters ?? []) if (filter !== "private") ignored.push(voiceHe.filterIgnored[filter]);
      return { ...none, destinationText: r.destination_text, prefs, ignored, unsure: r.needs_confirmation || r.confidence === "low" };
    }
    return none;
  } catch { /* the local result stands */ }
  return nothing;
}

/**
 * Every word of the request belongs to this place. The voice rules alone skip what comes before "near" ("a cheap
 * spot near Sarona"), which is fine for a question but not for driving there without one.
 */
function namesOnly(request: string, placeId: string): boolean {
  return resolveTypedDestination(request)?.place.id === placeId;
}

/** Extra preferences the model heard that the search form can honour. */
export interface VoicePrefs {
  privateOnly?: boolean;
  durationMinutes?: number;
  maxPricePerHour?: number;
  sortBy?: SortPreference;
  /** Jerusalem wall-clock time, as in the search form. Always the first such hour from now. */
  arrivalAt?: string;
}

export interface VoiceDestination extends Pick<Place, "name" | "lat" | "lon"> {
  /** What to tell the driver when the place is not exactly what they said. */
  note?: string;
}

export interface FollowUpOutcome {
  message: string;
  /** Needs a user click (popup blockers, leaving the page), so it is never run automatically. */
  action?: { label: string; run: () => void };
}

export interface VoiceSearchPanelProps {
  /** True only while there are live results to refer to ("the first one", "cheaper"). */
  followUpEnabled?: boolean;
  onFollowUp?: (intent: FollowUpIntent) => FollowUpOutcome;
  /**
   * Called with a validated place: after the user confirms it or, with `autoSearch`, right away when it was
   * clearly understood. `position` was requested when the recording started (null without `autoSearch`) and
   * resolves to null when it is unavailable. May resolve to a sentence that hands-free mode says aloud.
   */
  onConfirmDestination: (
    place: VoiceDestination, prefs: VoicePrefs | undefined, position: Promise<GeoResult | null> | null,
  ) => void | Promise<string | null>;
  /** Pressing the microphone also asks for the current position, and a clear destination needs no confirmation. */
  autoSearch?: boolean;
  onRecordingStart?: () => void;
  /** Increment to drop whatever is being processed or asked, e.g. when the destination was changed by hand. */
  cancelSignal?: number;
  disabled?: boolean;
}

// Records, transcribes and parses a voice request. Anything that was not clearly understood is reviewed
// and confirmed by the user first.
export function VoiceSearchPanel({
  onConfirmDestination, autoSearch = false, onRecordingStart, cancelSignal = 0, followUpEnabled = false, onFollowUp, disabled,
}: VoiceSearchPanelProps) {
  const [transcript, setTranscript] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<FollowUpOutcome | null>(null);
  const [res, setRes] = useState<
    | { kind: "resolved"; place: Pick<Place, "name" | "lat" | "lon">; note: string | null }
    | { kind: "ambiguous"; options: Pick<Place, "name" | "lat" | "lon">[] }
    | { kind: "out_of_area" }
    | null
  >(null);
  const abortRef = useRef<AbortController | null>(null);
  const serialRef = useRef(0);
  const [handsFree, setHandsFree] = useState(false);
  const [listenSignal, setListenSignal] = useState(0);
  const handsFreeRef = useRef(false);
  handsFreeRef.current = handsFree;
  const pendingRef = useRef<{ place: Pick<Place, "name" | "lat" | "lon">; prefs?: VoicePrefs } | null>(null);
  const prefsRef = useRef<VoicePrefs | undefined>(undefined);

  // Parts of the last request that a search will ignore; the driver decides.
  const [ignored, setIgnored] = useState<string[]>([]);

  const positionRef = useRef<ReturnType<typeof requestPosition> | null>(null);
  // A recording is processed for seconds; the page must be called with its state at the end, not at the start.
  const confirmRef = useRef(onConfirmDestination);
  confirmRef.current = onConfirmDestination;

  useEffect(() => () => { serialRef.current += 1; abortRef.current?.abort(); stopSpeaking(); }, []);

  useEffect(() => {
    if (cancelSignal > 0) close();
  }, [cancelSignal]);

  function handleStart() {
    // An answer to a question belongs to the recording that raised it, so its position is kept.
    if (autoSearch && !(pendingRef.current && positionRef.current)) {
      positionRef.current = requestPosition();
    }
    onRecordingStart?.();
  }

  /** Hand a validated place to the page. */
  async function search(place: VoiceDestination, prefs?: VoicePrefs) {
    close();
    const serial = serialRef.current;
    say(place.note ?? voiceHe.searching(place.name), false);
    // The driver may have answered a question long after the recording, from somewhere else.
    if (positionRef.current && Date.now() - positionRef.current.requestedAt > MAX_POSITION_AGE_MS) {
      positionRef.current = requestPosition();
    }
    const summary = await confirmRef.current(place, prefs, positionRef.current?.position ?? null);
    if (summary && serial === serialRef.current) say(summary, false);
  }

  // Hands-free: say it, then listen again for the answer.
  function say(text: string, thenListen: boolean) {
    if (!handsFreeRef.current) return;
    const listen = () => { if (thenListen && handsFreeRef.current) setListenSignal((n) => n + 1); };
    if (!speak(text, listen)) listen();
  }
  // Follow-up answers belong to the results they were about.
  useEffect(() => { if (!followUpEnabled) setOutcome(null); }, [followUpEnabled]);

  const parsed = useMemo(() => (transcript === null ? null : parseVoiceCommand(transcript)), [transcript]);

  async function handleAudio(audio: Blob) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const serial = ++serialRef.current;
    setBusy(true);
    setError(null);
    setOutcome(null);
    setTranscript(null);
    setRes(null);
    setIgnored([]);
    try {
      const result = await voiceApi.transcribe(audio, "he-IL", controller.signal);
      if (serial !== serialRef.current) return;
      const pending = pendingRef.current;
      const answer = pending ? parseSpokenAnswer(result.transcript) : null;
      if (pending && answer) {
        if (answer === "yes") {
          void search(pending.place, pending.prefs);
        } else if (answer === "no") {
          pendingRef.current = null;
          close();
          say(voiceHe.askAgain, true);
        } else {
          say(voiceHe.detected(pending.place.name), true);
        }
        return;
      }
      pendingRef.current = null;
      // A recognised follow-up acts on current results; a spoken search always takes precedence.
      const local = parseVoiceCommand(result.transcript);
      const localFollowUp = local.ok ? null : parseFollowUp(result.transcript);
      // "I'm driving to X, find me private parking" is about X and not about the results on screen.
      const signal = localFollowUp ? placeSignal(result.transcript) : "none";
      let followUp = signal === "none" ? localFollowUp : null;
      let heard = result.transcript;
      let found = local;
      let unsure = false;
      let notes: string[] = [];
      let modelDestination: string | null = null;
      prefsRef.current = undefined;
      // Without a confirmation, words the local rules skipped ("for three hours", another city) must be understood too.
      const needsModel = local.ok ? autoSearch && !namesOnly(heard, local.place_id) : local.reason !== "empty_transcript";
      if (needsModel && !followUp && !hasBlockedWord(normalizeTranscript(result.transcript).split(" "))) {
        // Free-form speech the local rules did not catch: ask the language model, then re-validate.
        const ai = await interpretFreeForm(result.transcript, followUpEnabled, controller.signal);
        if (serial !== serialRef.current) return;
        unsure = ai.unsure || ai.ignored.length > 0;
        if (ai.followUp && !local.ok) followUp = ai.followUp;
        else if (ai.destinationText) {
          modelDestination = ai.destinationText.replace(/^\s*(ליד|near|by)\s+/i, "");
          heard = `חניה ליד ${modelDestination}`;
          found = parseVoiceCommand(heard);
        } else if (ai.answered && signal === "maybe") followUp = localFollowUp;
        if (ai.prefs && !followUp) {
          prefsRef.current = ai.prefs;
          notes = ai.ignored;
        }
      }
      const sortBy = sortPreference(result.transcript);
      if (sortBy) prefsRef.current = { ...prefsRef.current, sortBy };
      if (followUp) {
        const out = followUpEnabled && onFollowUp ? onFollowUp(followUp) : { message: voiceHe.noContext };
        setOutcome(out);
        say(out.message, false);
        return;
      }
      setIgnored(notes);
      const ask = (question: string) => say([...notes, question].join(". "), true);
      let resolverText: string | null = null;
      if (!found.ok && found.reason === "unknown_destination" && !hasBlockedWord(normalizeTranscript(result.transcript).split(" "))) {
        resolverText = modelDestination || found.destination_text || null;
      }
      if (resolverText) {
        try {
          const r = await voiceApi.resolve(resolverText, controller.signal);
          if (serial !== serialRef.current) return;
          if (r.status === "resolved" && r.label && r.latitude !== null && r.longitude !== null) {
            const place = { name: r.label, lat: r.latitude, lon: r.longitude };
            const note = r.source === "snapped" && r.spoken_as && r.spoken_as !== r.label ? voiceHe.snapped(r.spoken_as, r.label) : null;
            if (autoSearch && !unsure && r.confidence !== "low") {
              void search(note ? { ...place, note } : place, prefsRef.current);
              return;
            }
            pendingRef.current = { place, prefs: prefsRef.current };
            setRes({ kind: "resolved", place, note });
            setTranscript(heard);
            ask(note ? `${note}. ${voiceHe.detected(r.label)}` : voiceHe.detected(r.label));
            return;
          }
          if (r.status === "ambiguous" && r.candidates.length > 0) {
            pendingRef.current = null;
            setRes({ kind: "ambiguous", options: r.candidates.map((c) => ({ name: c.label, lat: c.latitude, lon: c.longitude })) });
            setTranscript(heard);
            say([...notes, voiceHe.pickOne].join(". "), false);
            return;
          }
          if (r.status === "out_of_area") {
            pendingRef.current = null;
            setRes({ kind: "out_of_area" });
            setTranscript(heard);
            say(voiceHe.outOfArea, false);
            return;
          }
        } catch {
          if (serial !== serialRef.current) return;
          // Resolver unavailable or failed: the manual path below still applies.
        }
      }
      if (found.ok && autoSearch && !unsure && namesOnly(heard, found.place_id)) {
        void search({ name: found.destination_label, lat: found.latitude, lon: found.longitude }, prefsRef.current);
        return;
      }
      setTranscript(heard);
      if (found.ok) {
        pendingRef.current = { place: { name: found.destination_label, lat: found.latitude, lon: found.longitude }, prefs: prefsRef.current };
        ask(voiceHe.detected(found.destination_label));
      } else {
        say(found.reason === "unsupported_intent" ? voiceHe.unsupportedCommand : voiceHe.notUnderstood, true);
      }
    } catch {
      if (serial !== serialRef.current) return;
      setError(voiceHe.transcriptionFailed);
      say(voiceHe.transcriptionFailed, false);
    } finally {
      if (serial === serialRef.current) setBusy(false);
    }
  }

  function handleError() {
    // The button already shows the message; just drop any stale result.
    setTranscript(null);
    setError(null);
  }

  function close() {
    pendingRef.current = null;
    serialRef.current += 1;
    abortRef.current?.abort();
    setTranscript(null);
    setRes(null);
    setIgnored([]);
    setError(null);
    setOutcome(null);
    setBusy(false);
  }

  const candidates: Place[] =
    parsed && !parsed.ok
      ? parsed.candidates ?? (parsed.destination_text ? filterPlaces(parsed.destination_text).slice(0, 5) : [])
      : [];

  return (
    <div className="voice-panel">
      <VoiceSearchButton onRecordingComplete={(a) => void handleAudio(a)} onError={handleError} onRecordingStart={handleStart} busy={busy} disabled={disabled} autoStartSignal={listenSignal} autoStop={handsFree} />
      <label className="small">
        <input
          type="checkbox"
          checked={handsFree}
          onChange={(e) => {
            setHandsFree(e.target.checked);
            handsFreeRef.current = e.target.checked; // `say` runs before the next render
            if (e.target.checked) say(voiceHe.handsFreeOn, true); else stopSpeaking();
          }}
        />{" "}
        {voiceHe.handsFree}
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      {outcome && (
        <div className="voice-result" role="status">
          <p>{outcome.message}</p>
          {outcome.action && (
            <button type="button" onClick={() => { outcome.action!.run(); setOutcome(null); }}>
              {outcome.action.label}
            </button>
          )}
        </div>
      )}
      {transcript !== null && parsed && (
        <div className="voice-result">
          <label>
            {voiceHe.transcriptLabel}
            <input type="text" dir="auto" value={transcript} onChange={(e) => {
              // Rewritten text is a new request: nothing heard before applies to it.
              setRes(null);
              setIgnored([]);
              pendingRef.current = null;
              const sortBy = sortPreference(e.target.value);
              prefsRef.current = sortBy ? { sortBy } : undefined;
              setTranscript(e.target.value);
            }} />
          </label>
          {ignored.length > 0 && <div role="status">{ignored.map((note) => <p key={note}>{note}</p>)}</div>}
          {res ? (
            <div role="status">
              {res.kind === "resolved" && (
                <>
                  <p>{voiceHe.detected(res.place.name)}</p>
                  {res.note && <p>{res.note}</p>}
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => void search(res.place, prefsRef.current)}
                  >
                    {voiceHe.confirmSearch}
                  </button>
                </>
              )}
              {res.kind === "ambiguous" && (
                <>
                  <p>{voiceHe.pickOne}</p>
                  <ul className="voice-candidates">
                    {res.options.map((o) => (
                      <li key={`${o.name}-${o.lat}-${o.lon}`}>
                        <button type="button" className="tool-btn" disabled={disabled} onClick={() => void search(o, prefsRef.current)}>
                          {o.name}
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {res.kind === "out_of_area" && <p>{voiceHe.outOfArea}</p>}
            </div>
          ) : parsed.ok ? (
            <div role="status">
              <p>{voiceHe.detected(parsed.destination_label)}</p>
              <button
                type="button"
                disabled={disabled}
                onClick={() => void search(
                  { name: parsed.destination_label, lat: parsed.latitude, lon: parsed.longitude }, prefsRef.current,
                )}
              >
                {voiceHe.confirmSearch}
              </button>
            </div>
          ) : (
            <div role="status">
              <p>
                {parsed.reason === "unsupported_intent"
                  ? voiceHe.unsupportedCommand
                  : parsed.reason === "ambiguous_destination"
                    ? voiceHe.chooseDestination
                    : `${voiceHe.notUnderstood}. ${voiceHe.editAndRetry}`}
              </p>
              {parsed.reason !== "unsupported_intent" && candidates.length > 0 && (
                <ul className="voice-candidates">
                  {candidates.map((place) => (
                    <li key={place.id}>
                      <button
                        type="button"
                        className="tool-btn"
                        onClick={() => setTranscript(`חניה ליד ${place.name}`)}
                      >
                        {place.name}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <button type="button" className="tool-btn" onClick={close}>{voiceHe.dismiss}</button>
        </div>
      )}
    </div>
  );
}
