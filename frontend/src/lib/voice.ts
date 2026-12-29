/** Why recording could not start or finish. */
export type VoiceErrorCode =
  | "UNSUPPORTED"
  | "PERMISSION_DENIED"
  | "NO_MICROPHONE"
  | "EMPTY_RECORDING"
  | "RECORDER_FAILED";

/** A recording error with a safe message for the user. */
export interface VoiceError {
  code: VoiceErrorCode;
  /** Safe, user-facing Hebrew message. */
  message: string;
}

/** Stages of recording a voice request, from idle to success or error. */
export type VoiceState =
  | "idle"
  | "requesting_permission"
  | "recording"
  | "stopping"
  | "uploading"
  | "success"
  | "error";

/** Longest single recording, in seconds. */
export const MAX_RECORDING_SECONDS = 20;

/** Hebrew phrase for how many parking lots were found (none, one, or a count). */
function foundParking(count: number): string {
  if (count === 0) return "לא נמצאו חניות";
  return count === 1 ? "נמצאה חניה אחת" : `נמצאו ${count} חניות`;
}

/** All Hebrew texts of the voice feature: labels, messages and spoken answers. */
export const voiceHe = {
  transcribing: "מתמלל...",
  understanding: "מבין מה ביקשת...",
  resolving: "מחפש את המקום...",
  retry: "נסה שוב",
  typeInstead: "הקלד במקום",
  cancelProcessing: "בטל",
  start: "התחל הקלטה קולית",
  stop: "עצור הקלטה",
  cancel: "בטל הקלטה",
  requesting: "מבקש גישה למיקרופון...",
  recording: "מקשיב...",
  stopping: "מעבד את הבקשה",
  uploading: "מעבד את הבקשה",
  success: "ההקלטה התקבלה",
  unsupported: "הדפדפן אינו תומך בהקלטה. אפשר להשתמש בחיפוש הידני",
  permissionDenied: "אין גישה למיקרופון. אפשר להשתמש בחיפוש הידני",
  noMicrophone: "לא נמצא מיקרופון. אפשר להשתמש בחיפוש הידני",
  emptyRecording: "ההקלטה ריקה, נסה שוב",
  recorderFailed: "ההקלטה נכשלה. אפשר להשתמש בחיפוש הידני",
  transcriptLabel: "מה שנאמר (אפשר לערוך)",
  detected: (name: string) => `האם התכוונת ל${name}?`,
  snapped: (spoken: string, landmark: string) => `${spoken}, מחפש ליד ${landmark}`,
  /** Before other places of the same name, once the chosen one is already in use. */
  notThis: "לא זה?",
  outOfArea: "היעד מחוץ לאזור השירות כרגע",
  pickOne: "בחר את המקום הנכון",
  confirmSearch: "חפש חניה",
  chooseDestination: "בחר יעד כדי להמשיך",
  notUnderstood: "לא הצלחנו להבין את היעד",
  editAndRetry: "אפשר לערוך את הטקסט ולנסות שוב",
  unsupportedCommand: "בשלב זה אפשר לבקש רק חיפוש חניה, למשל: תמצא לי חניה ליד שרונה",
  transcriptionFailed: "שירות הקול אינו זמין כרגע. אפשר להשתמש בחיפוש הידני",
  dismiss: "סגור",
  sortPriceOption: "מחיר (מהזול)",
  sortedNote: { price: "ממוין לפי מחיר", distance: "ממוין לפי מרחק" },
  notSorted: (by: "price" | "distance") => `אין מספיק נתונים כדי למיין לפי ${by === "price" ? "מחיר" : "מרחק"}`,
  noContext: "אין תוצאות פעילות. אפשר לבקש חיפוש חניה חדש",
  noLots: "אין חניונים להצגה",
  selectedLot: (name: string) => `נבחר: ${name}`,
  chooseLotFirst: "בחר חניון קודם, למשל: בחר את הראשון",
  lotPrice: (name: string, price: string) => `${name}: ${price}`,
  sortedByPrice: "ממיין לפי מחיר",
  sortedByDistance: "ממיין לפי מרחק הליכה",
  searchingPrivate: "מחפש חניות פרטיות",
  needDestination: "בחר יעד כדי להמשיך",
  openNavigation: "פתח ניווט",
  openBookings: "פתח את ההזמנות שלי",
  handsFree: "מצב ללא ידיים",
  handsFreeOn: "אני מקשיב. אמור לאן לחפש חניה",
  askAgain: "בסדר. לאן לחפש חניה?",
  searching: (name: string) => `מחפש חניה ליד ${name}`,
  drivingSearching: (name: string) => `נוסע ל${name} · מחפש חניה…`,
  drivingFound: (name: string, count: number) => `נוסע ל${name} · ${foundParking(count)}`,
  drivingFoundSpoken: (name: string, count: number) => `נוסע ל${name}, ${foundParking(count)}`,
  drivingMissing: (name: string, missing: string) => `נוסע ל${name} · ${missing}`,
  drivingMissingSpoken: (name: string, missing: string) => `נוסע ל${name}, ${missing}`,
  lotsNotChecked: "לא הצלחנו לבדוק חניונים ציבוריים",
  privateNotChecked: "לא הצלחנו לבדוק חניות פרטיות",
  privateNeedsArrival: "חניות פרטיות לא נבדקו, כי שעת ההגעה לא ידועה",
  arrivalAt: (time: string, tomorrow: boolean) => `הגעה ${tomorrow ? "מחר " : ""}בשעה ${time}`,
  arrivalPassed: "השעה שביקשת כבר עברה, מחפש לעכשיו",
  timeIgnored: "אי אפשר לחפש לזמן שביקשת, והחיפוש לא יתחשב בו",
  filterIgnored: {
    accessible: "הסינון לחניה נגישה עדיין לא נתמך",
    covered: "הסינון לחניה מקורה עדיין לא נתמך",
    ev: "הסינון לחניה עם טעינה לרכב חשמלי עדיין לא נתמך",
  },
  searchFailed: "החיפוש נכשל. נסו שוב",
  locationFailed: "לא הצלחנו לקבל את המיקום שלך, מחפש ליד היעד",
  locationFailedUsing: (origin: string) => `לא הצלחנו לקבל את המיקום שלך, מחשב מנקודת המוצא שבחרת: ${origin}`,
  budgetSummary: (within: number, total: number, max: number, unknown: number) =>
    `${within} מתוך ${total} חניונים עד ${max} ₪ לשעה${unknown > 0 ? ` (ל-${unknown} אין מחיר מאומת)` : ""}`,
} as const;
