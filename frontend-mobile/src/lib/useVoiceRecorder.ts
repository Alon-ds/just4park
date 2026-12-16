import { useCallback, useEffect, useRef, useState } from "react";
import { Audio } from "expo-av";
import * as FileSystem from "expo-file-system";

export const MAX_RECORDING_MS = 20_000;
// HIGH_QUALITY records AAC in an .m4a container on both iOS and Android; the API accepts audio/mp4.
export const RECORDING_MIME_TYPE = "audio/mp4";

export type VoiceRecorderStatus = "idle" | "requesting" | "recording" | "error";
export type VoiceRecorderError = "denied" | "failed";

export interface VoiceRecording {
  uri: string;
  mimeType: string;
  durationMs: number;
  limitReached: boolean;
}

export async function deleteRecording(uri: string): Promise<void> {
  try {
    await FileSystem.deleteAsync(uri, { idempotent: true });
  } catch {
    /* the file is in the app cache, which the OS clears */
  }
}

export function useVoiceRecorder(onRecorded: (recording: VoiceRecording) => void) {
  const [status, setStatus] = useState<VoiceRecorderStatus>("idle");
  const [error, setError] = useState<VoiceRecorderError | null>(null);
  const [elapsedMs, setElapsedMs] = useState(0);

  const recordingRef = useRef<Audio.Recording | null>(null);
  const requestIdRef = useRef(0);
  const onRecordedRef = useRef(onRecorded);
  onRecordedRef.current = onRecorded;

  const release = useCallback(async (recording: Audio.Recording | null): Promise<string | null> => {
    if (!recording) return null;
    try {
      await recording.stopAndUnloadAsync();
    } catch {
      /* already stopped */
    }
    try {
      await Audio.setAudioModeAsync({ allowsRecordingIOS: false });
    } catch {
      /* audio mode is best effort */
    }
    return recording.getURI();
  }, []);

  const finish = useCallback(
    async (limitReached: boolean) => {
      const recording = recordingRef.current;
      if (!recording) return;
      recordingRef.current = null;
      const requestId = requestIdRef.current;
      const info = await recording.getStatusAsync().catch(() => null);
      const uri = await release(recording);
      if (requestIdRef.current !== requestId) {
        if (uri) void deleteRecording(uri);
        return;
      }
      if (!uri) {
        setError("failed");
        setStatus("error");
        return;
      }
      const durationMs = Math.min(info?.durationMillis ?? 0, MAX_RECORDING_MS);
      setElapsedMs(durationMs);
      setStatus("idle");
      onRecordedRef.current({ uri, mimeType: RECORDING_MIME_TYPE, durationMs, limitReached });
    },
    [release],
  );

  const start = useCallback(async () => {
    if (recordingRef.current) return;
    const requestId = ++requestIdRef.current;
    setError(null);
    setElapsedMs(0);
    setStatus("requesting");
    try {
      const permission = await Audio.requestPermissionsAsync();
      if (requestIdRef.current !== requestId) return;
      if (!permission.granted) {
        setError("denied");
        setStatus("error");
        return;
      }
      await Audio.setAudioModeAsync({ allowsRecordingIOS: true, playsInSilentModeIOS: true });
      let autoStopped = false;
      const { recording } = await Audio.Recording.createAsync(
        Audio.RecordingOptionsPresets.HIGH_QUALITY,
        (info) => {
          if (requestIdRef.current !== requestId) return;
          setElapsedMs(Math.min(info.durationMillis, MAX_RECORDING_MS));
          if (info.durationMillis >= MAX_RECORDING_MS && !autoStopped) {
            autoStopped = true;
            void finish(true);
          }
        },
        200,
      );
      // Cancelled or unmounted while the system permission prompt or recorder start was pending.
      if (requestIdRef.current !== requestId) {
        void release(recording).then((uri) => (uri ? deleteRecording(uri) : undefined));
        return;
      }
      recordingRef.current = recording;
      setStatus("recording");
    } catch {
      if (requestIdRef.current !== requestId) return;
      setError("failed");
      setStatus("error");
    }
  }, [finish, release]);

  const stop = useCallback(() => {
    void finish(false);
  }, [finish]);

  const cancel = useCallback(() => {
    requestIdRef.current += 1;
    const recording = recordingRef.current;
    recordingRef.current = null;
    void release(recording).then((uri) => (uri ? deleteRecording(uri) : undefined));
    setError(null);
    setElapsedMs(0);
    setStatus("idle");
  }, [release]);

  useEffect(
    () => () => {
      requestIdRef.current += 1;
      const recording = recordingRef.current;
      recordingRef.current = null;
      void release(recording).then((uri) => (uri ? deleteRecording(uri) : undefined));
    },
    [release],
  );

  return { status, error, elapsedMs, start, stop, cancel };
}
