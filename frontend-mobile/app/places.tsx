import React, { useMemo, useState } from "react";
import { View, Text, TextInput, StyleSheet, Pressable, ScrollView, ActivityIndicator, Alert } from "react-native";
import { useRouter } from "expo-router";
import { PinPickerModal } from "@/components/PinPickerModal";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space, type as T, shadow } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { savedPlaces, type SavedPlace } from "@/api/client";
import type { SavedPlaceSlot } from "@/api/types";
import { destinationParams } from "@/lib/destinationHandoff";
import { streetAddressAt } from "@/lib/reverseGeocode";
import { getCurrentPosition, PositionError } from "@/lib/currentPosition";
import { useLoad } from "@/lib/useLoad";
import { filterPlaces } from "@/lib/voice/places";
import { coordinateAddress, splitPlaces, validatePlace } from "@/places/savedPlaces";

type Draft = {
  editingId: string | null;
  slot: SavedPlaceSlot | null;
  name: string;
  address: string;
  lat: number | null;
  lng: number | null;
  query: string;
};

const emptyDraft = (slot: SavedPlaceSlot | null): Draft => ({
  editingId: null,
  slot,
  name: slot === "home" ? he.places.home : slot === "work" ? he.places.work : "",
  address: "",
  lat: null,
  lng: null,
  query: "",
});

export default function SavedPlacesScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const { state, reload } = useLoad(savedPlaces.list);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [pinning, setPinning] = useState(false);

  const split = useMemo(() => (state.status === "ready" ? splitPlaces(state.data) : null), [state]);
  const suggestions = useMemo(
    () => (draft && draft.query.trim().length >= 2 ? filterPlaces(draft.query).slice(0, 5) : []),
    [draft],
  );

  const searchHere = (place: SavedPlace) =>
    router.navigate({ pathname: "/", params: destinationParams({ name: place.name, lat: place.lat, lng: place.lng }) });

  /** Shows coordinates at once, then swaps in the street address if the geocoder finds one for the same point. */
  const upgradeAddress = async (lat: number, lng: number) => {
    const street = await streetAddressAt(lat, lng);
    if (!street) return;
    setDraft((d) => (d && d.lat === lat && d.lng === lng ? { ...d, address: street } : d));
  };

  const useCurrentLocation = async () => {
    if (!draft || busy) return;
    setBusy(true);
    setProblem(null);
    try {
      const here = await getCurrentPosition();
      setDraft((d) => d && { ...d, lat: here.lat, lng: here.lng, address: coordinateAddress(here.lat, here.lng), name: d.name || he.search.currentLocation });
      void upgradeAddress(here.lat, here.lng);
    } catch (error) {
      setProblem(he.search.locationProblems[error instanceof PositionError ? error.problem : "unavailable"]);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!draft || busy) return;
    const input = { slot: draft.slot, name: draft.name, address: draft.address, lat: draft.lat ?? Number.NaN, lng: draft.lng ?? Number.NaN };
    const invalid = validatePlace(input);
    if (invalid) return setProblem(he.places.problems[invalid]);
    setBusy(true);
    setProblem(null);
    try {
      if (draft.editingId) await savedPlaces.update(draft.editingId, input);
      else await savedPlaces.create(input);
      setDraft(null);
      await reload();
    } catch {
      setProblem(he.places.problems.saveFailed);
    } finally {
      setBusy(false);
    }
  };

  const confirmRemove = (place: SavedPlace) =>
    Alert.alert(he.places.confirmRemove(place.name), undefined, [
      { text: he.places.cancel, style: "cancel" },
      {
        text: he.places.confirmYes,
        style: "destructive",
        onPress: async () => {
          try {
            await savedPlaces.remove(place.id);
            await reload();
          } catch {
            setProblem(he.places.problems.removeFailed);
          }
        },
      },
    ]);

  const startEdit = (place: SavedPlace) => {
    setProblem(null);
    setDraft({ editingId: place.id, slot: place.slot, name: place.name, address: place.address, lat: place.lat, lng: place.lng, query: "" });
  };

  const row = (title: string, place: SavedPlace | null, slot: SavedPlaceSlot | null) => (
    <View style={styles.row} key={place?.id ?? `empty-${slot}`}>
      <Pressable
        accessibilityRole="button"
        disabled={!place}
        onPress={() => place && searchHere(place)}
        style={styles.rowMain}
      >
        <Text style={styles.rowTitle} numberOfLines={1}>{title}</Text>
        <Text style={styles.rowSub} numberOfLines={1}>
          {place ? [place.name !== title ? place.name : null, place.address].filter(Boolean).join(" · ") || he.places.notSet : he.places.notSet}
        </Text>
      </Pressable>
      {slot && (
        <Pressable accessibilityRole="button" onPress={() => { setProblem(null); setDraft(emptyDraft(slot)); }} style={styles.rowBtn}>
          <Text style={styles.rowBtnText}>{place ? he.places.replace : he.places.set}</Text>
        </Pressable>
      )}
      {place && !slot && (
        <Pressable accessibilityRole="button" onPress={() => startEdit(place)} style={styles.rowBtn}>
          <Text style={styles.rowBtnText}>{he.places.edit}</Text>
        </Pressable>
      )}
      {place && (
        <Pressable accessibilityRole="button" accessibilityLabel={he.places.remove} onPress={() => confirmRemove(place)} style={styles.iconBtn} hitSlop={8}>
          <Ionicons name="trash-outline" size={20} color={colors.text} />
        </Pressable>
      )}
    </View>
  );

  return (
    <View style={[styles.root, { paddingTop: insets.top }]}>
      <View style={styles.topBar}>
        <Pressable onPress={() => router.back()} style={styles.iconBtn} accessibilityRole="button" accessibilityLabel={he.common.back}>
          <Ionicons name="chevron-forward" size={22} color={colors.text} />
        </Pressable>
        <Text style={styles.title}>{he.places.title}</Text>
      </View>

      <ScrollView contentContainerStyle={{ paddingHorizontal: space[5], paddingBottom: insets.bottom + space[9] }} keyboardShouldPersistTaps="handled">
        {state.status === "loading" && <ActivityIndicator color={colors.text} style={{ marginTop: space[8] }} />}
        {state.status === "error" && (
          <View style={styles.center}>
            <Text style={styles.rowTitle} accessibilityRole="alert">{he.places.loadFailed}</Text>
            <Pressable accessibilityRole="button" onPress={() => void reload(true)} style={styles.primary}>
              <Text style={styles.primaryText}>{he.places.retry}</Text>
            </Pressable>
          </View>
        )}

        {split && (
          <>
            {row(he.places.home, split.home, "home")}
            {row(he.places.work, split.work, "work")}
            <Text style={styles.section}>{he.places.others}</Text>
            {split.others.length === 0 && <Text style={styles.rowSub}>{he.places.noOthers}</Text>}
            {split.others.map((place) => row(place.name, place, null))}
            {!draft && (
              <Pressable accessibilityRole="button" onPress={() => { setProblem(null); setDraft(emptyDraft(null)); }} style={styles.secondary}>
                <Ionicons name="add" size={18} color={colors.text} />
                <Text style={styles.secondaryText}>{he.places.addPlace}</Text>
              </Pressable>
            )}
          </>
        )}

        {draft && (
          <View style={styles.form}>
            <Text style={styles.section}>
              {draft.editingId ? he.places.editTitle : draft.slot === "home" ? he.places.home : draft.slot === "work" ? he.places.work : he.places.addPlace}
            </Text>
            <Text style={styles.rowSub}>{he.places.nameLabel}</Text>
            <TextInput
              value={draft.name}
              onChangeText={(name) => setDraft({ ...draft, name })}
              style={styles.input}
              textAlign="right"
              maxLength={120}
              accessibilityLabel={he.places.nameLabel}
            />
            <Pressable accessibilityRole="button" onPress={() => void useCurrentLocation()} style={styles.secondary}>
              <Ionicons name="locate" size={18} color={colors.text} />
              <Text style={styles.secondaryText}>{he.places.useCurrent}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => setPinning(true)} style={styles.secondary}>
              <Ionicons name="location" size={18} color={colors.text} />
              <Text style={styles.secondaryText}>{he.places.pickOnMap}</Text>
            </Pressable>
            <Text style={styles.rowSub}>{he.places.searchLabel}</Text>
            <TextInput
              value={draft.query}
              onChangeText={(query) => setDraft({ ...draft, query })}
              style={styles.input}
              textAlign="right"
              autoCorrect={false}
              accessibilityLabel={he.places.searchLabel}
            />
            {suggestions.map((place) => (
              <Pressable
                key={place.id}
                accessibilityRole="button"
                onPress={() => setDraft({ ...draft, lat: place.lat, lng: place.lon, address: place.name, name: draft.name || place.name, query: "" })}
                style={styles.suggestion}
              >
                <Text style={styles.rowTitle}>{place.name}</Text>
              </Pressable>
            ))}
            {draft.lat !== null && draft.lng !== null && (
              <Text style={styles.rowSub} accessibilityLiveRegion="polite">{he.places.chosen} {draft.address || coordinateAddress(draft.lat, draft.lng)}</Text>
            )}
            <View style={styles.formActions}>
              <Pressable accessibilityRole="button" disabled={busy} onPress={() => void save()} style={[styles.primary, busy && { opacity: 0.5 }]}>
                <Text style={styles.primaryText}>{busy ? he.places.saving : he.places.save}</Text>
              </Pressable>
              <Pressable accessibilityRole="button" onPress={() => { setDraft(null); setProblem(null); }} style={styles.secondary}>
                <Text style={styles.secondaryText}>{he.places.cancel}</Text>
              </Pressable>
            </View>
          </View>
        )}

        <PinPickerModal
          visible={pinning}
          initial={draft && draft.lat !== null && draft.lng !== null ? { lat: draft.lat, lng: draft.lng } : null}
          onCancel={() => setPinning(false)}
          onConfirm={(pin) => {
            setPinning(false);
            setProblem(null);
            setDraft((d) => d && { ...d, lat: pin.lat, lng: pin.lng, address: coordinateAddress(pin.lat, pin.lng), name: d.name || he.places.pinned });
            void upgradeAddress(pin.lat, pin.lng);
          }}
        />

        {problem && <Text style={styles.problem} accessibilityRole="alert">{problem}</Text>}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  topBar: { flexDirection: "row-reverse", alignItems: "center", gap: space[3], paddingHorizontal: space[4], paddingVertical: space[3] },
  title: { flex: 1, fontSize: T.display.size, lineHeight: T.display.line, fontWeight: "600", color: colors.text, textAlign: "right" },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  center: { alignItems: "center", paddingTop: space[8], gap: space[3] },
  section: { fontSize: 13, color: colors.textTertiary, fontWeight: "600", textAlign: "right", marginTop: space[6], marginBottom: space[2] },
  row: {
    flexDirection: "row-reverse", alignItems: "center", gap: space[2],
    backgroundColor: colors.bg, borderRadius: radius.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border,
    paddingVertical: space[2], paddingHorizontal: space[4], marginTop: space[3], ...shadow.card,
  },
  rowMain: { flex: 1, minHeight: 48, justifyContent: "center" },
  rowTitle: { fontSize: 16, fontWeight: "600", color: colors.text, textAlign: "right" },
  rowSub: { fontSize: 13, color: colors.textSecondary, textAlign: "right", marginTop: 2 },
  rowBtn: { minHeight: 44, paddingHorizontal: space[3], justifyContent: "center" },
  rowBtnText: { fontSize: 14, fontWeight: "600", color: colors.text },
  form: { marginTop: space[4], gap: space[2] },
  input: { fontSize: 16, color: colors.text, backgroundColor: colors.surfaceRaised, borderRadius: radius.md, paddingHorizontal: space[3], minHeight: 46 },
  suggestion: { minHeight: 44, justifyContent: "center", paddingHorizontal: space[2] },
  formActions: { flexDirection: "row-reverse", gap: space[3], marginTop: space[3] },
  primary: { minHeight: 46, paddingHorizontal: space[5], borderRadius: radius.md, backgroundColor: colors.text, justifyContent: "center", alignItems: "center" },
  primaryText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  secondary: {
    flexDirection: "row-reverse", alignItems: "center", gap: space[2], alignSelf: "flex-end",
    minHeight: 44, paddingHorizontal: space[4], borderRadius: radius.md, backgroundColor: colors.surfaceRaised, marginTop: space[3],
  },
  secondaryText: { fontSize: 15, fontWeight: "600", color: colors.text },
  problem: { fontSize: 14, color: colors.text, textAlign: "right", marginTop: space[3] },
});
