# just4park — Mobile App (Expo / React Native)

אפליקציית מובייל טבעית ל-iOS ו-Android, בנפרד מה-web הקיים.
הפרויקט עצמאי ב-`frontend-mobile/` ולא נוגע ב-`frontend/`.

## מה יש עכשיו

```
frontend-mobile/
├─ app/                         # Expo Router (file-based)
│  ├─ _layout.tsx               # Root (RTL, navigation, safe area)
│  ├─ (tabs)/
│  │  ├─ _layout.tsx            # 4 טאבים: חיפוש / הזמנות / ערעורים / פרופיל
│  │  ├─ index.tsx              # HOME — מפה חכמה + bottom sheet
│  │  ├─ bookings.tsx
│  │  ├─ appeals.tsx
│  │  └─ profile.tsx
│  ├─ search.tsx                # מודל חיפוש יעד במסך מלא
│  └─ lot/[id].tsx              # פרטי חניה
├─ src/
│  ├─ theme/tokens.ts           # מערכת עיצוב (8pt grid, 4 גדלי טקסט, פלטה)
│  ├─ components/               # Button, LotCard, MapPin
│  ├─ api/client.ts             # לקוח API (SecureStore לטוקן)
│  └─ i18n/he.ts                # מחרוזות עברית, RTL
├─ app.json / package.json / tsconfig.json / babel.config.js
```

## התקנה והרצה

```bash
cd ~/just4park/frontend-mobile
npm install --legacy-peer-deps
npx expo start --dev-client
```

האפליקציה על Expo SDK 52, ו-Expo Go בחנויות כנראה כבר לא תומך בו: בונים development build עם `eas build --profile development`. הנחיות מלאות, כולל חיבור ל-backend ורשימת בדיקות, ב-[`docs/mobile-device-testing.md`](../docs/mobile-device-testing.md). כתובת ה-API נקבעת ב-`EXPO_PUBLIC_API_BASE_URL` (הערך ב-`app.json` → `extra.apiBaseUrl` הוא רק ברירת מחדל ישנה לפיתוח).

### חשוב — הטלפון והמחשב באותה רשת

ה-IP `10.100.102.14` הוא LAN. ודא שהטלפון מחובר לאותו ראוטר. אם ה-backend משתמש ב-HTTPS עם תעודה חתומה עצמית, Expo Go עלול לדחות — באייפון זה דורש "trust" ידני בהגדרות.

## מה דורש עוד עבודה (לפי המפרט)

מימוש מוכן: מערכת עיצוב, ניווט, home+map+sheet, חיפוש יעד, פרטי חניה, פרופיל בסיסי, API client.

עדיין לא מומש (יש skeleton):
- **Marketplace** (`app/marketplace/...`) — Airbnb-style listings
- **Host interface** (`app/host/...`) — ניהול הכרזות
- **Appeals flow מלא** — צילום → OCR → בדיקה → שליחה
- **Auth flow** — email + verification code (יש API client, אין מסך)
- **Lot comparison** (`app/compare.tsx`)
- **Map style מותאם Apple** — כרגע משתמש בברירת המחדל של react-native-maps; כדי לקבל צבעים מדויקים מהמפרט (`#F5F4F0` land, `#C6DFED` water) צריך JSON customMapStyle לאנדרואיד ו-`PROVIDER_GOOGLE` + מפתח, או לעבור ל-MapLibre עבור שליטה מלאה
- **Traffic-aware driving time** — צריך אינטגרציית routing שרת-צד
- **Push notifications** — expo-notifications
- **Tests** — אין

## בדיקות שלא יכולתי להריץ

אין לך Xcode או Android SDK במחשב. בדיקות שצריך להריץ ידנית:
1. `npm install` ו-`npx expo start`
2. פתיחה ב-Expo Go: ודא שהמסך נטען RTL, שהמפה מופיעה, שהכפתור הצף של החיפוש עובד
3. הקלדה במסך החיפוש — אוטוקומפליט על רשימת היעדים הפופולריים בת״א
4. פתיחת bottom sheet, גלילה בין snap points (14% / 48% / 92%)
5. הרשאת מיקום → המפה אמורה להתמקד אוטומטית

## למה הארכיטקטורה הזו

- **Expo Router (v4)**: ניווט לפי קבצים; קבוצת `(tabs)` ל-shell התחתון, קבוצת `(auth)` אופציונלית; מסך `search.tsx` הוא מודל מלמטה, `lot/[id]` הוא stack push
- **@gorhom/bottom-sheet**: תקן דה-פאקטו לגיליונות אינטראקטיביים ב-RN, עם snap-points ו-gesture handling טבעי
- **react-native-maps**: הכי קרוב ל-"מפה טבעית"; ב-iOS → Apple Maps, ב-Android → Google Maps. אם רוצים UI אחיד + שליטה מלאה בסטיילינג → MapLibre (אותו אחד שה-web משתמש בו)
- **expo-secure-store**: שמירת טוקן באוטנטיקציה ב-Keychain/Keystore
- **טוקנים כקוד** (`src/theme/tokens.ts`): פלטה אחת, 8pt grid, 4 גדלי טקסט, 2 משקלים — תואם לסקיל `mobile-app-ui-design`

## סטייל והחלטות

- **לבן נקי**, כפתורים ראשיים שחורים (Uber), גבולות hairline, צללים רכים
- **אין טקסט בסמני מפה** — צורת טיפה עם נקודה לבנה, צבע לפי זמינות בלבד (לפי המפרט)
- **בלי "אחוזי חיזוי" או סרגלי confidence** בממשק (לפי המפרט)
- **מחירים משוערים מסומנים במפורש** (`isEstimated`) כדי לא להטעות
- **טיפוגרפיה**: System font (SF Pro ב-iOS / Roboto ב-Android) — 4 גדלים בלבד

## חיפוש קולי (טיוטה, כבוי כברירת מחדל)

- קול: כפתור המיקרופון במסך המפה (`src/voice/`, `VoiceButton`) הוא המימוש של `devloper`: הקלטה, תמלול, פענוח ופתרון יעד בשרת. הוא דורש שהשרת יפעיל את שירותי הקול.
- `src/lib/voice/places.ts` הוא עותק של רשימת המקומות של האתר (`frontend/src/lib/places.ts`), לשימוש בהצעות מקומות. הקול עצמו נמצא ב-`src/voice/`.
- בגרסאות release הכתובת של ה-API חייבת להיות HTTPS ולהגיע מ-`EXPO_PUBLIC_API_BASE_URL`; כתובת ה-LAN ב-`app.json` מיועדת לפיתוח בלבד.
- בנייה פנימית: `eas build --profile staging` (דורש חשבון Expo ומשתנה `EXPO_PUBLIC_API_BASE_URL` בפרופיל).
- לא נבדק על מכשיר פיזי. האפליקציה עדיין לא מחוברת ל-backend האמיתי (נתיבי `/api/search` ו-`/api/auth/*` אינם קיימים בשרת, אין מסך התחברות), ולכן חיפוש קולי יעבוד מקצה לקצה רק אחרי חיבור זה. ראו `docs/voice-interface-design.md`, סעיף 9.

## חיבור ל-backend אמיתי

- הלקוח משתמש באותן קידומות כמו ה-web: `/api/users`, `/api/lots`, `/api/assistant`. בפיתוח, שרת ה-Vite של ה-web (פורט 5199) מנתב אותן לשירותים, לכן מגדירים `EXPO_PUBLIC_API_BASE_URL=http://<LAN-IP>:5199` (במקום הכתובת הישנה ב-`app.json`).
- התחברות: כפתור "המשך עם Google" (מופיע כשמוגדר Client ID לפלטפורמה: `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID` / `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID`) ו-`dev-login` לפיתוח בלבד (רק כשה-backend רץ עם `ENV=dev`). ה-backend מאמת את ה-ID token מול `POST /api/users/auth/google/id-token` ודורש `GOOGLE_MOBILE_CLIENT_IDS`. שלבי ההגדרה ב-Google Cloud ב-`docs/voice-interface-design.md`. לא נבדק עם Google אמיתי ועל מכשיר; לא עובד ב-Expo Go.
- חיפוש: `POST /api/lots/v1/lots/search/v2`. מחיר לא מאומת לא מוצג, וזמינות מוצגת רק כשהמדידה חיה, עדכנית ולא מיושנת.
- בדיקה מול שרת אמיתי: `MOBILE_E2E_BASE_URL=http://127.0.0.1:5199 npm test` (בלי המשתנה הבדיקה מדולגת). קבצי הדוגמה ב-`src/api/__fixtures__/` נוצרים מהמודלים של ה-backend: `python -m scripts.gen_mobile_contract_fixtures`.
- הזמנות: הטאב טוען את ההזמנות האמיתיות (`GET /api/marketplace/v1/bookings/mine`), פעילות מול היסטוריה, וכפתור ניווט להזמנה מאושרת. קריאה בלבד; ביטול ושינוי באתר.
- ערעורים: הטאב מציג את הערעורים האמיתיים (`/api/appeals/v1/appeals`) ומאפשר לצלם או לבחור תמונת דוח ולהעלות אותה. ההעלאה רק שומרת את הדוח; השלמת הפרטים, הנוסח והשליחה נעשים באתר, ו-Just4Park לא שולחת ערעור בשמך.
- מסך החיפוש: "המיקום הנוכחי שלי" לוקח מיקום (עד 10 שניות) ומחפש חניות לידו; "בחר על המפה" מחזיר למפה במצב בחירה (הקשה להצבת סיכה, "אשר יעד" להפעלת החיפוש). השירות מכסה כרגע את תל אביב, ומחוצה לה תוצג הודעה שלא נמצאו חניות.
- חניות מועדפות: כפתור הסימנייה במסך החניה (נשמר מיד, ומתבטל אם השרת מסרב) ומסך "חניות מועדפות" מהפרופיל. "מיקומים שמורים" (בית, עבודה ומקומות נוספים) הם פיצ'ר נפרד, עם מסך משלו מהפרופיל: הגדרה והחלפה של בית ועבודה, הוספה מהמיקום הנוכחי או מרשימת מקומות, מחיקה, וחיפוש חניה ליד מקום בלחיצה. בית ועבודה מופיעים גם בראש הצעות החיפוש. נשמר בשרת (`/api/users/v1/saved-lots`, עד 100 חניות), והוא מסונכרן עם ה-web (דף "מועדפים" וכפתור "שמור במועדפים" בתוצאות החיפוש). דורש את מיגרציה `d4e5f6071829`.
- לא נבדק על מכשיר או סימולטור.

## Build profiles

`app.config.ts` (on top of `app.json`) picks `extra` by `APP_ENV`:

| Profile | `APP_ENV` | `API_BASE_URL` | dev login |
|---|---|---|---|
| development | unset / `development` | optional (default: LAN Metro proxy URL) | yes (only when `__DEV__`) |
| preview | `preview` | **required**, `https://` | no |
| production | `production` | **required**, `https://` | no |

A non-development build without an https `API_BASE_URL` fails at config time.
