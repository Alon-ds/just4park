import React from "react";
import { View, Text, StyleSheet, Pressable, FlatList, ActivityIndicator, Alert } from "react-native";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T, shadow } from "@/theme/tokens";
import { he } from "@/i18n/he";
import type { SavedLot } from "@/api/client";
import { useSavedLots } from "@/saved/SavedLotsProvider";

export default function SavedLotsScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { items, status, toggle, isBusy, reload } = useSavedLots();

  const remove = async (item: SavedLot) => {
    const result = await toggle(item);
    if (result === "failed") Alert.alert(he.saved.removeFailed);
  };

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <Pressable onPress={() => router.back()} style={styles.backBtn} accessibilityRole="button" accessibilityLabel={he.common.back}>
          <Ionicons name="chevron-forward" size={22} color={colors.text} />
        </Pressable>
        <Text style={styles.title}>{he.saved.title}</Text>
      </View>

      {(status === "loading" || status === "idle") && items.length === 0 && (
        <ActivityIndicator color={colors.text} style={{ marginTop: space[8] }} />
      )}
      {status === "error" && items.length === 0 && (
        <View style={styles.empty}>
          <Text style={styles.emptyTitle} accessibilityRole="alert">{he.saved.loadFailed}</Text>
          <Pressable accessibilityRole="button" onPress={() => void reload()} style={styles.retry}>
            <Text style={styles.retryText}>{he.saved.retry}</Text>
          </Pressable>
        </View>
      )}
      {status === "ready" && items.length === 0 && (
        <View style={styles.empty}>
          <Text style={styles.emptyTitle}>{he.saved.empty}</Text>
          <Text style={styles.emptyHint}>{he.saved.emptyHint}</Text>
        </View>
      )}

      <FlatList
        data={items}
        keyExtractor={(item) => item.lotId}
        contentContainerStyle={{ paddingHorizontal: space[5], paddingBottom: insets.bottom + space[9] }}
        renderItem={({ item }) => (
          <View style={styles.row}>
            <Pressable
              accessibilityRole="button"
              onPress={() => router.push({ pathname: "/lot/[id]", params: { id: item.lotId } })}
              style={styles.rowMain}
            >
              <Text style={styles.rowTitle} numberOfLines={1}>{item.name}</Text>
              {item.address && <Text style={styles.rowSub} numberOfLines={1}>{item.address}</Text>}
            </Pressable>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={he.saved.remove}
              disabled={isBusy(item.lotId)}
              onPress={() => void remove(item)}
              style={styles.removeBtn}
              hitSlop={8}
            >
              <Ionicons name="bookmark" size={20} color={colors.text} />
            </Pressable>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  topBar: { flexDirection: "row-reverse", alignItems: "center", gap: space[3], paddingHorizontal: space[4], paddingVertical: space[3] },
  backBtn: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
  title: { flex: 1, fontSize: T.display.size, lineHeight: T.display.line, fontWeight: "600", color: colors.text, textAlign: "right" },
  empty: { alignItems: "center", paddingTop: space[10], paddingHorizontal: space[5] },
  emptyTitle: { fontSize: T.title.size, fontWeight: "600", color: colors.text, textAlign: "center" },
  emptyHint: { fontSize: 14, color: colors.textSecondary, textAlign: "center", marginTop: space[2], maxWidth: 280 },
  retry: { marginTop: space[4], minHeight: 44, paddingHorizontal: space[5], borderRadius: radius.md, backgroundColor: colors.text, justifyContent: "center" },
  retryText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  row: {
    flexDirection: "row-reverse", alignItems: "center", gap: space[3],
    backgroundColor: colors.bg, borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border,
    padding: space[4], marginBottom: space[3], ...shadow.card,
  },
  rowMain: { flex: 1, minHeight: 44, justifyContent: "center" },
  rowTitle: { fontSize: 16, fontWeight: "600", color: colors.text, textAlign: "right" },
  rowSub: { fontSize: 13, color: colors.textSecondary, textAlign: "right", marginTop: 2 },
  removeBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
});
