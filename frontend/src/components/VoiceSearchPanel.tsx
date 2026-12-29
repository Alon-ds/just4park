import { useEffect, useMemo, useRef, useState } from "react";
import { voiceApi } from "../api/services";
import { getCurrentPosition, type GeoResult } from "../lib/geolocation";
import { filterPlaces, type Place } from "../lib/places";
import { voiceHe } from "../lib/voice";
import { hasBlockedWord, normalizeTranscript, parseVoiceCommand, resolveTypedDestination, wordsBeforeDestination } from "../lib/voiceCommand";
import { spokenArrival } from "../lib/voiceArrival";
import { belongsToFollowUp, parseFollowUp, placeSignal, sortPreference, type FollowUpIntent, type SortPreference } from "../lib/voiceFollowUp";
import { parseSpokenAnswer } from "../lib/voiceConfirm";
import { isProcessing, stageLabel, type VoiceStage } from "../lib/voiceStage";
import { speak, stopSpeaking } from "../lib/voiceSpeech";
import { chosenPlace, type PlacePoint } from "../lib/voiceResolution";
import { OtherPlaces } from "./OtherPlaces";
import { VoiceSearchButton } from "./VoiceSearchButton";
import { VoiceStatus } from "./VoiceStatus";

/** Maps the model's follow-up words to the page's follow-up actions. */
const AI_FOLLOW_UP: Record<string, FollowUpIntent> = {
  cheaper: "sort_cheaper", closer: "sort_closer", select_first: "select_first",
};

// The voice trip shows this position as the driver's, so an answer that took longer needs a new one. The browser
// may already return a position that is up to a minute old.
/** Oldest driver position (ms) that is still used. */
const MAX_POSITION_AGE_MS = 60_000;

// Choosing between places of the same name is not worth a longer wait.
/** Longest wait (ms) for the position when resolving a place name. */
const NEAR_WAIT_MS = 1000;

/** Starts getting the device position and remembers when it was requested. */
const requestPosition = () => ({ requestedAt: Date.now(), position: getCurrentPosition().catch(() => null) });

/** The driver's position for the resolver, if it is recent and known by now or very soon. */
async function nearDriver(request: ReturnType<typeof requestPosition> | null): Promise<{ lat: number; lon: number } | undefined> {
  if (!request || Date.now() - request.requestedAt > MAX_POSITION_AGE_MS) return undefined;
  const wait = new Promise<null>((done) => { setTimeout(() => done(null), NEAR_WAIT_MS); });
  const position = await Promise.race([request.position, wait]);
  return position ? { lat: position.lat, lon: position.lon } : undefined;
}

// Used only when the model could not be asked: it understands these needs better.
/** Patterns for needs the search cannot honour (accessible, covered, EV charging). */
const UNSUPPORTED_NEEDS: [keyof typeof voiceHe.filterIgnored, RegExp][] = [
  ["accessible", /(^| )[הל]?(נגיש|נכה|נכים|accessible|disabled)/],
  ["covered", /(^| )[הבל]?(מקורה|מקורים|מקורות|covered|indoor)( |$)/],
  ["ev", /(^| )[הבל]?(טעינה|חשמלי|חשמלית|electric|charging|charger)( |$)/],
];

/** Messages for the unsupported needs mentioned in the transcript. */
function unsupportedNeeds(transcript: string): string[] {
  const text = normalizeTranscript(transcript);
  return UNSUPPORTED_NEEDS.filter(([, words]) => words.test(text)).map(([need]) => voiceHe.filterIgnored[need]);
}

/** What was understood from a recording. */
interface Heard {
  /** False when the model could not be asked, so nothing may be concluded from what is missing here. */
  answered: boolean;
  /** Booking, payment, cancellation or an appeal, in words that only the server knows. */
  blocked: boolean;
  /** A refinement of the current results (cheaper, closer, first one), if asked. */
  followUp: FollowUpIntent | null;
  /** The destination as spoken. */
  destinationText: string | null;
  /** Null unless the model heard a parking search. */
  prefs: VoicePrefs | null;
  /** What was asked for and will not be respected, in words for the driver. */
  ignored: string[];
}

// The model only suggests; every result is re-checked by the same local allowlist and place list.
/** Asks the AI model to interpret the transcript. If the model cannot be reached it returns "not answered", so nothing is concluded from it. */
async function interpretFreeForm(transcript: string, hasResults: boolean, signal: AbortSignal): Promise<Heard> {
  const nothing: Heard = { answered: false, blocked: false, followUp: null, destinationText: null, prefs: null, ignored: [] };
  try {
    const r = await voiceApi.interpret(transcript, { hasResults, resultCount: hasResults ? 1 : 0 }, signal);
    if (r.reason) return { ...nothing, blocked: r.reason === "blocked_action" };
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
      return { ...none, destinationText: r.destination_text, prefs, ignored };
    }
    return none;
  } catch { /* the local result stands */ }
  return nothing;
}

/** Extra preferences the model heard that the search form can honour. */
/** Search preferences heard in the request. */
export interface VoicePrefs {
  /** Only private parking. */
  privateOnly?: boolean;
  /** Parking duration in minutes. */
  durationMinutes?: number;
  /** Maximum price per hour. */
  maxPricePerHour?: number;
  /** How to order the results. */
  sortBy?: SortPreference;
  /** Jerusalem wall-clock time, as in the search form. Always the first such hour from now. */
  arrivalAt?: string;
}

/** A resolved destination handed to the search page. */
export interface VoiceDestination extends Pick<Place, "name" | "lat" | "lon"> {
  /** What to tell the driver when the place is not exactly what they said. */
  note?: string;
  /** Other places of the same name, to offer while the chosen one is already searched. */
  alternatives?: PlacePoint[];
}

/** The page's answer to a follow-up request. */
export interface FollowUpOutcome {
  /** Text to show (and say in hands-free mode). */
  message: string;
  /** Needs a user click (popup blockers, leaving the page), so it is never run automatically. */
  action?: { label: string; run: () => void };
}

/** Props of the voice search panel. */
export interface VoiceSearchPanelProps {
  /** True only while there are live results to refer to ("the first one", "cheaper"). */
  followUpEnabled?: boolean;
  /** Applies a follow-up request to the current results. */
  onFollowUp?: (intent: FollowUpIntent) => FollowUpOutcome;
  /**
   * Called with a validated place: right away with `autoSearch`, otherwise after the user confirms it. `position` was requested when the recording started (null without `autoSearch`) and
   * resolves to null when it is unavailable. May resolve to a sentence that hands-free mode says aloud.
   */
  onConfirmDestination: (
    place: VoiceDestination, prefs: VoicePrefs | undefined, position: Promise<GeoResult | null> | null,
  ) => void | Promise<string | null>;
  /** Pressing the microphone also asks for the current position, and a destination is searched without a confirmation. */
  autoSearch?: boolean;
  /** Called when the user starts a recording. */
  onRecordingStart?: () => void;
  /** Increment to drop whatever is being processed or asked, e.g. when the destination was changed by hand. */
  cancelSignal?: number;
  /** Disables the panel. */
  disabled?: boolean;
}

// Records, transcribes and parses a voice request. With `autoSearch` any destination that was found is searched
// at once and can be changed afterwards. Only three things wait for the driver: a place in another city than the
// one they named, a need that the search cannot honour, and words that were not understood as a search there.
/**
 * Voice search: records the request, transcribes it, understands it, resolves the destination,
 * and hands the place to the search page. Also handles follow-ups and a hands-free mode.
 */
export function VoiceSearchPanel({
  onConfirmDestination, autoSearch = false, onRecordingStart, cancelSignal = 0, followUpEnabled = false, onFollowUp, disabled,
}: VoiceSearchPanelProps) {
  const [transcript, setTranscript] = useState<string | null>(null);
  const transcriptInputRef = useRef<HTMLInputElement | null>(null);
  const focusTranscriptRef = useRef(false);
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState<VoiceStage>("idle");
  const lastAudioRef = useRef<Blob | null>(null);
  const [outcome, setOutcome] = useState<FollowUpOutcome | null>(null);
  const [res, setRes] = useState<
    | { kind: "resolved"; place: Pick<Place, "name" | "lat" | "lon">; note: string | null; alternatives: PlacePoint[] }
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

  /** Called when recording starts: requests the position and notifies the page. */
  function handleStart() {
    // An answer to a question belongs to the recording that raised it, so its position is kept.
    if (autoSearch && !(pendingRef.current && positionRef.current)) {
      positionRef.current = requestPosition();
    }
    setStage("idle");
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

  /** Processes a recording: transcribe, interpret, resolve the destination, then search or ask the user. */
  async function handleAudio(audio: Blob) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const serial = ++serialRef.current;
    lastAudioRef.current = audio;
    setBusy(true);
    setStage("transcribing");
    let failed = false;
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
      let mustAsk = false;
      let notes: string[] = [];
      let modelDestination: string | null = null;
      prefsRef.current = undefined;
      // The local rules skip words before "near" and preferences ("for three hours"); the model may understand them.
      const needsModel = local.ok ? autoSearch && resolveTypedDestination(heard)?.place.id !== local.place_id : local.reason !== "empty_transcript";
      if (needsModel && !followUp && !hasBlockedWord(normalizeTranscript(result.transcript).split(" "))) {
        // Free-form speech the local rules did not catch: ask the language model, then re-validate.
        setStage("understanding");
        const ai = await interpretFreeForm(result.transcript, followUpEnabled, controller.signal);
        if (serial !== serialRef.current) return;
        if (ai.blocked) {
          setOutcome({ message: voiceHe.unsupportedCommand });
          say(voiceHe.unsupportedCommand, true);
          return;
        }
        notes = ai.answered ? ai.ignored : unsupportedNeeds(result.transcript);
        // Without the model, an unknown word there may be the city: "in Holon, near Azrieli".
        const isUnclear = ai.answered ? !ai.destinationText : !wordsBeforeDestination(result.transcript).every(belongsToFollowUp);
        mustAsk = notes.length > 0 || isUnclear;
        if (ai.followUp && !local.ok) followUp = ai.followUp;
        else if (ai.destinationText) {
          modelDestination = ai.destinationText.replace(/^\s*(ליד|near|by)\s+/i, "");
          heard = `חניה ליד ${modelDestination}`;
          found = parseVoiceCommand(heard);
        } else if (ai.answered && signal === "maybe") followUp = localFollowUp;
        if (ai.prefs && !followUp) {
          prefsRef.current = ai.prefs;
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
          setStage("resolving");
          const near = await nearDriver(positionRef.current);
          if (serial !== serialRef.current) return;
          const r = await voiceApi.resolve(resolverText, controller.signal, near);
          if (serial !== serialRef.current) return;
          const chosen = chosenPlace(r, resolverText);
          if (chosen) {
            const { place, note, alternatives } = chosen;
            if (autoSearch && !mustAsk && !chosen.mustAsk) {
              void search({ ...place, ...(note && { note }), ...(alternatives.length > 0 && { alternatives }) }, prefsRef.current);
              return;
            }
            pendingRef.current = { place, prefs: prefsRef.current };
            setRes({ kind: "resolved", place, note, alternatives });
            setTranscript(heard);
            ask(note ? `${note}. ${voiceHe.detected(place.name)}` : voiceHe.detected(place.name));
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
      if (found.ok && autoSearch && !mustAsk) {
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
      failed = true;
      setStage("failed");
      say(voiceHe.transcriptionFailed, false);
    } finally {
      if (serial === serialRef.current) {
        setBusy(false);
        if (!failed) setStage("idle");
      }
    }
  }

  useEffect(() => {
    if (transcript !== null && focusTranscriptRef.current) {
      focusTranscriptRef.current = false;
      transcriptInputRef.current?.focus();
    }
  }, [transcript]);

  /** Stops processing and shows the recording error. */
  function handleError() {
    // The button already shows the message; just drop any stale result.
    setTranscript(null);
    setStage("idle");
  }

  /** Drops the current request and any question, and stops speaking. */
  function close() {
    pendingRef.current = null;
    serialRef.current += 1;
    abortRef.current?.abort();
    setTranscript(null);
    setRes(null);
    setIgnored([]);
    setStage("idle");
    setOutcome(null);
    setBusy(false);
  }

  const candidates: Place[] =
    parsed && !parsed.ok
      ? parsed.candidates ?? (parsed.destination_text ? filterPlaces(parsed.destination_text).slice(0, 5) : [])
      : [];

  return (
    <div className="voice-panel">
      <VoiceSearchButton onRecordingComplete={(a) => void handleAudio(a)} onError={handleError} onRecordingStart={handleStart} busy={busy} busyLabel={isProcessing(stage) ? stageLabel(stage) ?? undefined : undefined} disabled={disabled} autoStartSignal={listenSignal} autoStop={handsFree} />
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
      <VoiceStatus
        stage={stage}
        onCancel={close}
        onRetry={() => { if (lastAudioRef.current) void handleAudio(lastAudioRef.current); }}
        onTypeInstead={() => { focusTranscriptRef.current = true; setStage("idle"); setTranscript(""); }}
        disabled={disabled}
      />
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
            <input type="text" dir="auto" ref={transcriptInputRef} value={transcript} onChange={(e) => {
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
                  <OtherPlaces places={res.alternatives} disabled={disabled} onPick={(place) => void search(place, prefsRef.current)} />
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
          ) : parsed.reason === "empty_transcript" ? null : (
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
