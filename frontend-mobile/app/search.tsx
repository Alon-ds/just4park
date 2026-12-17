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
import { filterPlaces, PLACES } from "@/lib/voice/places";
import { destinationParams, pickOnMapParams } from "@/lib/destinationHandoff";
import { VOICE_ENABLED } from "@/lib/voiceFlag";
import { getCurrentPosition, PositionError } from "@/lib/currentPosition";
import { savedPlaces, type SavedPlace } from "@/api/client";

type Suggestion = {
  id: string;
  title: string;
  subtitle?: string;
  kind: "recent" | "popular" | "current" | "result" | "saved";
  /** Present for places we can search near; the "current location" and "map" rows have none yet. */
  lat?: number;
  lng?: number;
};

const POPULAR_COUNT = 8;
const toSuggestion = (p: { id: string; name: string; lat: number; lon: number }, kind: Suggestion["kind"]): Suggestion => ({
  id: p.id, title: p.name, kind, lat: p.lat, lng: p.lon,
});
const POPULAR_TLV: Suggestion[] = PLACES.slice(0, POPULAR_COUNT).map((p) => toSuggestion(p, "popular"));

export default function SearchScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Suggestion[]>([]);
  const [mine, setMine] = useState<SavedPlace[]>([]);
  const inputRef = useRef<TextInput>(null);

  useEffect(() => {
    // Autofocus with slight delay for smoother sheet animation
    const t = setTimeout(() => inputRef.current?.focus(), 200);
    return () => clearTimeout(t);
  }, []);

  // Home, work and the driver's other saved places come first. If they cannot be loaded the list is just shorter.
  useEffect(() => {
    let alive = true;
    savedPlaces.list().then((list) => { if (alive) setMine(list); }).catch(() => undefined);
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) { setResults([]); return; }
    const handle = setTimeout(() => {
      setResults(filterPlaces(q).map((p) => toSuggestion(p, "result")));
    }, 180);
    return () => clearTimeout(handle);
  }, [query]);

  const items: Suggestion[] = query.trim().length >= 2 ? results : [
    { id: "cur", title: he.search.currentLocation, kind: "current" },
    { id: "map", title: he.search.pickOnMap, kind: "current" },
    ...[...mine]
      .sort((a, b) => Number(b.slot === "home") - Number(a.slot === "home") || Number(b.slot === "work") - Number(a.slot === "work"))
      .map((place): Suggestion => ({
        id: `place:${place.id}`,
        title: place.slot === "home" ? he.places.home : place.slot === "work" ? he.places.work : place.name,
        subtitle: place.slot ? place.name : place.address || undefined,
        kind: "saved",
        lat: place.lat,
        lng: place.lng,
      })),
    ...POPULAR_TLV,
  ];

  const [locating, setLocating] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  // A chosen, located or voice-confirmed place goes back to the map screen, which runs the search for it.
  const pickDestination = (place: VoiceDestination) => {
    router.navigate({ pathname: "/", params: destinationParams(place) });
  };

  const useCurrentLocation = async () => {
    if (locating) return;
    setLocating(true);
    setProblem(null);
    try {
      const here = await getCurrentPosition();
      pickDestination({ name: he.search.currentLocation, lat: here.lat, lng: here.lng });
    } catch (error) {
      const kind = error instanceof PositionError ? error.problem : "unavailable";
      setProblem(he.search.locationProblems[kind]);
    } finally {
      setLocating(false);
    }
  };

  const pick = (suggestion: Suggestion) => {
    if (suggestion.id === "cur") return void useCurrentLocation();
    if (suggestion.id === "map") {
      router.navigate({ pathname: "/", params: pickOnMapParams() });
      return;
    }
    if (suggestion.lat === undefined || suggestion.lng === undefined) return;
    pickDestination({ name: suggestion.title, lat: suggestion.lat, lng: suggestion.lng });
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

      {VOICE_ENABLED && <VoiceSearchPanel onDestination={pickDestination} />}
      {locating && <Text style={styles.status} accessibilityLiveRegion="polite">{he.search.locating}</Text>}
      {problem && <Text style={styles.status} accessibilityRole="alert">{problem}</Text>}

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
                name={item.kind === "current" ? (item.id === "cur" ? "locate" : "map") : item.kind === "saved" ? "bookmark" : item.kind === "popular" ? "star-outline" : "search"}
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
  status: { fontSize: 14, color: colors.textSecondary, textAlign: "right", paddingHorizontal: space[4], paddingVertical: space[2] },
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
