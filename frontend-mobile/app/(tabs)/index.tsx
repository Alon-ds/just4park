import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  View, Text, StyleSheet, Pressable, Platform, ActivityIndicator, Dimensions,
} from "react-native";
import { useLocalSearchParams, useRouter } from "expo-router";
import MapView, { Marker, PROVIDER_DEFAULT } from "react-native-maps";
import BottomSheet, { BottomSheetFlatList, BottomSheetView } from "@gorhom/bottom-sheet";
import { Ionicons } from "@expo/vector-icons";
import * as Location from "expo-location";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { colors, radius, space, type as T, shadow, statusColor } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { MapPin } from "@/components/MapPin";
import { LotCard } from "@/components/LotCard";
import { lots as lotsApi, type Lot, type LatLng } from "@/api/client";
import { rememberLots } from "@/api/lotCache";

// Tel Aviv default region (White City — matches the user's screenshot)
const DEFAULT_REGION = {
  latitude: 32.0772,
  longitude: 34.7756,
  latitudeDelta: 0.025,
  longitudeDelta: 0.025,
};

type SortKey = "recommended" | "price" | "availability" | "distance";

export default function HomeScreen() {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const mapRef = useRef<MapView>(null);
  const sheetRef = useRef<BottomSheet>(null);

  const [origin, setOrigin] = useState<LatLng | null>(null);
  const [destination, setDestination] = useState<LatLng | null>(null);
  const [destinationLabel, setDestinationLabel] = useState<string>("");
  const [results, setResults] = useState<Lot[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [sort, setSort] = useState<SortKey>("recommended");
  const [is3D, setIs3D] = useState(false);

  // Bottom sheet snap points: peek, half, full
  const snapPoints = useMemo(() => ["14%", "48%", "92%"], []);

  // Ask for location once
  useEffect(() => {
    (async () => {
      try {
        const { status } = await Location.requestForegroundPermissionsAsync();
        if (status !== "granted") return;
        const pos = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
        const o: LatLng = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setOrigin(o);
        mapRef.current?.animateCamera({ center: { latitude: o.lat, longitude: o.lng }, zoom: 15 }, { duration: 500 });
      } catch { /* silent */ }
    })();
  }, []);

  const runSearch = useCallback(async (dest: LatLng, label: string) => {
    setDestination(dest);
    setDestinationLabel(label);
    setLoading(true);
    try {
      const { results } = await lotsApi.search({
        destination: dest,
        origin,
        departAt: null,
        durationMinutes: 120,
        radiusMeters: 800,
      });
      rememberLots(results);
      setResults(sortLots(results, sort));
      sheetRef.current?.snapToIndex(1);
    } catch (err) {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }, [origin, sort]);

  const onSortChange = (k: SortKey) => {
    setSort(k);
    setResults((prev) => sortLots(prev, k));
  };

  const recenter = () => {
    if (!origin) return;
    mapRef.current?.animateCamera({ center: { latitude: origin.lat, longitude: origin.lng }, zoom: 15, pitch: 0, heading: 0 }, { duration: 400 });
  };
  const toggle3D = () => {
    setIs3D((v) => !v);
    mapRef.current?.animateCamera({ pitch: is3D ? 0 : 55, zoom: 17 }, { duration: 400 });
  };

  const openSearch = () => router.push({ pathname: "/search" });

  // A destination confirmed by voice on the search screen arrives as route params.
  const params = useLocalSearchParams<{ destLat?: string; destLng?: string; destLabel?: string; destNonce?: string }>();
  const handledDestination = useRef<string | null>(null);
  useEffect(() => {
    const lat = Number(params.destLat);
    const lng = Number(params.destLng);
    if (!params.destLat || !params.destLng || !Number.isFinite(lat) || !Number.isFinite(lng)) return;
    const key = `${lat},${lng},${params.destLabel ?? ""},${params.destNonce ?? ""}`;
    if (handledDestination.current === key) return;
    handledDestination.current = key;
    void runSearch({ lat, lng }, params.destLabel ?? "");
  }, [params.destLat, params.destLng, params.destLabel, params.destNonce, runSearch]);

  return (
    <View style={styles.root}>
      {/* Map */}
      <MapView
        ref={mapRef}
        style={StyleSheet.absoluteFill}
        provider={PROVIDER_DEFAULT}
        initialRegion={DEFAULT_REGION}
        showsUserLocation
        showsCompass
        showsMyLocationButton={false}
        pitchEnabled
        rotateEnabled
      >
        {destination && (
          <Marker coordinate={{ latitude: destination.lat, longitude: destination.lng }} tracksViewChanges={false}>
            <View style={styles.destPin}><Ionicons name="location" size={22} color={colors.text} /></View>
          </Marker>
        )}
        {results.map((lot) => (
          <Marker
            key={lot.id}
            coordinate={{ latitude: lot.lat, longitude: lot.lng }}
            onPress={() => setSelectedId(lot.id)}
            tracksViewChanges={false}
            anchor={{ x: 0.5, y: 1 }}
          >
            <MapPin color={statusColor(lot.status)} selected={lot.id === selectedId} />
          </Marker>
        ))}
      </MapView>

      {/* Floating search bar */}
      <Pressable
        onPress={openSearch}
        style={[styles.searchBar, { top: insets.top + space[3] }]}
        accessibilityRole="button"
        accessibilityLabel={he.search.placeholder}
      >
        <Ionicons name="search" size={18} color={colors.textSecondary} />
        <Text style={styles.searchBarText} numberOfLines={1}>
          {destinationLabel || he.search.placeholder}
        </Text>
        <View style={styles.filterBtn}>
          <Ionicons name="options-outline" size={18} color={colors.text} />
        </View>
      </Pressable>

      {/* Floating map controls — right rail (per spec: recenter, 2D/3D, compass handled by map) */}
      <View style={[styles.mapControls, { top: insets.top + 72 }]}>
        <ControlBtn icon="locate" onPress={recenter} label="המיקום שלי" />
        <ControlBtn icon={is3D ? "cube" : "cube-outline"} onPress={toggle3D} label="2D/3D" />
      </View>

      {/* Bottom sheet — results */}
      <BottomSheet
        ref={sheetRef}
        index={0}
        snapPoints={snapPoints}
        enablePanDownToClose={false}
        handleStyle={styles.sheetHandle}
        handleIndicatorStyle={styles.sheetGrab}
        backgroundStyle={styles.sheetBg}
      >
        <BottomSheetView style={styles.sheetHeader}>
          {loading ? (
            <View style={styles.sheetPeek}>
              <ActivityIndicator color={colors.text} />
              <Text style={styles.sheetPeekText}>{he.common.loading}</Text>
            </View>
          ) : results.length === 0 ? (
            <View style={styles.sheetPeek}>
              <Ionicons name="navigate-outline" size={18} color={colors.textSecondary} />
              <Text style={styles.sheetPeekText}>בחר יעד כדי לראות חניות</Text>
            </View>
          ) : (
            <>
              <View style={styles.sheetTitleRow}>
                <Text style={styles.sheetTitle}>{results.length} חניות ליעד</Text>
                <Text style={styles.sheetSubtitle} numberOfLines={1}>{destinationLabel}</Text>
              </View>
              <View style={styles.sortRow}>
                {(["recommended","price","availability","distance"] as const).map((k) => (
                  <Pressable key={k} onPress={() => onSortChange(k)} style={[styles.sortChip, sort === k && styles.sortChipActive]}>
                    <Text style={[styles.sortChipText, sort === k && styles.sortChipTextActive]}>
                      {he.sort[k]}
                    </Text>
                  </Pressable>
                ))}
              </View>
            </>
          )}
        </BottomSheetView>

        <BottomSheetFlatList
          data={results}
          keyExtractor={(item) => item.id}
          contentContainerStyle={{ paddingHorizontal: space[4], paddingBottom: space[9] }}
          renderItem={({ item, index }) => (
            <LotCard
              lot={item}
              rank={index + 1}
              onPress={() => router.push({ pathname: "/lot/[id]", params: { id: item.id } })}
              onNavigate={() => {/* open native maps */}}
              onCompare={() => {/* add to compare */}}
            />
          )}
        />
      </BottomSheet>
    </View>
  );
}

function ControlBtn({ icon, onPress, label }: { icon: any; onPress: () => void; label: string }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={label}
      style={({ pressed }) => [styles.ctrlBtn, pressed && { backgroundColor: colors.surfaceRaised }]}
    >
      <Ionicons name={icon} size={20} color={colors.text} />
    </Pressable>
  );
}

function sortLots(items: Lot[], key: SortKey): Lot[] {
  const copy = [...items];
  switch (key) {
    case "price": return copy.sort((a, b) => (a.price?.total ?? 1e9) - (b.price?.total ?? 1e9));
    case "availability": return copy.sort((a, b) => (b.availableNow ?? -1) - (a.availableNow ?? -1));
    case "distance": return copy.sort((a, b) => (a.walkDistanceM ?? 1e9) - (b.walkDistanceM ?? 1e9));
    default: return copy; // recommended = backend order
  }
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.mapLand },

  // Search bar
  searchBar: {
    position: "absolute",
    left: space[4], right: space[4],
    flexDirection: "row-reverse",
    alignItems: "center", gap: space[3],
    paddingHorizontal: space[4], paddingVertical: space[3] + 2,
    backgroundColor: colors.bg,
    borderRadius: radius.xl,
    ...shadow.floating,
  },
  searchBarText: { flex: 1, fontSize: 15, color: colors.text, textAlign: "right" },
  filterBtn: {
    width: 32, height: 32, borderRadius: 16,
    backgroundColor: colors.surfaceRaised,
    alignItems: "center", justifyContent: "center",
  },

  // Map controls
  mapControls: {
    position: "absolute",
    right: space[4],
    gap: space[2],
  },
  ctrlBtn: {
    width: 44, height: 44, borderRadius: 22,
    backgroundColor: colors.bg,
    alignItems: "center", justifyContent: "center",
    ...shadow.card,
  },

  destPin: {
    width: 36, height: 36, borderRadius: 18,
    backgroundColor: colors.bg,
    borderWidth: 2, borderColor: colors.primary,
    alignItems: "center", justifyContent: "center",
    ...shadow.card,
  },

  // Bottom sheet
  sheetBg: { backgroundColor: colors.bg, borderTopLeftRadius: 24, borderTopRightRadius: 24 },
  sheetHandle: { paddingTop: 10, paddingBottom: 4 },
  sheetGrab: { backgroundColor: colors.borderStrong, width: 40, height: 4, borderRadius: 2 },
  sheetHeader: { paddingHorizontal: space[4], paddingBottom: space[3] },
  sheetPeek: { flexDirection: "row-reverse", alignItems: "center", gap: space[2], paddingVertical: space[2] },
  sheetPeekText: { fontSize: 14, color: colors.textSecondary },

  sheetTitleRow: { paddingBottom: space[3] },
  sheetTitle: { fontSize: T.title.size, lineHeight: T.title.line, fontWeight: "600", color: colors.text, textAlign: "right" },
  sheetSubtitle: { fontSize: 13, color: colors.textSecondary, textAlign: "right", marginTop: 2 },

  sortRow: { flexDirection: "row-reverse", gap: space[2], paddingBottom: space[2] },
  sortChip: {
    paddingHorizontal: space[4], paddingVertical: space[2],
    borderRadius: radius.pill,
    backgroundColor: colors.surfaceRaised,
  },
  sortChipActive: { backgroundColor: colors.primary },
  sortChipText: { fontSize: 13, color: colors.textSecondary, fontWeight: "500" },
  sortChipTextActive: { color: colors.primaryOnText },
});
