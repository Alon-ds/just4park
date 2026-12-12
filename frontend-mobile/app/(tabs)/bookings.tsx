import React, { useState } from "react";
import { View, Text, StyleSheet, Pressable, ScrollView } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T } from "@/theme/tokens";
import { he } from "@/i18n/he";

type Tab = "active" | "past";

export default function BookingsScreen() {
  const insets = useSafeAreaInsets();
  const [tab, setTab] = useState<Tab>("active");

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Text style={styles.title}>{he.bookings.title}</Text>
      </View>

      <View style={styles.segmented}>
        <SegBtn label={he.bookings.active} active={tab === "active"} onPress={() => setTab("active")} />
        <SegBtn label={he.bookings.past} active={tab === "past"} onPress={() => setTab("past")} />
      </View>

      <ScrollView contentContainerStyle={styles.scroll}>
        <EmptyState
          icon="calendar-outline"
          title={he.bookings.empty}
          hint={he.bookings.emptyHint}
        />
      </ScrollView>
    </View>
  );
}

function SegBtn({ label, active, onPress }: { label: string; active: boolean; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} style={[styles.segBtn, active && styles.segBtnActive]}>
      <Text style={[styles.segText, active && styles.segTextActive]}>{label}</Text>
    </Pressable>
  );
}

export function EmptyState({ icon, title, hint }: { icon: any; title: string; hint?: string }) {
  return (
    <View style={styles.empty}>
      <View style={styles.emptyIcon}>
        <Ionicons name={icon} size={28} color={colors.textSecondary} />
      </View>
      <Text style={styles.emptyTitle}>{title}</Text>
      {hint && <Text style={styles.emptyHint}>{hint}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  header: { paddingHorizontal: space[5], paddingTop: space[4], paddingBottom: space[3] },
  title: { fontSize: T.display.size, lineHeight: T.display.line, fontWeight: "600", color: colors.text, textAlign: "right", letterSpacing: T.display.letter },

  segmented: {
    flexDirection: "row-reverse",
    marginHorizontal: space[5],
    marginBottom: space[4],
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.md,
    padding: 4,
  },
  segBtn: { flex: 1, paddingVertical: space[2] + 2, borderRadius: radius.sm, alignItems: "center" },
  segBtnActive: { backgroundColor: colors.bg, ...require("@/theme/tokens").shadow.card },
  segText: { fontSize: 14, color: colors.textSecondary, fontWeight: "500" },
  segTextActive: { color: colors.text, fontWeight: "600" },

  scroll: { flexGrow: 1, paddingHorizontal: space[5], paddingBottom: space[9] },

  empty: { flex: 1, alignItems: "center", justifyContent: "center", paddingTop: space[10] },
  emptyIcon: {
    width: 64, height: 64, borderRadius: 32,
    backgroundColor: colors.surfaceRaised,
    alignItems: "center", justifyContent: "center",
    marginBottom: space[4],
  },
  emptyTitle: { fontSize: T.title.size, fontWeight: "600", color: colors.text, textAlign: "center" },
  emptyHint: { fontSize: 14, color: colors.textSecondary, textAlign: "center", marginTop: space[2], maxWidth: 280 },
});
