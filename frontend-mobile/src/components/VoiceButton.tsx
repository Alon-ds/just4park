import React from "react";
import { View, Text, Pressable, StyleSheet, ActivityIndicator } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import * as Haptics from "expo-haptics";
import { colors, radius, space, shadow } from "@/theme/tokens";
import { he } from "@/i18n/he";
import type { VoiceStatus } from "@/voice/useVoiceSearch";

type Props = {
  status: VoiceStatus;
  message: string | null;
  handsFree: boolean;
  onToggle: () => void;
  onToggleHandsFree: () => void;
  onConfirm: () => void;
  onDismiss: () => void;
};

/** One large mic button plus a status line. While recording it turns red; a second tap ends the recording. */
export function VoiceButton({ status, message, handsFree, onToggle, onToggleHandsFree, onConfirm, onDismiss }: Props) {
  const recording = status === "recording";
  const busy = status === "processing" && !handsFree; // in hands-free the button always stops the session
  return (
    <View style={styles.wrap} pointerEvents="box-none">
      {message ? (
        <View style={styles.bubble}>
          <Text style={styles.bubbleText} accessibilityLiveRegion="polite">{message}</Text>
          {status === "confirm" ? (
            <View style={styles.row}>
              <Pressable onPress={onConfirm} style={[styles.pill, styles.pillPrimary]} accessibilityRole="button">
                <Text style={styles.pillPrimaryText}>{he.voice.confirmYes}</Text>
              </Pressable>
              <Pressable onPress={onDismiss} style={styles.pill} accessibilityRole="button">
                <Text style={styles.pillText}>{he.voice.confirmNo}</Text>
              </Pressable>
            </View>
          ) : status === "idle" ? (
            <Pressable onPress={onDismiss} hitSlop={10} accessibilityLabel={he.common.close} style={styles.close}>
              <Ionicons name="close" size={16} color={colors.textTertiary} />
            </Pressable>
          ) : null}
        </View>
      ) : null}
      <Pressable
        onPress={() => {
          void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
          onToggleHandsFree();
        }}
        accessibilityRole="switch"
        accessibilityState={{ checked: handsFree }}
        accessibilityLabel={he.voice.handsFree}
        style={[styles.handsFree, handsFree && styles.handsFreeOn]}
      >
        <Ionicons name="car-outline" size={16} color={handsFree ? colors.primaryOnText : colors.text} />
        <Text style={[styles.handsFreeText, handsFree && { color: colors.primaryOnText }]}>
          {handsFree ? "מקשיב ברציפות · לחץ לעצירה" : he.voice.handsFree}
        </Text>
      </Pressable>
      <Pressable
        onPress={() => {
          void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
          onToggle();
        }}
        disabled={busy}
        accessibilityRole="button"
        accessibilityLabel={recording ? he.voice.listening : he.voice.tapToSpeak}
        accessibilityHint={handsFree ? he.voice.handsFreeOff : undefined}
        style={({ pressed }) => [styles.mic, recording && styles.micRecording, pressed && { opacity: 0.85 }]}
      >
        {busy ? <ActivityIndicator color={colors.primaryOnText} /> : (
          <Ionicons name={recording ? "stop" : "mic"} size={28} color={colors.primaryOnText} />
        )}
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: "center", gap: space[3] },
  mic: {
    width: 64, height: 64, borderRadius: 32,
    backgroundColor: colors.primary,
    alignItems: "center", justifyContent: "center",
    ...shadow.floating,
  },
  handsFree: {
    flexDirection: "row-reverse", alignItems: "center", gap: space[2],
    paddingHorizontal: space[4], paddingVertical: space[2],
    borderRadius: radius.pill, backgroundColor: colors.bg, ...shadow.card,
  },
  handsFreeOn: { backgroundColor: colors.primary },
  handsFreeText: { fontSize: 13, color: colors.text, fontWeight: "500" },
  micRecording: { backgroundColor: colors.full },
  bubble: {
    maxWidth: 320,
    backgroundColor: colors.bg,
    borderRadius: radius.xl,
    paddingHorizontal: space[4], paddingVertical: space[3],
    ...shadow.card,
  },
  bubbleText: { fontSize: 15, color: colors.text, textAlign: "right" },
  row: { flexDirection: "row-reverse", gap: space[2], marginTop: space[3] },
  pill: { paddingHorizontal: space[4], paddingVertical: space[2], borderRadius: radius.pill, backgroundColor: colors.surfaceRaised },
  pillPrimary: { backgroundColor: colors.primary },
  pillText: { fontSize: 14, color: colors.text, fontWeight: "500" },
  pillPrimaryText: { fontSize: 14, color: colors.primaryOnText, fontWeight: "500" },
  close: { position: "absolute", top: 6, left: 6 },
});
