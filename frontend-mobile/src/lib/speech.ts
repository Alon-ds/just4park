import AsyncStorage from "@react-native-async-storage/async-storage";
import * as Speech from "expo-speech";
import { hasHebrewVoice } from "./hebrewVoice";

const MUTE_KEY = "j4p_voice_muted";

export async function hebrewVoiceAvailable(): Promise<boolean> {
  try {
    return hasHebrewVoice(await Speech.getAvailableVoicesAsync());
  } catch {
    return false;
  }
}

export function speakHebrew(text: string): void {
  Speech.stop();
  Speech.speak(text, { language: "he-IL" });
}

export function stopSpeaking(): void {
  Speech.stop();
}

export async function readMuted(): Promise<boolean> {
  try {
    return (await AsyncStorage.getItem(MUTE_KEY)) === "1";
  } catch {
    return false;
  }
}

export async function saveMuted(muted: boolean): Promise<void> {
  try {
    await AsyncStorage.setItem(MUTE_KEY, muted ? "1" : "0");
  } catch {
    /* the choice then lasts for this session only */
  }
}
