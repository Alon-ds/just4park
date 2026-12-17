/** Reading Hebrew with a non-Hebrew voice is unintelligible, so spoken replies need a Hebrew voice. */
export function hasHebrewVoice(voices: ReadonlyArray<{ language?: string }>): boolean {
  return voices.some((voice) => /^(he|iw)([-_]|$)/i.test(voice.language ?? ""));
}
