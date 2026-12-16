/** Hebrew strings for the mobile app. UI is RTL. */
export const he = {
  appName: "Just4Park",

  tabs: {
    search: "חיפוש",
    bookings: "ההזמנות שלי",
    appeals: "ערעור דוחות",
    profile: "פרופיל",
  },

  search: {
    placeholder: "הכנס כתובת או שם מקום",
    currentLocation: "המיקום הנוכחי שלי",
    recentDestinations: "יעדים אחרונים",
    popularDestinations: "פופולריים בתל אביב",
    pickOnMap: "בחר על המפה",
    departNow: "צא עכשיו",
    departAt: "צא ב-",
    duration: "משך חניה",
    search: "מצא חניה",
    filters: "סינון מתקדם",
  },

  login: {
    title: "התחברות",
    emailLabel: "אימייל",
    devSubmit: "התחבר (פיתוח)",
    devHint: "התחברות פיתוח פועלת רק מול שרת פיתוח.",
    googleSoon: "התחברות עם Google באפליקציה עדיין לא זמינה.",
    failed: "ההתחברות נכשלה. בדקו את הכתובת ונסו שוב.",
    notAvailable: "התחברות פיתוח אינה זמינה בשרת הזה.",
    offline: "לא ניתן להגיע לשרת. בדקו את החיבור ונסו שוב.",
    sessionExpired: "ההתחברות פגה. התחברו מחדש.",
  },

  voice: {
    start: "חיפוש קולי",
    startAria: "הקלט בקשת חניה",
    stop: "עצור",
    cancel: "בטל",
    requesting: "מבקש גישה למיקרופון",
    recording: "מקליט",
    transcribing: "מתמלל",
    limitReached: "ההקלטה הופסקה אחרי 20 שניות",
    transcriptLabel: "מה שנאמר (אפשר לערוך)",
    foundDestination: "יעד שזוהה:",
    confirmDestination: "אשר יעד",
    chooseDestination: "למה התכוונת?",
    destinationNotFound: "לא זוהה יעד מוכר. אפשר לערוך את הטקסט או להזין יעד ידנית.",
    commandUnsupported: "הפקודה הזו עדיין לא נתמכת. אפשר לבקש חניה ליד מקום.",
    followUpNotOnMobile: "פקודות המשך יתווספו בהמשך. אפשר לבקש חניה ליד מקום.",
    transactionNeedsScreen: "הזמנות, תשלומים וביטולים אפשר לבצע רק במסך, אחרי אישור מפורש.",
    denied: "אין הרשאה למיקרופון. אפשר להזין יעד ידנית.",
    failed: "ההקלטה נכשלה. אפשר להזין יעד ידנית.",
    errors: {
      VOICE_NO_SPEECH: "לא זוהה דיבור. נסו שוב או הזינו יעד ידנית.",
      VOICE_UNAVAILABLE: "החיפוש הקולי אינו זמין כרגע. אפשר להזין יעד ידנית.",
      VOICE_TIMEOUT: "התמלול ארך זמן רב מדי. נסו שוב או הזינו יעד ידנית.",
      VOICE_RATE_LIMITED: "יותר מדי בקשות קוליות. נסו שוב בעוד דקה.",
      VOICE_AUDIO_TOO_LARGE: "ההקלטה ארוכה או גדולה מדי.",
      VOICE_INVALID_AUDIO: "לא ניתן לעבד את ההקלטה. אפשר להזין יעד ידנית.",
      VOICE_UNSUPPORTED_MEDIA: "לא ניתן לעבד את ההקלטה. אפשר להזין יעד ידנית.",
    } as Record<string, string>,
    generic: "החיפוש הקולי נכשל. אפשר להזין יעד ידנית.",
  },

  lot: {
    recommended: "מומלץ עבורך",
    availableNow: "פנוי כעת",
    predictedAvail: "צפוי בעת ההגעה",
    totalPrice: "מחיר כולל",
    driveTime: "זמן נסיעה",
    walkTime: "זמן הליכה",
    navigate: "נווט",
    compare: "השווה",
    details: "פרטים",
    save: "שמור",
    saved: "נשמר",
    estimated: "מחיר משוער",
    verified: "מחיר מאומת",
  },

  status: {
    AVAILABLE: "פנוי",
    LIMITED: "מוגבל",
    ALMOST_FULL: "כמעט מלא",
    FULL: "מלא",
    UNKNOWN: "לא ידוע",
    CLOSED: "סגור",
  },

  sort: {
    recommended: "מומלץ",
    price: "מחיר",
    availability: "זמינות",
    distance: "מרחק",
  },

  bookings: {
    title: "ההזמנות שלי",
    active: "פעילות",
    past: "היסטוריה",
    empty: "אין הזמנות פעילות",
    emptyHint: "חפש חניה כדי להזמין את הראשונה שלך",
  },

  appeals: {
    title: "ערעור על דוח",
    uploadPrompt: "צלם או העלה דוח חניה",
    extracting: "מחלץ מידע מהדוח…",
    review: "בדוק את הפרטים",
    generate: "צור ערעור",
    submit: "שלח ערעור",
    statusDraft: "טיוטה",
    statusSubmitted: "נשלח",
    statusAccepted: "התקבל",
    statusRejected: "נדחה",
  },

  profile: {
    title: "פרופיל",
    saved: "מיקומים שמורים",
    myBookings: "ההזמנות שלי",
    myAppeals: "הערעורים שלי",
    notifications: "התראות",
    logout: "התנתקות",
  },

  auth: {
    login: "התחברות",
    emailLabel: "כתובת מייל",
    emailPlaceholder: "name@example.com",
    sendCode: "שלח קוד",
    codeLabel: "קוד אימות",
    verify: "אמת",
    resend: "שלח שוב",
  },

  common: {
    loading: "טוען…",
    error: "שגיאה",
    retry: "נסה שוב",
    cancel: "ביטול",
    confirm: "אישור",
    back: "חזור",
    close: "סגור",
    km: "ק״מ",
    min: "דק׳",
    nis: "₪",
  },
} as const;

export type I18n = typeof he;
