import React, { useEffect, useState } from "react";
import { Modal, View, Text, Pressable, StyleSheet } from "react-native";
import MapView, { Marker, PROVIDER_DEFAULT } from "react-native-maps";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, radius, space } from "@/theme/tokens";
import { he } from "@/i18n/he";
import { usableCoords, type Coords } from "@/lib/geo";

const TEL_AVIV = { latitude: 32.0772, longitude: 34.7756, latitudeDelta: 0.025, longitudeDelta: 0.025 };

type Props = {
  visible: boolean;
  initial: Coords | null;
  onCancel: () => void;
  onConfirm: (pin: Coords) => void;
};

/** Full-screen map where the driver taps to drop a pin, then confirms it. */
export function PinPickerModal({ visible, initial, onCancel, onConfirm }: Props) {
  const insets = useSafeAreaInsets();
  const [pin, setPin] = useState<Coords | null>(initial);

  useEffect(() => {
    if (visible) setPin(initial);
  }, [visible, initial]);

  const region = initial ? { latitude: initial.lat, longitude: initial.lng, latitudeDelta: 0.01, longitudeDelta: 0.01 } : TEL_AVIV;

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onCancel}>
      <View style={styles.root}>
        <MapView
          style={StyleSheet.absoluteFill}
          provider={PROVIDER_DEFAULT}
          initialRegion={region}
          showsUserLocation
          onPress={(e) => {
            const { latitude, longitude } = e.nativeEvent.coordinate;
            const next = usableCoords(latitude, longitude);
            if (next) setPin(next);
          }}
        >
          {pin && (
            <Marker coordinate={{ latitude: pin.lat, longitude: pin.lng }} tracksViewChanges={false}>
              <View style={styles.pin}><Ionicons name="location" size={22} color={colors.text} /></View>
            </Marker>
          )}
        </MapView>
        <View style={[styles.top, { top: insets.top + space[3] }]}>
          <Text style={styles.hint} accessibilityLiveRegion="polite">{pin ? he.places.pinned : he.places.pinHint}</Text>
        </View>
        <View style={[styles.bottom, { bottom: insets.bottom + space[4] }]}>
          <Pressable accessibilityRole="button" disabled={!pin} onPress={() => pin && onConfirm(pin)} style={[styles.primary, !pin && { opacity: 0.4 }]}>
            <Text style={styles.primaryText}>{he.places.pinConfirm}</Text>
          </Pressable>
          <Pressable accessibilityRole="button" onPress={onCancel} style={styles.secondary}>
            <Text style={styles.secondaryText}>{he.places.cancel}</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.bg },
  top: { position: "absolute", left: space[4], right: space[4], alignItems: "center" },
  hint: { backgroundColor: colors.bg, color: colors.text, fontSize: 15, fontWeight: "600", paddingHorizontal: space[4], paddingVertical: space[2], borderRadius: radius.md, overflow: "hidden" },
  bottom: { position: "absolute", left: space[4], right: space[4], flexDirection: "row-reverse", gap: space[3], justifyContent: "center" },
  primary: { minHeight: 48, paddingHorizontal: space[6], borderRadius: radius.md, backgroundColor: colors.text, justifyContent: "center" },
  primaryText: { color: colors.bg, fontSize: 15, fontWeight: "600" },
  secondary: { minHeight: 48, paddingHorizontal: space[5], borderRadius: radius.md, backgroundColor: colors.bg, justifyContent: "center" },
  secondaryText: { color: colors.text, fontSize: 15, fontWeight: "600" },
  pin: { width: 36, height: 36, borderRadius: 18, backgroundColor: colors.bg, alignItems: "center", justifyContent: "center" },
});
