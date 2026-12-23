import { useEffect, useMemo, useRef, useState } from "react";
import { voiceApi } from "../api/services";
import { filterPlaces, type Place } from "../lib/places";
import { voiceHe } from "../lib/voice";
import { hasBlockedWord, normalizeTranscript, parseVoiceCommand } from "../lib/voiceCommand";
import { parseFollowUp, type FollowUpIntent } from "../lib/voiceFollowUp";
import { parseSpokenAnswer } from "../lib/voiceConfirm";
import { speak, stopSpeaking } from "../lib/voiceSpeech";
import { VoiceSearchButton } from "./VoiceSearchButton";

const AI_FOLLOW_UP: Record<string, FollowUpIntent> = {
  cheaper: "sort_cheaper", closer: "sort_closer", select_first: "select_first",
};

// The model only suggests; every result is re-checked by the same local allowlist and place list.
async function interpretFreeForm(transcript: string, hasResults: boolean, signal: AbortSignal) {
  const none = { followUp: null as FollowUpIntent | null, destinationText: null as string | null, prefs: {} as VoicePrefs };
  try {
    const r = await voiceApi.interpret(transcript, { hasResults, resultCount: hasResults ? 1 : 0 }, signal);
    if (r.reason) return none;
    if (r.intent === "navigate") return { ...none, followUp: "navigate" as const };
    if (r.intent === "refine_search" || r.intent === "select_result") {
      return { ...none, followUp: (r.follow_up && AI_FOLLOW_UP[r.follow_up]) || null };
    }
    if (r.intent === "search_parking") {
      const prefs: VoicePrefs = {};
      if (r.filters?.includes("private")) prefs.privateOnly = true;
      if (r.duration_minutes) prefs.durationMinutes = r.duration_minutes;
      if (r.max_price_per_hour) prefs.maxPricePerHour = r.max_price_per_hour;
      return { ...none, destinationText: r.destination_text, prefs };
    }
  } catch { /* the local result stands */ }
  return none;
}

/** Extra preferences the model heard that the search form can honour. */
export interface VoicePrefs {
  privateOnly?: boolean;
  durationMinutes?: number;
  maxPricePerHour?: number;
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
  /** Called only after the user confirms a validated place. */
  onConfirmDestination: (place: Pick<Place, "name" | "lat" | "lon">, prefs?: VoicePrefs) => void;
  disabled?: boolean;
}

// Records, transcribes and parses a voice request. It never searches by itself: the user
// reviews/edits the transcript and confirms the detected destination first.
export function VoiceSearchPanel({ onConfirmDestination, followUpEnabled = false, onFollowUp, disabled }: VoiceSearchPanelProps) {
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

  useEffect(() => () => { abortRef.current?.abort(); stopSpeaking(); }, []);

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
    try {
      const result = await voiceApi.transcribe(audio, "he-IL", controller.signal);
      if (serial !== serialRef.current) return;
      const pending = pendingRef.current;
      const answer = pending ? parseSpokenAnswer(result.transcript) : null;
      if (pending && answer) {
        if (answer === "yes") {
          pendingRef.current = null;
          onConfirmDestination(pending.place, pending.prefs);
          close();
          say(voiceHe.searching(pending.place.name), false);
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
      const search = parseVoiceCommand(result.transcript);
      let followUp = search.ok ? null : parseFollowUp(result.transcript);
      let heard = result.transcript;
      let found = search;
      prefsRef.current = undefined;
      if (!search.ok && !followUp && search.reason !== "empty_transcript" && !hasBlockedWord(normalizeTranscript(result.transcript).split(" "))) {
        // Free-form speech the local rules did not catch: ask the language model, then re-validate.
        const ai = await interpretFreeForm(result.transcript, followUpEnabled, controller.signal);
        if (serial !== serialRef.current) return;
        if (ai.followUp) followUp = ai.followUp;
        else if (ai.destinationText) {
          heard = `חניה ליד ${ai.destinationText.replace(/^\s*(ליד|near|by)\s+/i, "")}`;
          found = parseVoiceCommand(heard);
          prefsRef.current = ai.prefs;
        }
      }
      if (followUp) {
        const out = followUpEnabled && onFollowUp ? onFollowUp(followUp) : { message: voiceHe.noContext };
        setOutcome(out);
        say(out.message, false);
        return;
      }
      let resolverText: string | null = null;
      if (!found.ok && found.reason === "unknown_destination" && !hasBlockedWord(normalizeTranscript(result.transcript).split(" "))) {
        resolverText = (prefsRef.current ? heard.replace(/^חניה ליד /, "") : null) || found.destination_text || null;
      }
      if (resolverText) {
        try {
          const r = await voiceApi.resolve(resolverText, controller.signal);
          if (serial !== serialRef.current) return;
          if (r.status === "resolved" && r.label && r.latitude !== null && r.longitude !== null) {
            const place = { name: r.label, lat: r.latitude, lon: r.longitude };
            const note = r.source === "snapped" && r.spoken_as ? voiceHe.snapped(r.spoken_as, r.label) : null;
            pendingRef.current = { place, prefs: prefsRef.current };
            setRes({ kind: "resolved", place, note });
            setTranscript(heard);
            say(note ? `${note}. ${voiceHe.detected(r.label)}` : voiceHe.detected(r.label), true);
            return;
          }
          if (r.status === "ambiguous" && r.candidates.length > 0) {
            pendingRef.current = null;
            setRes({ kind: "ambiguous", options: r.candidates.map((c) => ({ name: c.label, lat: c.latitude, lon: c.longitude })) });
            setTranscript(heard);
            say(voiceHe.pickOne, false);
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
      setTranscript(heard);
      if (found.ok) {
        pendingRef.current = { place: { name: found.destination_label, lat: found.latitude, lon: found.longitude }, prefs: prefsRef.current };
        say(voiceHe.detected(found.destination_label), true);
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
      <VoiceSearchButton onRecordingComplete={(a) => void handleAudio(a)} onError={handleError} busy={busy} disabled={disabled} autoStartSignal={listenSignal} autoStop={handsFree} />
      <label className="small">
        <input
          type="checkbox"
          checked={handsFree}
          onChange={(e) => {
            setHandsFree(e.target.checked);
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
            <input type="text" dir="auto" value={transcript} onChange={(e) => { setRes(null); pendingRef.current = null; setTranscript(e.target.value); }} />
          </label>
          {res ? (
            <div role="status">
              {res.kind === "resolved" && (
                <>
                  <p>{voiceHe.detected(res.place.name)}</p>
                  {res.note && <p>{res.note}</p>}
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => { onConfirmDestination(res.place, pendingRef.current?.prefs); close(); }}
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
                        <button type="button" className="tool-btn" disabled={disabled} onClick={() => { onConfirmDestination(o, prefsRef.current); close(); }}>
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
                onClick={() => {
                  onConfirmDestination({ name: parsed.destination_label, lat: parsed.latitude, lon: parsed.longitude }, pendingRef.current?.prefs);
                  close();
                }}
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
