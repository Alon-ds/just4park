import React, { useMemo, useState } from "react";
import { View, Text, StyleSheet, Pressable, ScrollView, RefreshControl, ActivityIndicator, Linking } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T, shadow } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { bookings as bookingsApi, type Booking } from "@/api/client";
import { canNavigateToBooking, splitBookings } from "@/api/adapters";
import { formatShekels, formatStay } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";
import { navigateUrl } from "@/lib/voice/places";

type Tab = "active" | "past";

export default function BookingsScreen() {
  const insets = useSafeAreaInsets();
  const [tab, setTab] = useState<Tab>("active");
  const { state, reload, refresh, refreshing } = useLoad(bookingsApi.mine);
  const lists = useMemo(() => (state.status === "ready" ? splitBookings(state.data) : null), [state]);
  const shown = lists ? lists[tab] : [];

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.header}>
        <Text style={styles.title}>{he.bookings.title}</Text>
      </View>

      <View style={styles.segmented}>
        <SegBtn label={he.bookings.active} active={tab === "active"} onPress={() => setTab("active")} />
        <SegBtn label={he.bookings.past} active={tab === "past"} onPress={() => setTab("past")} />
      </View>

      <ScrollView
        contentContainerStyle={styles.scroll}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => void refresh()} />}
      >
        {state.status === "loading" && <ActivityIndicator color={colors.text} style={{ marginTop: space[8] }} />}
        {state.status === "error" && (
          <View style={styles.empty}>
            <Text style={styles.emptyTitle} accessibilityRole="alert">{he.bookings.loadFailed}</Text>
            <Pressable accessibilityRole="button" onPress={() => void reload(true)} style={styles.retry}>
              <Text style={styles.retryText}>{he.bookings.retry}</Text>
            </Pressable>
          </View>
        )}
        {lists && shown.length === 0 && (
          <EmptyState
            icon="calendar-outline"
            title={tab === "active" ? he.bookings.empty : he.bookings.emptyPast}
            hint={tab === "active" ? he.bookings.emptyHint : undefined}
          />
        )}
        {shown.map((booking) => (
          <BookingCard key={booking.id} booking={booking} />
        ))}
        {lists && shown.length > 0 && <Text style={styles.note}>{he.bookings.webOnly}</Text>}
      </ScrollView>
    </View>
  );
}

function BookingCard({ booking }: { booking: Booking }) {
  const status = he.bookings.statusValues[booking.status] ?? booking.status;
  const payment = he.bookings.paymentValues[booking.paymentStatus] ?? booking.paymentStatus;
  return (
    <View style={styles.card}>
      <View style={styles.cardTop}>
        <Text style={styles.cardTitle}>{formatStay(booking.startAt, booking.endAt)}</Text>
        <Text style={styles.cardTotal}>{formatShekels(booking.total)}</Text>
      </View>
      <Text style={styles.cardMeta}>{status} · {payment}</Text>
      {canNavigateToBooking(booking) && (
        <Pressable
          accessibilityRole="button"
          onPress={() => void Linking.openURL(navigateUrl(booking.navLat, booking.navLng))}
          style={styles.navBtn}
        >
          <Ionicons name="navigate" size={16} color={colors.bg} />
          <Text style={styles.navText}>{he.lot.navigate}</Text>
        </Pressable>
      )}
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

function EmptyState({ icon, title, hint }: { icon: any; title: string; hint?: string }) {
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
  retry: { marginTop: space[4], minHeight: 44, paddingHorizontal: space[5], borderRadius: radius.md, backgroundColor: colors.text, justifyContent: "center" },
  retryText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  card: {
    backgroundColor: colors.bg, borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border,
    padding: space[4], marginBottom: space[3], ...shadow.card,
  },
  cardTop: { flexDirection: "row-reverse", justifyContent: "space-between", alignItems: "baseline", gap: space[3] },
  cardTitle: { flex: 1, fontSize: 16, fontWeight: "600", color: colors.text, textAlign: "right" },
  cardTotal: { fontSize: 16, fontWeight: "600", color: colors.text },
  cardMeta: { fontSize: 13, color: colors.textSecondary, textAlign: "right", marginTop: space[1] },
  navBtn: {
    flexDirection: "row-reverse", alignItems: "center", gap: space[2], alignSelf: "flex-end", marginTop: space[3],
    minHeight: 44, paddingHorizontal: space[4], borderRadius: radius.md, backgroundColor: colors.text,
  },
  navText: { color: colors.bg, fontSize: 14, fontWeight: "600" },
  note: { fontSize: 12, color: colors.textTertiary, textAlign: "right", marginTop: space[4] },
  emptyHint: { fontSize: 14, color: colors.textSecondary, textAlign: "center", marginTop: space[2], maxWidth: 280 },
});
