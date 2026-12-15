import React from "react";
import { Pressable, Text, StyleSheet, ActivityIndicator, View, PressableProps } from "react-native";
import { colors, radius, space, type as T, touch } from "@/theme/tokens";

type Variant = "primary" | "secondary" | "ghost";

type Props = Omit<PressableProps, "children"> & {
  label: string;
  variant?: Variant;
  loading?: boolean;
  leading?: React.ReactNode;
  trailing?: React.ReactNode;
  full?: boolean;
};

/** Primary CTA is black (Uber-style). Secondary is outlined on white. */
export function Button({ label, variant = "primary", loading, leading, trailing, full, style, disabled, ...rest }: Props) {
  const isPrimary = variant === "primary";
  const isSecondary = variant === "secondary";
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!disabled || !!loading }}
      disabled={disabled || loading}
      style={({ pressed }) => [
        styles.base,
        isPrimary && styles.primary,
        isSecondary && styles.secondary,
        variant === "ghost" && styles.ghost,
        pressed && (isPrimary ? styles.primaryPress : styles.pressSoft),
        disabled && styles.disabled,
        full && styles.full,
        style as any,
      ]}
      {...rest}
    >
      {loading ? (
        <ActivityIndicator color={isPrimary ? colors.primaryOnText : colors.primary} />
      ) : (
        <View style={styles.row}>
          {leading}
          <Text style={[styles.label, isPrimary ? styles.labelOnDark : styles.labelOnLight]}>{label}</Text>
          {trailing}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: touch.minTarget + 4,
    paddingHorizontal: space[6],
    paddingVertical: space[3],
    borderRadius: radius.md,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: "transparent",
  },
  full: { alignSelf: "stretch" },
  row: { flexDirection: "row-reverse", alignItems: "center", gap: space[2] },
  primary: { backgroundColor: colors.primary, borderColor: colors.primary },
  primaryPress: { backgroundColor: colors.primaryPress, borderColor: colors.primaryPress },
  secondary: { backgroundColor: colors.bg, borderColor: colors.borderStrong },
  ghost: { backgroundColor: "transparent", borderColor: "transparent" },
  pressSoft: { backgroundColor: colors.accentSoft },
  disabled: { opacity: 0.45 },
  label: { fontSize: T.label.size, lineHeight: T.label.line, fontWeight: "600" },
  labelOnDark: { color: colors.primaryOnText },
  labelOnLight: { color: colors.text },
});
