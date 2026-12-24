/**
 * End-of-speech detection from recorder metering (dB, about -160..0). Pure, so it is unit-testable.
 *
 * The noise floor is learned from the first calibration window (a car or a street is never silent), and speech
 * is anything clearly above it. The recording ends after speech followed by `silenceMs` of quiet, gives up with
 * "no_speech" when nothing was said for `noSpeechMs`, and is cut at `maxMs` regardless.
 */
export type VadResult = "continue" | "end" | "no_speech";

export type VadOptions = {
  silenceMs?: number;
  noSpeechMs?: number;
  maxMs?: number;
  calibrationMs?: number;
  /** How many dB above the noise floor counts as speech. */
  marginDb?: number;
  /** Speech must also be louder than this, so a very quiet room does not trigger on a breath. */
  minSpeechDb?: number;
};

export function createEndpointDetector(opts: VadOptions = {}) {
  const silenceMs = opts.silenceMs ?? 1200;
  const noSpeechMs = opts.noSpeechMs ?? 8000;
  const maxMs = opts.maxMs ?? 15000;
  const calibrationMs = opts.calibrationMs ?? 400;
  const marginDb = opts.marginDb ?? 12;
  const minSpeechDb = opts.minSpeechDb ?? -45;

  let floorSum = 0;
  let floorCount = 0;
  let threshold: number | null = null;
  let spoke = false;
  let lastLoudAt = 0;

  return {
    /** `db` is the current level, `elapsedMs` the time since the recording started. */
    push(db: number, elapsedMs: number): VadResult {
      if (elapsedMs >= maxMs) return spoke ? "end" : "no_speech";
      if (threshold === null) {
        floorSum += db;
        floorCount += 1;
        if (elapsedMs >= calibrationMs) threshold = Math.max(floorSum / floorCount + marginDb, minSpeechDb);
        return "continue";
      }
      if (db > threshold) {
        spoke = true;
        lastLoudAt = elapsedMs;
        return "continue";
      }
      if (spoke) return elapsedMs - lastLoudAt >= silenceMs ? "end" : "continue";
      return elapsedMs >= noSpeechMs ? "no_speech" : "continue";
    },
  };
}
