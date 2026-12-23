import { useCallback, useEffect, useRef, useState } from "react";
import { Audio } from "expo-av";
import * as Speech from "expo-speech";
import { voice } from "@/api/client";
import { he } from "@/i18n/he";
import { planFromInterpretation, type VoicePlan, type VoiceSearch } from "./plan";

export type VoiceStatus = "idle" | "recording" | "processing" | "confirm";

export type SearchOutcome =
  | { ok: true; count: number; label: string; withinBudget: number | null }
  | { ok: false; reason: "place_not_found" | "failed" };

type Options = {
  hasResults: boolean;
  resultCount: number;
  /** Resolve the place, run the search and report what came back. */
  onSearch: (s: VoiceSearch) => Promise<SearchOutcome>;
  onSort: (by: "price" | "distance") => void;
};

const MAX_RECORDING_MS = 15_000; // server caps uploads at 2 MB; ~15 s of AAC is well under it

export function useVoiceSearch({ hasResults, resultCount, onSearch, onSort }: Options) {
  const [status, setStatus] = useState<VoiceStatus>("idle");
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState<VoiceSearch | null>(null);
  const recording = useRef<Audio.Recording | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const say = useCallback((text: string) => {
    setMessage(text);
    Speech.stop();
    Speech.speak(text, { language: "he-IL" });
  }, []);

  const runSearch = useCallback(
    async (s: VoiceSearch) => {
      setStatus("processing");
      setMessage(he.voice.searching(s.destinationText));
      const r = await onSearch(s);
      setStatus("idle");
      if (!r.ok) {
        say(r.reason === "place_not_found" ? he.voice.placeNotFound(s.destinationText) : he.voice.unavailable);
        return;
      }
      if (r.count === 0) return say(he.voice.none);
      const base = he.voice.found(r.count, r.label);
      say(
        r.withinBudget !== null && s.maxPricePerHour !== null
          ? `${base}. ${he.voice.foundBudget(r.withinBudget, r.count, s.maxPricePerHour)}`
          : base,
      );
    },
    [onSearch, say],
  );

  const execute = useCallback(
    async (plan: VoicePlan) => {
      if (plan.kind === "message") {
        setStatus("idle");
        return say(plan.message);
      }
      if (plan.kind === "sort") {
        setStatus("idle");
        onSort(plan.by);
        return say(plan.by === "price" ? "ממיין לפי מחיר" : "ממיין לפי מרחק");
      }
      if (plan.needsConfirmation) {
        setPending(plan.search);
        setStatus("confirm");
        return say(he.voice.confirmAsk(plan.search.destinationText));
      }
      await runSearch(plan.search);
    },
    [onSort, runSearch, say],
  );

  const finish = useCallback(async () => {
    const rec = recording.current;
    recording.current = null;
    if (timer.current) clearTimeout(timer.current);
    if (!rec) return;
    setStatus("processing");
    setMessage(he.voice.thinking);
    try {
      await rec.stopAndUnloadAsync();
      await Audio.setAudioModeAsync({ allowsRecordingIOS: false }); // let speech use the speaker
      const uri = rec.getURI();
      if (!uri) throw new Error("no audio");
      const { transcript } = await voice.transcribe(uri);
      const interpretation = await voice.interpret(transcript, { hasResults, resultCount });
      await execute(planFromInterpretation(interpretation));
    } catch (e: any) {
      setStatus("idle");
      // 422 = no speech detected; anything else (503, network) = service unavailable.
      say(e?.status === 422 ? he.voice.notHeard : he.voice.unavailable);
    }
  }, [execute, hasResults, resultCount, say]);

  const start = useCallback(async () => {
    Speech.stop();
    setPending(null);
    const perm = await Audio.requestPermissionsAsync();
    if (!perm.granted) return say(he.voice.permissionDenied);
    try {
      await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });
      const { recording: rec } = await Audio.Recording.createAsync(Audio.RecordingOptionsPresets.HIGH_QUALITY);
      recording.current = rec;
      setStatus("recording");
      setMessage(he.voice.listening);
      timer.current = setTimeout(() => void finish(), MAX_RECORDING_MS);
    } catch {
      setStatus("idle");
      say(he.voice.unavailable);
    }
  }, [finish, say]);

  const toggle = useCallback(() => {
    if (status === "recording") void finish();
    else if (status === "idle" || status === "confirm") void start();
  }, [finish, start, status]);

  const confirm = useCallback(() => {
    if (pending) void runSearch(pending);
    setPending(null);
  }, [pending, runSearch]);

  const dismiss = useCallback(() => {
    Speech.stop();
    setPending(null);
    setMessage(null);
    setStatus("idle");
  }, []);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
      Speech.stop();
      void recording.current?.stopAndUnloadAsync().catch(() => {});
    },
    [],
  );

  return { status, message, pending, toggle, confirm, dismiss };
}
