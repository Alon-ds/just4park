# זרימת בקשה: מחיפוש חניה בדפדפן ועד ההמלצות

המסמך מסביר איך לחיצה על "חפש חניה" מגיעה לשירות החניונים ובחזרה. הוא מבוסס על קריאת הקוד בענף `devloper`, ולא על הרצה.

## איפה כל חלק רץ

| קובץ | רץ ב- | תפקיד |
|---|---|---|
| [frontend/src/api/services.ts](../frontend/src/api/services.ts) | דפדפן | מגדיר את פעולות ה-API (`lotsApi.searchV2` ועוד) |
| [frontend/src/api/client.ts](../frontend/src/api/client.ts) | דפדפן | לקוח HTTP משותף: טוקן, timeout, טיפול בשגיאות |
| [frontend/vite.config.ts](../frontend/vite.config.ts) | שרת הפיתוח | proxy: מסיר את הקידומת `/api/<שירות>` ומעביר לשירות |
| [services/public_lots_service/main.py](../services/public_lots_service/main.py) | שרת | בונה את אפליקציית FastAPI ורושם את הנתיבים |
| [services/public_lots_service/routes/lots.py](../services/public_lots_service/routes/lots.py) | שרת | מנוע החיפוש: מאתר, מדרג ומחזיר המלצות |

## הדרך של בקשה אחת

1. **`SearchPage.tsx`** מפעיל חיפוש (`runSearch`) עם היעד, הזמנים וההעדפות.
2. **`services.ts`** — `lotsApi.searchV2(body)` שולח `POST /api/lots/v1/lots/search/v2`.
3. **`client.ts`** מוסיף `Authorization: Bearer <token>`. ל-POST אין timeout ברירת מחדל (הוא חל על GET בלבד).
4. **Vite proxy** מסיר את `/api/lots` ושולח ל-`public-lots-service` בנתיב `/v1/lots/search/v2`.
5. **`main.py`** רשם את `lots.router`, ולכן FastAPI מעביר את הבקשה ל-`search_v2`.
6. **`search_v2`** מזהה בקשות זהות ומריץ אותן פעם אחת (`SearchReplay`), ואז קורא ל-`_search_v2_execute`.
7. **`_search_v2_execute`** — בסדר הזה: מועמדים מ-PostgreSQL, תפוסה, הסרת חניונים סגורים, shortlist של עד 10, ניתוב נסיעה והליכה, תחזית זמינות לשעת ההגעה, תמחור, תקציב, ודירוג.
8. התשובה חוזרת כ-JSON עם עד 3 המלצות (וחניון הדמו, אם הוא מופעל).
9. **`services.ts`** מעבד את התשובה ב-`normalizeSearchResponseV2`, ו-`SearchPage.tsx` מציג אותה.

## ארבע נקודות להבנה

- **הפרדת אחריות:** `client.ts` ו-`services.ts` רצים בדפדפן; `main.py` ו-`lots.py` בשרת. הדפדפן לא ניגש למסד הנתונים.
- **תקשורת:** HTTP ו-JSON בלבד.
- **אסינכרוניות:** חישובי מסלולים לכל חניון, ושתי החיפושים (ציבורי ופרטי) ב-`runSearch`, רצים במקביל.
- **עמידות:** כשל בניתוב, בתחזית או במחיר מוריד פרט מהתוצאה ומוסיף הודעה, ולא מפיל את החיפוש. הסתברות מהתחזית נכנסת לדירוג רק אחרי שער הפצה (`validated_real` ושער שעבר).

## תשובה קצרה לריאיון (באנגלית)

"Our React frontend talks to backend microservices through one Axios client and a typed API layer. The request is routed to the matching FastAPI service. In the public parking service, the search endpoint combines a database query, current occupancy, routing, an availability forecast, pricing and ranking. The backend returns structured recommendations, which the frontend normalizes and shows. For reliability we deduplicate identical requests, ignore stale answers, use timeouts, and degrade gracefully when a part is unavailable."

## מה לא להגיד

קוד שקיים אינו הוכחה שהוא פעיל: טעינת מודל מ-S3, ארכיון GIS וחניון הדמו תלויים בדגלים ובהגדרות. אם לא בדקת שרכיב פעיל, אל תטען שהוא פעיל.
