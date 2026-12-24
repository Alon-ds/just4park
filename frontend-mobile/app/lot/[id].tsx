import React, { useEffect, useState } from "react";
import { View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, Alert } from "react-native";
import { useLocalSearchParams, useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T, shadow, statusColor } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { lots as lotsApi, type Lot } from "@/api/client";
import { mergeLotDetail } from "@/api/adapters";
import { recallLot } from "@/api/lotCache";
import { useSavedLots } from "@/saved/SavedLotsProvider";
import { priceHint } from "@/api/lot";

export default function LotDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [lot, setLot] = useState<Lot | null>(null);
  const [loading, setLoading] = useState(true);
  const savedLots = useSavedLots();

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const fromSearch = recallLot(String(id));
        try {
          const data = await lotsApi.byId(String(id));
          if (alive) setLot(mergeLotDetail(data, fromSearch));
        } catch {
          // Offline or rejected: the search result still has what the card showed.
          if (alive && fromSearch) setLot(fromSearch);
        }
      } catch { /* show error state */ }
      finally { if (alive) setLoading(false); }
    })();
    return () => { alive = false; };
  }, [id]);

  if (loading) {
    return (
      <View style={[styles.root, styles.center]}>
        <ActivityIndicator color={colors.text} />
      </View>
    );
  }
  if (!lot) {
    return (
      <View style={[styles.root, styles.center, { paddingTop: insets.top }]}>
        <Text style={styles.body}>{he.common.error}</Text>
      </View>
    );
  }

  const isSaved = savedLots.isSaved(lot.id);
  const toggleSaved = async () => {
    const result = await savedLots.toggle({ lotId: lot.id, name: lot.name, lat: lot.lat, lng: lot.lng, address: lot.address ?? null });
    if (result === "limit") Alert.alert(he.saved.limit);
    else if (result === "failed") Alert.alert(isSaved ? he.saved.removeFailed : he.saved.saveFailed);
  };

  return (
    <View style={styles.root}>
      <View style={[styles.topBar, { paddingTop: insets.top + space[2] }]}>
        <Pressable onPress={() => router.back()} style={styles.backBtn} accessibilityLabel={he.common.back}>
          <Ionicons name="chevron-forward" size={22} color={colors.text} />
        </Pressable>
        <Pressable
          onPress={() => void toggleSaved()}
          disabled={savedLots.isBusy(lot.id)}
          style={styles.saveBtn}
          accessibilityRole="button"
          accessibilityState={{ selected: isSaved }}
          accessibilityLabel={isSaved ? he.saved.remove : he.saved.save}
        >
          <Ionicons name={isSaved ? "bookmark" : "bookmark-outline"} size={20} color={colors.text} />
        </Pressable>
      </View>

      <ScrollView contentContainerStyle={[styles.scroll, { paddingBottom: insets.bottom + 96 }]}>
        <View style={styles.titleBlock}>
          <View style={[styles.statusPill, { backgroundColor: statusColor(lot.status) }]}>
            <Text style={styles.statusPillText}>{he.status[lot.status as keyof typeof he.status] ?? lot.status}</Text>
          </View>
          <Text style={styles.name}>{lot.name}</Text>
          {lot.isDemo && <Text style={styles.address}>{he.lot.demoTag}</Text>}
          {lot.address && <Text style={styles.address}>{lot.address}</Text>}
        </View>

        {/* Price — hero number */}
        <View style={styles.priceCard}>
          <Text style={styles.priceLabel}>{he.lot.totalPrice}</Text>
          <Text style={styles.priceValue}>
            {lot.price?.total ?? "—"} <Text style={styles.priceCurrency}>{he.common.nis}</Text>
          </Text>
          <Text style={styles.priceHint}>{priceHint(lot)}</Text>
        </View>

        {/* Availability grid */}
        <View style={styles.grid}>
          <Stat label={he.lot.availableNow} value={fmtAvail(lot.availableNow, lot.capacity)} />
          <Stat label={he.lot.predictedAvail} value={fmtAvail(lot.predicted?.atArrival, lot.capacity)} />
          <Stat label={he.lot.driveTime} value={fmtMin(lot.driveMinutes)} />
          <Stat label={he.lot.walkTime} value={fmtMin(lot.walkMinutes)} />
        </View>

        {/* Tariff breakdown */}
        {lot.tariff && lot.tariff.length > 0 && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>פירוט מחירון</Text>
            {lot.tariff.map((t, i) => (
              <View key={i} style={[styles.tariffRow, i < (lot.tariff!.length - 1) && styles.tariffDivider]}>
                <Text style={styles.tariffLabel}>{t.label}</Text>
                <Text style={styles.tariffValue}>{t.value}</Text>
              </View>
            ))}
          </View>
        )}
      </ScrollView>

      {/* Sticky nav button */}
      <View style={[styles.stickyBar, { paddingBottom: insets.bottom + space[3] }]}>
        <Pressable style={styles.navBtn}>
          <Ionicons name="navigate" size={18} color={colors.primaryOnText} />
          <Text style={styles.navBtnText}>{he.lot.navigate}</Text>
        </Pressable>
      </View>
    </View>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.gridItem}>
      <Text style={styles.gridLabel}>{label}</Text>
      <Text style={styles.gridValue}>{value}</Text>
    </View>
  );
}
function fmtAvail(n?: number | null, cap?: number | null): string {
  if (n == null) return "—";
  return cap != null ? `${n} / ${cap}` : String(n);
}
function fmtMin(n?: number | null): string {
  if (n == null) return "—";
  return `${Math.round(n)} ${he.common.min}`;
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  center: { alignItems: "center", justifyContent: "center" },
  body: { fontSize: 14, color: colors.text },

  topBar: {
    flexDirection: "row-reverse",
    justifyContent: "space-between",
    paddingHorizontal: space[4],
    paddingBottom: space[2],
  },
  backBtn: {
    width: 40, height: 40, borderRadius: 20,
    backgroundColor: colors.bg, ...shadow.card,
    alignItems: "center", justifyContent: "center",
  },
  saveBtn: {
    width: 40, height: 40, borderRadius: 20,
    backgroundColor: colors.bg, ...shadow.card,
    alignItems: "center", justifyContent: "center",
  },

  scroll: { padding: space[5] },
  titleBlock: { marginBottom: space[5] },
  statusPill: { alignSelf: "flex-end", paddingHorizontal: space[3], paddingVertical: 4, borderRadius: radius.pill, marginBottom: space[2] },
  statusPillText: { color: colors.textOnDark, fontSize: 11, fontWeight: "600" },
  name: { fontSize: T.display.size, lineHeight: T.display.line, fontWeight: "600", color: colors.text, textAlign: "right", letterSpacing: T.display.letter },
  address: { fontSize: 14, color: colors.textSecondary, textAlign: "right", marginTop: 4 },

  priceCard: {
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.lg,
    padding: space[5],
    alignItems: "flex-end",
    marginBottom: space[5],
  },
  priceLabel: { fontSize: 12, color: colors.textTertiary, fontWeight: "500" },
  priceValue: { fontSize: 44, lineHeight: 48, fontWeight: "600", color: colors.text, fontVariant: ["tabular-nums"], marginTop: 4 },
  priceCurrency: { fontSize: 20, fontWeight: "500", color: colors.textSecondary },
  priceHint: { fontSize: 12, color: colors.textSecondary, marginTop: 4 },

  grid: {
    flexDirection: "row-reverse", flexWrap: "wrap",
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1, borderColor: colors.border,
    marginBottom: space[5],
  },
  gridItem: { width: "50%", padding: space[4], alignItems: "flex-end" },
  gridLabel: { fontSize: 12, color: colors.textTertiary, fontWeight: "500" },
  gridValue: { fontSize: 18, fontWeight: "600", color: colors.text, marginTop: 4, fontVariant: ["tabular-nums"] },

  section: { marginBottom: space[5] },
  sectionTitle: { fontSize: 13, color: colors.textTertiary, fontWeight: "600", textAlign: "right", marginBottom: space[3] },
  tariffRow: { flexDirection: "row-reverse", justifyContent: "space-between", paddingVertical: space[3] },
  tariffDivider: { borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.divider },
  tariffLabel: { fontSize: 14, color: colors.text },
  tariffValue: { fontSize: 14, color: colors.text, fontWeight: "600", fontVariant: ["tabular-nums"] },

  stickyBar: {
    position: "absolute", left: 0, right: 0, bottom: 0,
    paddingHorizontal: space[5], paddingTop: space[3],
    backgroundColor: colors.bg,
    borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border,
  },
  navBtn: {
    flexDirection: "row-reverse",
    alignItems: "center", justifyContent: "center",
    gap: space[2],
    backgroundColor: colors.primary,
    paddingVertical: space[4],
    borderRadius: radius.md,
    minHeight: 52,
  },
  navBtnText: { color: colors.primaryOnText, fontSize: 16, fontWeight: "600" },
});
