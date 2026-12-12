import React from "react";
import { View, Text, StyleSheet, Pressable, ScrollView } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T, shadow } from "@/theme/tokens";
import { he } from "@/i18n/he";

export default function AppealsScreen() {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Text style={styles.title}>{he.appeals.title}</Text>
      </View>

      <ScrollView contentContainerStyle={styles.scroll}>
        <Pressable style={({ pressed }) => [styles.uploadCard, pressed && { backgroundColor: colors.surfaceRaised }]}>
          <View style={styles.cameraIcon}>
            <Ionicons name="camera" size={28} color={colors.text} />
          </View>
          <Text style={styles.uploadTitle}>{he.appeals.uploadPrompt}</Text>
          <Text style={styles.uploadHint}>הדוח יזוהה באופן אוטומטי בעזרת AI</Text>
        </Pressable>

        <Text style={styles.sectionTitle}>הערעורים שלי</Text>
        <View style={styles.empty}>
          <Text style={styles.emptyText}>עדיין אין לך ערעורים</Text>
        </View>
      </ScrollView>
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
  empty: { alignItems: "center", paddingVertical: space[8] },
  emptyText: { fontSize: 14, color: colors.textSecondary },
});
