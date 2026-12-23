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

  voice: {
    tapToSpeak: "לחץ ודבר",
    listening: "מקשיב… לחץ שוב כדי לסיים",
    thinking: "מבין מה ביקשת…",
    permissionDenied: "צריך הרשאת מיקרופון כדי לחפש בקול",
    unavailable: "החיפוש הקולי אינו זמין כרגע. אפשר לחפש ידנית",
    notHeard: "לא שמעתי. נסה שוב",
    unsupported: "אפשר לחפש חניה בקול, למשל: חניה זולה ליד הבימה לשלוש שעות",
    blocked: "הזמנה, תשלום, ביטול וערעור לא נעשים בקול. אפשר לעשות אותם במסך",
    placeNotFound: (p: string) => `לא מצאתי את "${p}". נסה לומר כתובת מלאה`,
    needDestination: "לאן אתה צריך חניה?",
    snapped: (spoken: string, landmark: string) => `${spoken}, מחפש ליד ${landmark}`,
    outOfArea: "היעד מחוץ לאזור השירות כרגע",
    notFound: "לא מצאתי את היעד. נסה לומר כתובת מלאה",
    confirmAsk: (p: string) => `להציג חניות ליד ${p}?`,
    confirmYes: "חפש",
    confirmNo: "ביטול",
    searching: (p: string) => `מחפש חניה ליד ${p}`,
    found: (n: number, p: string) => `מצאתי ${n} חניות ליד ${p}`,
    foundBudget: (within: number, n: number, max: number) => `${within} מתוך ${n} עד ${max} שקלים לשעה`,
    none: "לא מצאתי חניות באזור הזה",
    navigating: "פותח ניווט",
    handsFree: "מצב ללא יד",
    handsFreeOn: "אני מקשיב. אמור לאן לחפש חניה",
    handsFreeOff: "מפסיק להקשיב. לחץ על המיקרופון כדי להמשיך",
    askAgain: "בסדר. לאן לחפש חניה?",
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
