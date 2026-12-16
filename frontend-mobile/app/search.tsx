import React, { useState, useRef, useEffect } from "react";
import {
  View, Text, TextInput, StyleSheet, Pressable, FlatList, KeyboardAvoidingView, Platform,
} from "react-native";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { VoiceSearchPanel, type VoiceDestination } from "@/components/VoiceSearchPanel";

type Suggestion = { id: string; title: string; subtitle?: string; kind: "recent" | "popular" | "current" | "result" };

const POPULAR_TLV: Suggestion[] = [
  { id: "p1", title: "דיזנגוף סנטר", subtitle: "דיזנגוף 50, תל אביב", kind: "popular" },
  { id: "p2", title: "שרונה מרקט", subtitle: "אלוף קלמן מגן 3, תל אביב", kind: "popular" },
  { id: "p3", title: "נמל תל אביב", subtitle: "שדרות ירושלים, תל אביב", kind: "popular" },
  { id: "p4", title: "שוק הכרמל", subtitle: "הכרמל 11, תל אביב", kind: "popular" },
  { id: "p5", title: "אוניברסיטת תל אביב", subtitle: "חיים לבנון, תל אביב", kind: "popular" },
];

const VOICE_ENABLED = process.env.EXPO_PUBLIC_VOICE_ENABLED === "true";

export default function SearchScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Suggestion[]>([]);
  const inputRef = useRef<TextInput>(null);

  useEffect(() => {
    // Autofocus with slight delay for smoother sheet animation
    const t = setTimeout(() => inputRef.current?.focus(), 200);
    return () => clearTimeout(t);
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) { setResults([]); return; }
    // Debounced autocomplete would go here; placeholder filter on popular list
    const handle = setTimeout(() => {
      setResults(
        POPULAR_TLV.filter((p) => p.title.includes(q) || p.subtitle?.includes(q))
          .map((p) => ({ ...p, kind: "result" }))
      );
    }, 180);
    return () => clearTimeout(handle);
  }, [query]);

  const items: Suggestion[] = query.trim().length >= 2 ? results : [
    { id: "cur", title: he.search.currentLocation, kind: "current" },
    { id: "map", title: he.search.pickOnMap, kind: "current" },
    ...POPULAR_TLV,
  ];

  const pick = (_s: Suggestion) => {
    // In real flow, resolve to lat/lng and pass back via route params or global store
    router.back();
  };

  // The confirmed place goes back to the map screen, which runs the normal search for it.
  const pickVoiceDestination = (place: VoiceDestination) => {
    router.navigate({
      pathname: "/",
      params: {
        destLat: String(place.lat),
        destLng: String(place.lng),
        destLabel: place.name,
        destNonce: String(Date.now()),
      },
    });
  };

  return (
    <KeyboardAvoidingView style={styles.root} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <View style={[styles.header, { paddingTop: insets.top + space[2] }]}>
        <Pressable onPress={() => router.back()} accessibilityLabel={he.common.close} style={styles.closeBtn}>
          <Ionicons name="close" size={22} color={colors.text} />
        </Pressable>
        <View style={styles.inputWrap}>
          <Ionicons name="search" size={18} color={colors.textSecondary} />
          <TextInput
            ref={inputRef}
            value={query}
            onChangeText={setQuery}
            placeholder={he.search.placeholder}
            placeholderTextColor={colors.textTertiary}
            style={styles.input}
            returnKeyType="search"
            autoCorrect={false}
          />
          {query.length > 0 && (
            <Pressable onPress={() => setQuery("")} accessibilityLabel={he.common.cancel} hitSlop={10}>
              <Ionicons name="close-circle" size={18} color={colors.textTertiary} />
            </Pressable>
          )}
        </View>
      </View>

      {VOICE_ENABLED && <VoiceSearchPanel onDestination={pickVoiceDestination} />}

      <FlatList
        data={items}
        keyExtractor={(i) => i.id}
        keyboardShouldPersistTaps="handled"
        ListHeaderComponent={
          query.length < 2 ? (
            <Text style={styles.sectionTitle}>{he.search.popularDestinations}</Text>
          ) : null
        }
        renderItem={({ item }) => (
          <Pressable onPress={() => pick(item)} style={({ pressed }) => [styles.row, pressed && styles.rowPress]}>
            <View style={styles.iconWrap}>
              <Ionicons
                name={item.kind === "current" ? (item.id === "cur" ? "locate" : "map") : item.kind === "popular" ? "star-outline" : "search"}
                size={18}
                color={colors.text}
              />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.rowTitle} numberOfLines={1}>{item.title}</Text>
              {item.subtitle && <Text style={styles.rowSub} numberOfLines={1}>{item.subtitle}</Text>}
            </View>
          </Pressable>
        )}
        ItemSeparatorComponent={() => <View style={styles.sep} />}
      />
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  header: {
    flexDirection: "row-reverse",
    alignItems: "center",
    gap: space[2],
    paddingHorizontal: space[4],
    paddingBottom: space[3],
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  closeBtn: { width: 40, height: 40, borderRadius: 20, alignItems: "center", justifyContent: "center" },
  inputWrap: {
    flex: 1,
    flexDirection: "row-reverse",
    alignItems: "center",
    gap: space[2],
    paddingHorizontal: space[4],
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.md,
    minHeight: 46,
  },
  input: {
    flex: 1,
    fontSize: 16,
    color: colors.text,
    textAlign: "right",
    paddingVertical: 0,
  },
  sectionTitle: {
    fontSize: 13, color: colors.textTertiary, fontWeight: "600",
    textAlign: "right",
    paddingHorizontal: space[4], paddingTop: space[5], paddingBottom: space[2],
  },
  row: {
    flexDirection: "row-reverse",
    alignItems: "center",
    gap: space[3],
    paddingVertical: space[3],
    paddingHorizontal: space[4],
  },
  rowPress: { backgroundColor: colors.surfaceRaised },
  iconWrap: {
    width: 36, height: 36, borderRadius: 18,
    backgroundColor: colors.surfaceRaised,
    alignItems: "center", justifyContent: "center",
  },
  rowTitle: { fontSize: 15, color: colors.text, textAlign: "right", fontWeight: "500" },
  rowSub: { fontSize: 12, color: colors.textSecondary, textAlign: "right", marginTop: 2 },
  sep: { height: StyleSheet.hairlineWidth, backgroundColor: colors.divider, marginInlineStart: space[4] + 36 + space[3] },
});
