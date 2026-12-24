import { useCallback, useEffect, useRef, useState } from "react";
import { Audio } from "expo-av";
import * as Speech from "expo-speech";
import { voice, type VoiceResolution } from "@/api/client";
import { he } from "@/i18n/he";
import { announceResolution, confirmPrompt, decideAfterResolve, isWorthSaying } from "./announce.ts";
import { parseSpokenAnswer } from "./answer.ts";
import { planFromInterpretation, type VoicePlan, type VoiceSearch } from "./plan.ts";
import { nearPoint, ORIGIN_TIMEOUT_MS, pickOrigin, type LatLng } from "./origin.ts";
import { sanitizeForLog } from "./sanitize.ts";
import { createEndpointDetector } from "./vad.ts";

export type VoiceStatus = "idle" | "recording" | "processing" | "speaking" | "confirm";

export type Resolved = { label: string; lat: number; lng: number };
/** A search the server has already placed on the map. */
export type ResolvedSearch = VoiceSearch & { resolved: Resolved };
/** Waiting for a yes. `resolved` is set once the server has resolved the place, so confirming never resolves twice. */
type PendingSearch = VoiceSearch & { resolved?: Resolved };

export type SearchOutcome =
  | { ok: true; count: number; label: string; withinBudget: number | null }
  | { ok: false; reason: "place_not_found" | "failed" };

/** What the hook needs to know about a result in order to read it aloud. */
export type LotBrief = { name: string; total?: number | null; walkMinutes?: number | null };

type Options = {
  /** Server-side destination resolution (landmarks, streets, snapping to the nearest known place). */
  resolve: (text: string, near?: { lat: number; lon: number }) => Promise<VoiceResolution>;
  /** Run the search at the already resolved coordinates and report what came back. */
  onSearch: (s: ResolvedSearch) => Promise<SearchOutcome>;
  onSort: (by: "price" | "distance") => void;
  /** Always the live, currently displayed results (read through a ref, never a stale render). */
  getLots: () => LotBrief[];
  onSelectLot: (index: number) => void;
  onNavigate: (index: number) => void;
  /** Called with the origin to search from (null = search near the destination only). */
  setOrigin?: (o: LatLng | null) => void;
  /** Reads the device position now (foreground permission only). Null when unavailable. */
  refreshOrigin: () => Promise<LatLng | null>;
  /** The position the app read at start, with its timestamp (Date.now()), so one failed refresh does not discard it. */
  initialOrigin?: { value: LatLng; at: number } | null;
};

const MAX_RECORDING_MS = 15_000; // server caps uploads at 2 MB; ~15 s of AAC is well under it
const MAX_IDLE_ROUNDS = 2; // hands-free stops itself after this many rounds of silence
const METERING_INTERVAL_MS = 100;

const RECORDING_OPTIONS = { ...Audio.RecordingOptionsPresets.HIGH_QUALITY, isMeteringEnabled: true };

function speakAsync(text: string): Promise<void> {
  return new Promise((resolve) => {
    Speech.stop();
    Speech.speak(text, {
      language: "he-IL",
      onDone: () => resolve(),
      onStopped: () => resolve(),
      onError: () => resolve(),
    });
  });
}

/** In development the real cause is appended to the spoken/visible message; in production it stays generic. */
function withDetail(base: string, e: any): string {
  const detail = e?.status ?? e?.code ?? e?.message ?? String(e);
  if (__DEV__) console.warn("[voice] failed:", detail, sanitizeForLog(e?.body) ?? "");
  return __DEV__ ? `${base} [${detail}]` : base;
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

function describeLot(lot: LotBrief, rank: number): string {
  const parts = [`${rank}. ${lot.name}`];
  if (typeof lot.total === "number") parts.push(`${Math.round(lot.total)} שקלים`);
  if (typeof lot.walkMinutes === "number") parts.push(`${Math.round(lot.walkMinutes)} דקות הליכה`);
  return parts.join(", ");
}

export function useVoiceSearch(options: Options) {
  const opts = useRef(options);
  opts.current = options;

  const [status, setStatus] = useState<VoiceStatus>("idle");
  const [message, setMessage] = useState<string | null>(null);
  const [handsFree, setHandsFree] = useState(false);
  const [pending, setPendingState] = useState<PendingSearch | null>(null);

  const pendingRef = useRef<PendingSearch | null>(null);
  const recording = useRef<Audio.Recording | null>(null);
  const finishRecording = useRef<(() => void) | null>(null); // resolves the current listen early (manual stop)
  const session = useRef(0); // bumping it cancels any hands-free loop in flight
  const lotIndex = useRef(0);
  const busy = useRef(false);
  const originRef = useRef<{ value: LatLng | null; at: number }>({ value: null, at: 0 });
  const originFetch = useRef<Promise<LatLng | null> | null>(null);

  /** Starts a position refresh in parallel with the recording; never throws. */
  const startOriginRefresh = () => {
    originFetch.current = Promise.race([
      opts.current.refreshOrigin().catch(() => null),
      sleep(ORIGIN_TIMEOUT_MS).then(() => null),
    ]);
  };
  /** Waits for the refresh started at recording time and applies the freshness rule. Returns true when no usable position exists. Silent. */
  const settleOrigin = async (): Promise<boolean> => {
    const fresh = (await originFetch.current) ?? null;
    originFetch.current = null;
    const seed = opts.current.initialOrigin; // the app-start fix arrives after this hook's first render
    if (seed && seed.at > originRef.current.at) originRef.current = seed;
    const prev = originRef.current;
    const { origin, stale } = pickOrigin(fresh, prev.value, Date.now() - prev.at);
    originRef.current = fresh ? { value: fresh, at: Date.now() } : { value: origin, at: prev.at };
    opts.current.setOrigin?.(origin);
    return stale;
  };

  const setPending = (v: PendingSearch | null) => {
    pendingRef.current = v;
    setPendingState(v);
  };

  const say = useCallback(async (text: string) => {
    setMessage(text);
    setStatus("speaking");
    await speakAsync(text);
  }, []);

  /** Records one utterance. Resolves with the file, or null when nothing was said or it was cancelled. */
  const listen = useCallback(async (auto: boolean, id: number): Promise<string | null> => {
    const perm = await Audio.requestPermissionsAsync();
    if (!perm.granted) throw Object.assign(new Error("permission"), { code: "permission" });
    await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });

    const detector = createEndpointDetector({ maxMs: MAX_RECORDING_MS });
    let outcome = "end" as "end" | "no_speech" | "manual";
    let done!: () => void;
    const ended = new Promise<void>((r) => (done = r));
    finishRecording.current = () => {
      outcome = "manual";
      done();
    };

    const { recording: rec } = await Audio.Recording.createAsync(
      RECORDING_OPTIONS,
      (st) => {
        if (!st.isRecording) return;
        const verdict = detector.push(st.metering ?? -160, st.durationMillis);
        if (verdict === "continue") return;
        // Manual mode is "tap to stop"; only hands-free ends on silence.
        if (auto || verdict === "no_speech") {
          outcome = verdict === "no_speech" ? "no_speech" : "end";
          done();
        }
      },
      METERING_INTERVAL_MS,
    );
    recording.current = rec;
    startOriginRefresh();
    setStatus("recording");
    setMessage(he.voice.listening);
    await ended;

    finishRecording.current = null;
    recording.current = null;
    await rec.stopAndUnloadAsync().catch(() => {});
    await Audio.setAudioModeAsync({ allowsRecordingIOS: false }); // let speech use the speaker
    if (session.current !== id && auto) return null;
    return outcome === "no_speech" ? null : rec.getURI();
  }, []);

  const readLot = useCallback(
    async (index: number) => {
      const lots = opts.current.getLots();
      if (lots.length === 0) return say(he.voice.none);
      const i = Math.min(Math.max(index, 0), lots.length - 1);
      lotIndex.current = i;
      opts.current.onSelectLot(i);
      const edge = i !== index ? (index < 0 ? " זו הראשונה" : " זו האחרונה") : "";
      await say(describeLot(lots[i], i + 1) + edge);
    },
    [say],
  );

  const runSearch = useCallback(
    async (s: PendingSearch, sessionId?: number) => {
      const id = sessionId ?? session.current; // stop or dismiss bumps it; a search that outlives it must go quiet
      const stale = () => session.current !== id;
      setStatus("processing");
      let announced: Promise<void> | null = null;
      let resolved = s.resolved; // present only when the user already said yes to this resolved place
      if (!resolved) {
        setMessage(he.voice.searching(s.destinationText));
        let res: VoiceResolution;
        try {
          res = await opts.current.resolve(s.destinationText, nearPoint(originRef.current.value));
        } catch (e: any) {
          if (stale()) return;
          return say(withDetail(he.voice.unavailable, e));
        }
        if (stale()) return;
        const { message: text } = announceResolution(res);
        const decision = decideAfterResolve(res, false);
        if (decision === "stop") return say(text);
        if (res.status === "ambiguous") {
          const c = res.candidates[0];
          if (!c) return say(he.voice.notFound);
          resolved = { label: c.label, lat: c.latitude, lng: c.longitude };
        } else {
          if (res.latitude == null || res.longitude == null || !res.label) return say(he.voice.notFound);
          resolved = { label: res.label, lat: res.latitude, lng: res.longitude };
        }
        if (decision === "ask") {
          setPending({ ...s, resolved });
          setStatus("confirm");
          setMessage(text);
          return speakAsync(text);
        }
        // The driver hears the choice while the search is already running.
        if (isWorthSaying(res)) announced = say(text);
        else setMessage(text);
      }
      setStatus("processing");
      const r = await opts.current.onSearch({ ...s, resolved });
      await announced; // speaking the results would cut it off
      if (stale()) return;
      if (!r.ok) {
        return say(r.reason === "place_not_found" ? he.voice.placeNotFound(s.destinationText) : he.voice.unavailable);
      }
      if (r.count === 0) return say(he.voice.none);
      const base = he.voice.found(r.count, r.label);
      await say(
        r.withinBudget !== null && s.maxPricePerHour !== null
          ? `${base}. ${he.voice.foundBudget(r.withinBudget, r.count, s.maxPricePerHour)}`
          : base,
      );
      if (stale()) return;
      await readLot(0);
    },
    [readLot, say],
  );

  const execute = useCallback(
    async (plan: VoicePlan, id: number, originStale: boolean) => {
      const stale = () => session.current !== id;
      switch (plan.kind) {
        case "message":
          return say(plan.message);
        case "sort":
          opts.current.onSort(plan.by);
          await say(plan.by === "price" ? "ממיין לפי מחיר" : "ממיין לפי מרחק");
          return readLot(0);
        case "read":
          return readLot(
            plan.action === "first" ? 0
              : plan.action === "next" ? lotIndex.current + 1
              : plan.action === "previous" ? lotIndex.current - 1
              : lotIndex.current,
          );
        case "navigate":
          if (opts.current.getLots().length === 0) return say(he.voice.none);
          opts.current.onNavigate(lotIndex.current);
          return say(he.voice.navigating);
        case "search": {
          if (originStale) {
            await say(he.voice.originUnavailable); // only a search needs a position
            if (stale()) return;
          }
          if (plan.needsConfirmation) {
            const q = confirmPrompt(plan.search.destinationText, plan.ignoredNotes);
            setPending(plan.search);
            setStatus("confirm");
            setMessage(q);
            return speakAsync(q);
          }
          return runSearch(plan.search, id);
        }
      }
    },
    [readLot, runSearch, say],
  );

  /** One utterance in, one action out. Returns false when voice should stop (service down, no permission). */
  const handleUtterance = useCallback(
    async (uri: string): Promise<boolean> => {
      const id = session.current; // a stop or dismiss during any await below must silence everything after it
      const stale = () => session.current !== id;
      setStatus("processing");
      setMessage(he.voice.thinking);
      try {
        const { transcript } = await voice.transcribe(uri);
        if (stale()) return true;
        const pendingSearch = pendingRef.current;
        if (pendingSearch) {
          const answer = parseSpokenAnswer(transcript);
          if (answer === "yes") {
            setPending(null);
            await settleOrigin(); // the recording started a refresh; the search must use its result, not an old position
            if (stale()) return true;
            await runSearch(pendingSearch, id);
            return true;
          }
          if (answer === "no") {
            setPending(null);
            await say(he.voice.askAgain);
            return true;
          }
          setPending(null); // anything else is a new request
        }
        const originStale = await settleOrigin();
        if (stale()) return true;
        const lots = opts.current.getLots();
        const interpretation = await voice.interpret(transcript, { hasResults: lots.length > 0, resultCount: lots.length });
        if (stale()) return true;
        await execute(planFromInterpretation(interpretation), id, originStale);
        return true;
      } catch (e: any) {
        if (e?.status === 422) {
          await say(he.voice.notHeard);
          return true;
        }
        await say(withDetail(he.voice.unavailable, e));
        return false;
      }
    },
    [execute, runSearch, say],
  );

  const stopAll = useCallback(() => {
    session.current += 1;
    Speech.stop();
    finishRecording.current?.();
    void recording.current?.stopAndUnloadAsync().catch(() => {});
    busy.current = false;
    setHandsFree(false);
    setPending(null);
    setStatus("idle");
  }, []);

  const runHandsFree = useCallback(async () => {
    const id = ++session.current;
    setHandsFree(true);
    let idle = 0;
    try {
      await say(he.voice.handsFreeOn);
      while (session.current === id) {
        await sleep(250); // let the tail of our own speech die out before opening the mic
        const uri = await listen(true, id);
        if (session.current !== id) break;
        if (!uri) {
          idle += 1;
          if (idle >= MAX_IDLE_ROUNDS) {
            await say(he.voice.handsFreeOff);
            break;
          }
          const p = pendingRef.current;
          await say(p ? he.voice.confirmAsk(p.resolved?.label ?? p.destinationText) : he.voice.askAgain);
          continue;
        }
        idle = 0;
        if (!(await handleUtterance(uri))) break;
      }
    } catch (e: any) {
      setMessage(e?.code === "permission" ? he.voice.permissionDenied : withDetail(he.voice.unavailable, e));
    } finally {
      if (session.current === id) {
        setHandsFree(false);
        setPending(null);
        setStatus("idle");
      }
    }
  }, [handleUtterance, listen, say]);

  /** Manual mode: tap to start, tap again to stop and send. */
  const runManual = useCallback(async () => {
    const id = ++session.current;
    try {
      const uri = await listen(false, id);
      if (uri) await handleUtterance(uri);
      else await say(he.voice.notHeard);
    } catch (e: any) {
      await say(e?.code === "permission" ? he.voice.permissionDenied : withDetail(he.voice.unavailable, e));
    } finally {
      busy.current = false;
      setStatus((s) => (s === "confirm" ? s : "idle"));
    }
  }, [handleUtterance, listen, say]);

  const toggle = useCallback(() => {
    if (handsFree) return stopAll();
    if (status === "recording") return finishRecording.current?.();
    if (busy.current) return;
    busy.current = true;
    Speech.stop();
    void runManual();
  }, [handsFree, runManual, status, stopAll]);

  const toggleHandsFree = useCallback(() => {
    if (handsFree) return stopAll();
    if (busy.current) return;
    busy.current = true;
    void runHandsFree().finally(() => {
      busy.current = false;
    });
  }, [handsFree, runHandsFree, stopAll]);

  const confirm = useCallback(() => {
    const p = pendingRef.current;
    setPending(null);
    if (!p) return;
    const id = session.current;
    startOriginRefresh(); // no recording happened for this tap, so take a fresh position now
    setStatus("processing");
    void (async () => {
      await settleOrigin();
      if (session.current !== id) return;
      await runSearch(p, id);
    })().finally(() => setStatus((s) => (session.current === id ? "idle" : s)));
  }, [runSearch]);

  const dismiss = useCallback(() => {
    if (handsFree) return stopAll();
    session.current += 1; // cancels a manual-mode search that is still resolving or running
    Speech.stop();
    setPending(null);
    setMessage(null);
    setStatus("idle");
  }, [handsFree, stopAll]);

  useEffect(() => () => stopAll(), [stopAll]);

  return { status, message, pending, handsFree, toggle, toggleHandsFree, confirm, dismiss };
}
