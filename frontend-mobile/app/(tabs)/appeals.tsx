import React, { useState } from "react";
import { View, Text, StyleSheet, Pressable, ScrollView, RefreshControl, ActivityIndicator } from "react-native";
import * as ImagePicker from "expo-image-picker";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T, shadow } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { appeals as appealsApi, type AppealSummary } from "@/api/client";
import { appealUploadProblem, MAX_APPEAL_UPLOAD_BYTES } from "@/lib/appealErrors";
import { formatDate } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";

type Source = "camera" | "library";

export default function AppealsScreen() {
  const insets = useSafeAreaInsets();
  const { state, reload, refresh, refreshing } = useLoad(appealsApi.list);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);

  const fail = (key: keyof typeof he.appeals.errors) => setMessage({ text: he.appeals.errors[key], ok: false });

  const pick = async (source: Source) => {
    if (busy) return;
    setMessage(null);
    try {
      const permission =
        source === "camera"
          ? await ImagePicker.requestCameraPermissionsAsync()
          : await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) return fail("denied");
      // Quality below 1 re-encodes to JPEG, which the appeals service accepts, and keeps the file small.
      const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.7 };
      const result =
        source === "camera" ? await ImagePicker.launchCameraAsync(options) : await ImagePicker.launchImageLibraryAsync(options);
      if (result.canceled || !result.assets[0]) return;
      const asset = result.assets[0];
      if (asset.fileSize && asset.fileSize > MAX_APPEAL_UPLOAD_BYTES) return fail("tooLarge");
      setBusy(true);
      const type = asset.mimeType ?? "image/jpeg";
      await appealsApi.upload({ uri: asset.uri, name: `ticket.${type === "image/png" ? "png" : "jpg"}`, type });
      setMessage({ text: he.appeals.uploaded, ok: true });
      await reload();
    } catch (error) {
      fail(appealUploadProblem(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Text style={styles.title}>{he.appeals.title}</Text>
      </View>

      <ScrollView
        contentContainerStyle={styles.scroll}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} />}
      >
        <View style={styles.uploadCard}>
          <View style={styles.cameraIcon}>
            <Ionicons name="camera" size={28} color={colors.text} />
          </View>
          <Text style={styles.uploadTitle}>{he.appeals.uploadPrompt}</Text>
          <Text style={styles.uploadHint}>{he.appeals.uploadHint}</Text>
          {busy ? (
            <View style={styles.actions}>
              <ActivityIndicator color={colors.text} />
              <Text style={styles.uploadHint} accessibilityLiveRegion="polite">{he.appeals.uploading}</Text>
            </View>
          ) : (
            <View style={styles.actions}>
              <Pressable accessibilityRole="button" onPress={() => void pick("camera")} style={styles.primaryBtn}>
                <Text style={styles.primaryText}>{he.appeals.takePhoto}</Text>
              </Pressable>
              <Pressable accessibilityRole="button" onPress={() => void pick("library")} style={styles.secondaryBtn}>
                <Text style={styles.secondaryText}>{he.appeals.chooseFromLibrary}</Text>
              </Pressable>
            </View>
          )}
        </View>
        {message && (
          <Text style={[styles.message, message.ok && styles.messageOk]} accessibilityRole="alert">{message.text}</Text>
        )}
        <Text style={styles.notSent}>{he.appeals.notSent}</Text>

        <Text style={styles.sectionTitle}>{he.appeals.mine}</Text>
        {state.status === "loading" && <ActivityIndicator color={colors.text} style={{ marginTop: space[4] }} />}
        {state.status === "error" && (
          <View style={styles.empty}>
            <Text style={styles.emptyText} accessibilityRole="alert">{he.appeals.loadFailed}</Text>
            <Pressable accessibilityRole="button" onPress={() => void reload(true)} style={styles.secondaryBtn}>
              <Text style={styles.secondaryText}>{he.appeals.retry}</Text>
            </Pressable>
          </View>
        )}
        {state.status === "ready" && state.data.length === 0 && (
          <View style={styles.empty}>
            <Text style={styles.emptyText}>{he.appeals.noneYet}</Text>
          </View>
        )}
        {state.status === "ready" && state.data.map((appeal) => <AppealRow key={appeal.id} appeal={appeal} />)}
      </ScrollView>
    </View>
  );
}

function AppealRow({ appeal }: { appeal: AppealSummary }) {
  const status = he.appeals.statusValues[appeal.status] ?? appeal.status;
  const authority = appeal.authority ? he.appeals.authorities[appeal.authority] ?? appeal.authority : null;
  return (
    <View style={styles.row}>
      <View style={styles.rowTop}>
        <Text style={styles.rowTitle}>
          {appeal.ticketNumber ? `${he.appeals.ticket} ${appeal.ticketNumber}` : he.appeals.unknownTicket}
        </Text>
        <Text style={styles.status}>{status}</Text>
      </View>
      <Text style={styles.rowMeta}>
        {[authority, appeal.violationDate ? `${he.appeals.violationDate}: ${formatDate(appeal.violationDate)}` : null]
          .filter(Boolean)
          .join(" · ") || formatDate(appeal.createdAt)}
      </Text>
      {appeal.submissionReference && (
        <Text style={styles.rowMeta}>{he.appeals.reference}: {appeal.submissionReference}</Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  header: { paddingHorizontal: space[5], paddingTop: space[4], paddingBottom: space[3] },
  title: { fontSize: T.display.size, lineHeight: T.display.line, fontWeight: "600", color: colors.text, textAlign: "right", letterSpacing: T.display.letter },
  scroll: { paddingHorizontal: space[5], paddingBottom: space[9] },

  uploadCard: {
    borderRadius: radius.lg,
    borderWidth: 2,
    borderColor: colors.border,
    borderStyle: "dashed",
    padding: space[7],
    alignItems: "center",
    backgroundColor: colors.surface,
  },
  cameraIcon: {
    width: 56, height: 56, borderRadius: 28,
    backgroundColor: colors.surfaceRaised,
    alignItems: "center", justifyContent: "center",
    marginBottom: space[3],
  },
  uploadTitle: { fontSize: 16, fontWeight: "600", color: colors.text, textAlign: "center" },
  uploadHint: { fontSize: 13, color: colors.textSecondary, textAlign: "center", marginTop: space[1] },

  sectionTitle: {
    fontSize: 13, color: colors.textTertiary, fontWeight: "600",
    textAlign: "right",
    marginTop: space[7], marginBottom: space[3],
  },
  actions: { flexDirection: "row-reverse", gap: space[3], marginTop: space[4], alignItems: "center", flexWrap: "wrap", justifyContent: "center" },
  primaryBtn: { minHeight: 44, paddingHorizontal: space[5], borderRadius: radius.md, backgroundColor: colors.text, justifyContent: "center" },
  primaryText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  secondaryBtn: { minHeight: 44, paddingHorizontal: space[5], borderRadius: radius.md, backgroundColor: colors.surfaceRaised, justifyContent: "center" },
  secondaryText: { color: colors.text, fontSize: 15, fontWeight: "600" },
  message: { fontSize: 14, color: colors.text, textAlign: "right", marginTop: space[3] },
  messageOk: { color: colors.textSecondary },
  notSent: { fontSize: 12, color: colors.textTertiary, textAlign: "right", marginTop: space[3] },
  row: {
    backgroundColor: colors.bg, borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border,
    padding: space[4], marginBottom: space[3], ...shadow.card,
  },
  rowTop: { flexDirection: "row-reverse", justifyContent: "space-between", alignItems: "baseline", gap: space[3] },
  rowTitle: { flex: 1, fontSize: 16, fontWeight: "600", color: colors.text, textAlign: "right" },
  status: { fontSize: 13, color: colors.textSecondary },
  rowMeta: { fontSize: 13, color: colors.textSecondary, textAlign: "right", marginTop: space[1] },
  empty: { alignItems: "center", paddingVertical: space[8], gap: space[3] },
  emptyText: { fontSize: 14, color: colors.textSecondary },
});
