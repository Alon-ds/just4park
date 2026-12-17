import React from "react";
import { View, Text, StyleSheet, Pressable, ScrollView } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { useAuth } from "@/auth/AuthProvider";
import { useRouter } from "expo-router";

type Row = { icon: any; label: string; sub?: string; onPress?: () => void };

export default function ProfileScreen() {
  const insets = useSafeAreaInsets();
  const { user, logout } = useAuth();
  const router = useRouter();
  const rows: Row[] = [
    { icon: "bookmark-outline", label: he.profile.favorites, onPress: () => router.push("/saved") },
    { icon: "location-outline", label: he.profile.saved, onPress: () => router.push("/places") },
    { icon: "calendar-outline", label: he.profile.myBookings },
    { icon: "document-text-outline", label: he.profile.myAppeals },
    { icon: "notifications-outline", label: he.profile.notifications },
  ];

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Text style={styles.title}>{he.profile.title}</Text>
      </View>

      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.identity}>
          <View style={styles.avatar}><Ionicons name="person" size={28} color={colors.textOnDark} /></View>
          <View style={{ flex: 1 }}>
            <Text style={styles.email}>{user?.email}</Text>
            <Text style={styles.emailSub}>{user?.roles.join(", ")}</Text>
          </View>
        </View>

        <View style={styles.rows}>
          {rows.map((r, i) => (
            <Pressable key={r.label} accessibilityRole="button" onPress={r.onPress} style={({ pressed }) => [styles.row, pressed && styles.rowPress, i < rows.length - 1 && styles.rowDivider]}>
              <Ionicons name={r.icon} size={20} color={colors.text} />
              <Text style={styles.rowLabel}>{r.label}</Text>
              <Ionicons name="chevron-back" size={18} color={colors.textTertiary} />
            </Pressable>
          ))}
        </View>

        <Pressable accessibilityRole="button" onPress={() => void logout()} style={({ pressed }) => [styles.logoutBtn, pressed && { opacity: 0.6 }]}>
          <Text style={styles.logoutText}>{he.profile.logout}</Text>
        </Pressable>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  header: { paddingHorizontal: space[5], paddingTop: space[4], paddingBottom: space[3] },
  title: { fontSize: T.display.size, lineHeight: T.display.line, fontWeight: "600", color: colors.text, textAlign: "right", letterSpacing: T.display.letter },
  scroll: { paddingHorizontal: space[5], paddingBottom: space[9] },

  identity: {
    flexDirection: "row-reverse",
    alignItems: "center",
    gap: space[4],
    paddingVertical: space[4],
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
    marginBottom: space[4],
  },
  avatar: {
    width: 56, height: 56, borderRadius: 28,
    backgroundColor: colors.primary,
    alignItems: "center", justifyContent: "center",
  },
  email: { fontSize: 17, fontWeight: "600", color: colors.text, textAlign: "right" },
  emailSub: { fontSize: 13, color: colors.textSecondary, textAlign: "right", marginTop: 2 },

  rows: { backgroundColor: colors.surface, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border, overflow: "hidden" },
  row: {
    flexDirection: "row-reverse", alignItems: "center",
    gap: space[3], paddingHorizontal: space[4], paddingVertical: space[4],
  },
  rowPress: { backgroundColor: colors.surfaceRaised },
  rowDivider: { borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.divider },
  rowLabel: { flex: 1, fontSize: 15, color: colors.text, textAlign: "right", fontWeight: "500" },

  logoutBtn: {
    marginTop: space[7],
    paddingVertical: space[4],
    alignItems: "center",
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
  },
  logoutText: { fontSize: 15, color: colors.danger, fontWeight: "600" },
});
