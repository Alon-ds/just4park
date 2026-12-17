import React, { useEffect, useMemo, useRef, useState } from "react";
import { View, Text, TextInput, Pressable, StyleSheet, ActivityIndicator } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { colors, radius, space } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { voice, type ApiError } from "@/api/client";
import { deleteRecording, useVoiceRecorder, type VoiceRecording } from "@/lib/useVoiceRecorder";
import { hebrewVoiceAvailable, readMuted, saveMuted, speakHebrew, stopSpeaking } from "@/lib/speech";
import { parseVoiceCommand, type VoiceCommand, type VoicePlaceMatch } from "@/lib/voice/voiceCommand";

export interface VoiceDestination {
  name: string;
  lat: number;
  lng: number;
}

export interface VoiceFollowUpResult {
  message: string;
  /** Leaving the screen or the app needs the user's tap; it is never done by voice alone. */
  action?: { label: string; onPress: () => void };
}

function formatElapsed(ms: number): string {
  const total = Math.floor(ms / 1000);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function transcriptionError(err: unknown): string {
  const code = (err as Partial<ApiError> | null)?.code;
  return (code && he.voice.errors[code]) || he.voice.generic;
}

export interface VoiceSearchPanelProps {
  onDestination: (place: VoiceDestination) => void;
  /** Runs a follow-up on the current results. Only the map screen has results, so only it passes this. */
  onFollowUp?: (command: VoiceCommand) => VoiceFollowUpResult;
}

/** Records a short request, shows an editable transcript and acts only after the user confirms a place. */
export function VoiceSearchPanel({ onDestination, onFollowUp }: VoiceSearchPanelProps) {
  const [transcribing, setTranscribing] = useState(false);
  const [transcript, setTranscript] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [followUp, setFollowUp] = useState<VoiceFollowUpResult | null>(null);
  const [speechReady, setSpeechReady] = useState(false);
  const [muted, setMuted] = useState(false);
  const attemptRef = useRef(0);
  const mutedRef = useRef(false);
  const speechReadyRef = useRef(false);
  const onFollowUpRef = useRef(onFollowUp);
  onFollowUpRef.current = onFollowUp;

  useEffect(() => {
    let alive = true;
    void Promise.all([hebrewVoiceAvailable(), readMuted()]).then(([ready, wasMuted]) => {
      if (!alive) return;
      speechReadyRef.current = ready;
      mutedRef.current = wasMuted;
      setSpeechReady(ready);
      setMuted(wasMuted);
    });
    return () => {
      alive = false;
      attemptRef.current += 1;
      stopSpeaking();
    };
  }, []);

  const speak = (text: string) => {
    if (speechReadyRef.current && !mutedRef.current) speakHebrew(text);
  };

  const toggleMuted = () => {
    const next = !muted;
    mutedRef.current = next;
    setMuted(next);
    void saveMuted(next);
    if (next) stopSpeaking();
  };

  const runFollowUp = (command: VoiceCommand) => {
    const result = onFollowUpRef.current?.(command);
    if (!result) return;
    setFollowUp(result);
    speak(result.message);
  };

  const handleRecorded = (recording: VoiceRecording) => {
    const attempt = ++attemptRef.current;
    setTranscribing(true);
    setTranscript(null);
    setFollowUp(null);
    setMessage(recording.limitReached ? he.voice.limitReached : null);
    voice
      .transcribe(recording)
      .then((result) => {
        if (attemptRef.current !== attempt) return;
        setTranscript(result.transcript);
        const spoken = parseVoiceCommand(result.transcript);
        if (spoken.status === "command") runFollowUp(spoken);
        else if (spoken.reason === "transaction") speak(he.voice.transactionNeedsScreen);
      })
      .catch((err: unknown) => {
        if (attemptRef.current === attempt) setMessage(transcriptionError(err));
      })
      .finally(() => {
        void deleteRecording(recording.uri);
        if (attemptRef.current === attempt) setTranscribing(false);
      });
  };

  const { status, error, elapsedMs, start, stop, cancel } = useVoiceRecorder(handleRecorded);
  const command = useMemo(() => (transcript === null ? null : parseVoiceCommand(transcript)), [transcript]);

  const discard = () => {
    attemptRef.current += 1;
    stopSpeaking();
    setTranscribing(false);
    setTranscript(null);
    setMessage(null);
    setFollowUp(null);
  };

  const choose = (place: VoicePlaceMatch) => {
    onDestination({ name: place.name, lat: place.lat, lng: place.lon });
    discard();
  };

  const editTranscript = (text: string) => {
    setTranscript(text);
    setFollowUp(null);
  };

  const idle = status === "idle" || status === "error";
  const hint =
    command?.status === "not_found" ? he.voice.destinationNotFound
    : command?.status === "unsupported" ? (command.reason === "transaction" ? he.voice.transactionNeedsScreen : he.voice.commandUnsupported)
    : command?.status === "command" && !onFollowUp ? he.voice.followUpOnMap
    : null;

  return (
    <View style={styles.root}>
      {idle && !transcribing && (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={he.voice.startAria}
          onPress={() => { discard(); void start(); }}
          style={({ pressed }) => [styles.action, pressed && styles.pressed]}
        >
          <Ionicons name="mic" size={18} color={colors.text} />
          <Text style={styles.actionText}>{he.voice.start}</Text>
        </Pressable>
      )}

      {status === "requesting" && (
        <View style={styles.line}>
          <Text style={styles.muted} accessibilityLiveRegion="polite">{he.voice.requesting}</Text>
          <Pressable accessibilityRole="button" onPress={cancel}><Text style={styles.link}>{he.voice.cancel}</Text></Pressable>
        </View>
      )}

      {status === "recording" && (
        <View style={styles.line}>
          <Text style={styles.muted} accessibilityLiveRegion="polite">{he.voice.recording} {formatElapsed(elapsedMs)}</Text>
          <Pressable accessibilityRole="button" onPress={stop}><Text style={styles.link}>{he.voice.stop}</Text></Pressable>
          <Pressable accessibilityRole="button" onPress={cancel}><Text style={styles.link}>{he.voice.cancel}</Text></Pressable>
        </View>
      )}

      {transcribing && (
        <View style={styles.line}>
          <ActivityIndicator size="small" color={colors.textSecondary} />
          <Text style={styles.muted} accessibilityLiveRegion="polite">{he.voice.transcribing}</Text>
          <Pressable accessibilityRole="button" onPress={discard}><Text style={styles.link}>{he.voice.cancel}</Text></Pressable>
        </View>
      )}

      {status === "error" && error && (
        <Text style={styles.alert} accessibilityRole="alert">{error === "denied" ? he.voice.denied : he.voice.failed}</Text>
      )}
      {message && <Text style={styles.alert} accessibilityRole="alert">{message}</Text>}

      {transcript !== null && (
        <View>
          <Text style={styles.muted}>{he.voice.transcriptLabel}</Text>
          <TextInput
            value={transcript}
            onChangeText={editTranscript}
            style={styles.input}
            textAlign="right"
            accessibilityLabel={he.voice.transcriptLabel}
          />
        </View>
      )}

      {command?.status === "matched" && (
        <View style={styles.line}>
          <Text style={styles.muted}>{he.voice.foundDestination} <Text style={styles.strong}>{command.matches[0].name}</Text></Text>
          <Pressable accessibilityRole="button" onPress={() => choose(command.matches[0])} style={styles.confirm}>
            <Text style={styles.confirmText}>{he.voice.confirmDestination}</Text>
          </Pressable>
        </View>
      )}

      {command?.status === "ambiguous" && (
        <View accessibilityRole="menu">
          <Text style={styles.muted}>{he.voice.chooseDestination}</Text>
          {command.matches.map((match) => (
            <Pressable key={match.id} accessibilityRole="button" onPress={() => choose(match)} style={styles.choice}>
              <Text style={styles.strong}>{match.name}</Text>
            </Pressable>
          ))}
        </View>
      )}

      {/* Typing never runs a command: after an edit the user taps to run it. */}
      {command?.status === "command" && onFollowUp && followUp === null && (
        <Pressable accessibilityRole="button" onPress={() => runFollowUp(command)} style={styles.confirm}>
          <Text style={styles.confirmText}>{he.voice.runCommand}</Text>
        </Pressable>
      )}

      {followUp && (
        <View style={styles.line}>
          <Text style={styles.muted} accessibilityLiveRegion="polite">{followUp.message}</Text>
          {followUp.action && (
            <Pressable accessibilityRole="button" onPress={followUp.action.onPress} style={styles.confirm}>
              <Text style={styles.confirmText}>{followUp.action.label}</Text>
            </Pressable>
          )}
        </View>
      )}

      {hint && <Text style={styles.muted} accessibilityLiveRegion="polite">{hint}</Text>}

      {speechReady && (
        <Pressable accessibilityRole="button" accessibilityState={{ selected: muted }} onPress={toggleMuted}>
          <Text style={styles.link}>{muted ? he.voice.unmute : he.voice.mute}</Text>
        </Pressable>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { paddingHorizontal: space[4], paddingVertical: space[2], gap: space[2] },
  action: {
    flexDirection: "row-reverse", alignItems: "center", gap: space[2], alignSelf: "flex-end",
    minHeight: 44, paddingHorizontal: space[3], borderRadius: radius.md, backgroundColor: colors.surfaceRaised,
  },
  pressed: { opacity: 0.7 },
  actionText: { fontSize: 15, color: colors.text, fontWeight: "500" },
  line: { flexDirection: "row-reverse", alignItems: "center", gap: space[3], flexWrap: "wrap" },
  muted: { fontSize: 13, color: colors.textSecondary, textAlign: "right" },
  link: { fontSize: 14, color: colors.text, fontWeight: "600", minHeight: 44, textAlignVertical: "center" },
  alert: { fontSize: 13, color: colors.text, textAlign: "right" },
  strong: { fontSize: 15, color: colors.text, fontWeight: "600" },
  input: {
    marginTop: space[1], fontSize: 16, color: colors.text, backgroundColor: colors.surfaceRaised,
    borderRadius: radius.md, paddingHorizontal: space[3], minHeight: 46,
  },
  confirm: { minHeight: 44, paddingHorizontal: space[4], borderRadius: radius.md, backgroundColor: colors.text, justifyContent: "center" },
  confirmText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  choice: { minHeight: 44, justifyContent: "center", paddingVertical: space[2] },
});
