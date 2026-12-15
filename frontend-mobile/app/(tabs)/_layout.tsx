import React from "react";
import { Tabs } from "expo-router";
import { View, Text, Platform, StyleSheet } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { colors, space } from "@/theme/tokens";
import { he } from "@/i18n/he";

type IconName = React.ComponentProps<typeof Ionicons>["name"];

export default function TabsLayout() {
  const insets = useSafeAreaInsets();
  const barHeight = 56 + Math.max(insets.bottom, 8);

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarStyle: {
          height: barHeight,
          paddingTop: 6,
          paddingBottom: Math.max(insets.bottom, 6),
          backgroundColor: colors.bg,
          borderTopWidth: StyleSheet.hairlineWidth,
          borderTopColor: colors.border,
          elevation: 0,
          shadowColor: "transparent",
        },
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.textTertiary,
        tabBarLabelStyle: { fontSize: 11, fontWeight: "500", marginTop: 2 },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: he.tabs.search,
          tabBarIcon: ({ color, focused }) => <TabIcon name={focused ? "navigate" : "navigate-outline"} color={color} />,
        }}
      />
      <Tabs.Screen
        name="bookings"
        options={{
          title: he.tabs.bookings,
          tabBarIcon: ({ color, focused }) => <TabIcon name={focused ? "calendar" : "calendar-outline"} color={color} />,
        }}
      />
      <Tabs.Screen
        name="appeals"
        options={{
          title: he.tabs.appeals,
          tabBarIcon: ({ color, focused }) => <TabIcon name={focused ? "document-text" : "document-text-outline"} color={color} />,
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: he.tabs.profile,
          tabBarIcon: ({ color, focused }) => <TabIcon name={focused ? "person-circle" : "person-circle-outline"} color={color} />,
        }}
      />
    </Tabs>
  );
}

function TabIcon({ name, color }: { name: IconName; color: string }) {
  return <Ionicons name={name} size={22} color={color} />;
}
