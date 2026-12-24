import React from "react";
import { View, Text, StyleSheet, Pressable } from "react-native";
import { colors, radius, space, type as T, shadow, statusColor } from "@/theme/tokens";
import { he } from "@/i18n/he";
import type { Lot } from "@/api/client";
import { priceHint } from "@/api/lot";

type Props = {
  lot: Lot;
  rank?: number;
  onPress?: () => void;
  onNavigate?: () => void;
  onCompare?: () => void;
};

/**
 * Parking recommendation card — appears in the bottom sheet.
 * Shows: name, predicted avail, current avail, total price, drive/walk times.
 * Distinguishes estimated vs verified prices with a label.
 */
export function LotCard({ lot, rank, onPress, onNavigate, onCompare }: Props) {
  const pColor = statusColor(lot.status);
  const price = lot.price?.total != null ? `${lot.price.total} ${he.common.nis}` : "—";

  return (
    <Pressable onPress={onPress} style={({ pressed }) => [styles.card, pressed && styles.pressed]}>
      <View style={styles.header}>
        {rank != null && (
          <View style={styles.rank}>
            <Text style={styles.rankText}>{rank}</Text>
          </View>
        )}
        <View style={styles.titleWrap}>
          <Text style={styles.title} numberOfLines={1}>{lot.name}</Text>
          {lot.address && <Text style={styles.sub} numberOfLines={1}>{lot.address}</Text>}
        </View>
        {lot.isDemo && <Text style={styles.demoTag}>{he.lot.demoTag}</Text>}
        <View style={[styles.statusDot, { backgroundColor: pColor }]} />
      </View>

      <View style={styles.statsRow}>
        <Stat label={he.lot.availableNow} value={fmtAvail(lot.availableNow, lot.capacity)} />
        <Divider />
        <Stat label={he.lot.predictedAvail} value={fmtAvail(lot.predicted?.atArrival, lot.capacity)} />
        <Divider />
        <Stat label={he.lot.totalPrice} value={price} hint={priceHint(lot)} />
      </View>

      <View style={styles.metaRow}>
        <MetaChip icon="🚗" text={fmtMin(lot.driveMinutes, he.lot.driveTime)} />
        <MetaChip icon="🚶" text={fmtMin(lot.walkMinutes, he.lot.walkTime)} />
      </View>

      <View style={styles.actions}>
        <Pressable onPress={onCompare} style={styles.secondaryBtn}>
          <Text style={styles.secondaryBtnText}>{he.lot.compare}</Text>
        </Pressable>
        <Pressable onPress={onNavigate} style={styles.primaryBtn}>
          <Text style={styles.primaryBtnText}>{he.lot.navigate}</Text>
        </Pressable>
      </View>
    </Pressable>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <View style={styles.stat}>
      <Text style={styles.statValue}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
      {hint && <Text style={styles.statHint}>{hint}</Text>}
    </View>
  );
}
function Divider() { return <View style={styles.vdiv} />; }
function MetaChip({ icon, text }: { icon: string; text: string }) {
  return (
    <View style={styles.chip}>
      <Text style={styles.chipIcon}>{icon}</Text>
      <Text style={styles.chipText}>{text}</Text>
    </View>
  );
}

function fmtAvail(n?: number | null, cap?: number | null): string {
  if (n == null) return "—";
  return cap != null ? `${n} / ${cap}` : String(n);
}
function fmtMin(n?: number | null, label?: string): string {
  if (n == null) return "—";
  return `${label} · ${Math.round(n)} ${he.common.min}`;
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    padding: space[5],
    marginBottom: space[3],
    borderWidth: 1,
    borderColor: colors.border,
    ...shadow.card,
  },
  pressed: { backgroundColor: colors.surfaceRaised },
  header: { flexDirection: "row-reverse", alignItems: "center", gap: space[3] },
  rank: {
    width: 28, height: 28, borderRadius: 14,
    backgroundColor: colors.primary,
    alignItems: "center", justifyContent: "center",
  },
  rankText: { color: colors.primaryOnText, fontSize: 13, fontWeight: "600" },
  titleWrap: { flex: 1 },
  title: { fontSize: T.title.size - 4, lineHeight: 24, fontWeight: "600", color: colors.text, textAlign: "right" },
  sub: { fontSize: T.caption.size, color: colors.textSecondary, textAlign: "right", marginTop: 2 },
  demoTag: {
    fontSize: 12, fontWeight: "600", color: colors.textSecondary,
    backgroundColor: colors.surfaceRaised, borderRadius: radius.pill,
    paddingHorizontal: space[2], paddingVertical: 2, overflow: "hidden",
  },
  statusDot: { width: 10, height: 10, borderRadius: 5 },

  statsRow: {
    flexDirection: "row-reverse",
    marginTop: space[4],
    paddingVertical: space[3],
    borderTopWidth: StyleSheet.hairlineWidth,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderColor: colors.divider,
  },
  stat: { flex: 1, alignItems: "center" },
  statValue: {
    fontSize: 17, lineHeight: 22, fontWeight: "600",
    color: colors.text, fontVariant: ["tabular-nums"],
  },
  statLabel: { fontSize: 11, color: colors.textTertiary, marginTop: 2 },
  statHint: { fontSize: 10, color: colors.textTertiary, marginTop: 2 },
  vdiv: { width: StyleSheet.hairlineWidth, backgroundColor: colors.divider, marginVertical: space[1] },

  metaRow: { flexDirection: "row-reverse", gap: space[2], marginTop: space[3] },
  chip: {
    flexDirection: "row-reverse",
    alignItems: "center", gap: space[1],
    paddingHorizontal: space[3], paddingVertical: space[1] + 2,
    borderRadius: radius.pill,
    backgroundColor: colors.surfaceRaised,
  },
  chipIcon: { fontSize: 13 },
  chipText: { fontSize: 12, color: colors.textSecondary, fontWeight: "500" },

  actions: { flexDirection: "row-reverse", gap: space[2], marginTop: space[4] },
  primaryBtn: {
    flex: 1, backgroundColor: colors.primary,
    paddingVertical: space[3], borderRadius: radius.md,
    alignItems: "center", justifyContent: "center", minHeight: 44,
  },
  primaryBtnText: { color: colors.primaryOnText, fontWeight: "600", fontSize: 15 },
  secondaryBtn: {
    paddingHorizontal: space[5], paddingVertical: space[3],
    borderRadius: radius.md,
    borderWidth: 1, borderColor: colors.borderStrong,
    alignItems: "center", justifyContent: "center", minHeight: 44,
  },
  secondaryBtnText: { color: colors.text, fontWeight: "600", fontSize: 15 },
});
