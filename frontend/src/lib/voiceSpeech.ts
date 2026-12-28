/** True when the browser can read text aloud (speech synthesis is available). */
export function canSpeak(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";
}

/** Reads text aloud in Hebrew. Cancels anything still speaking. Returns false if unsupported. */
export function speak(text: string, onEnd?: () => void, lang = "he-IL"): boolean {
  if (!canSpeak() || !text.trim()) return false;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  if (onEnd) { u.onend = onEnd; u.onerror = onEnd; }
  window.speechSynthesis.speak(u);
  return true;
}

/** Stops any speech that is still playing. */
export function stopSpeaking(): void {
  if (canSpeak()) window.speechSynthesis.cancel();
}
