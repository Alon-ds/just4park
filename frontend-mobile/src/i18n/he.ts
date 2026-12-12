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
