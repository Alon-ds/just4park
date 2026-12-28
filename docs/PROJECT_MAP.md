# just4park - מפת הפרויקט (איפה כל דבר נמצא)

מסמך ניווט. כל נתיב יחסי לשורש הריפו. נכתב מקריאת הקוד; מה שלא נבדק כתוב כ"לא נבדק".

## 1. תמונה כללית

```
דפדפן (frontend, פורט 5199)
   |  /api/<שירות>/...   (proxy ב-frontend/vite.config.ts, חותך את הקידומת)
   v
6 סרוויסי FastAPI (services/)         PostgreSQL (5433)  <- alembic/ (מיגרציות)
   8001 user          8004 ai (קול, סוכן, RAG)
   8002 public_lots   8005 appeals (ערעורים)
   8003 marketplace   8006 cv_edge (מצלמה)
   + services/shared (קוד משותף: config, auth, database, schemas)
   + services/prediction_service (ספרייה לחיזוי, נקראת מ-public_lots, לא סרוויס עם פורט)
```

## 2. פרונט - `frontend/`
| מה | איפה |
|---|---|
| כניסה | `frontend/src/main.tsx`, נתיבים ב-`frontend/src/App.tsx` |
| proxy לסרוויסים | `frontend/vite.config.ts` |
| קריאות API | `frontend/src/api/client.ts` (axios, טוקן), `frontend/src/api/services.ts` |
| התחברות | `frontend/src/auth/` |
| דפים | `frontend/src/pages/` (החיפוש: `SearchPage.tsx`) |
| קומפוננטות | `frontend/src/components/` |
| לוגיקה טהורה | `frontend/src/lib/` |
| תרגום עברית | `frontend/src/i18n/he.ts`, `heAppeals.ts` |
| טסטים | ליד הקוד (`*.test.ts(x)`) ו-`frontend/e2e/` (Playwright) |

## 3. חיפוש והמלצות (דירוג חניונים) - `services/public_lots_service/`
- נקודת הכניסה של החיפוש: `routes/lots.py` -> `POST /v1/lots/search/v2` (גם `GET /search`, ו-`/{lot_id}/price`).
- דירוג v1: `services/ranking.py`. נוסחה: `S = 0.35*זמינות + 0.25*(1-מחיר) + 0.25*(1-מרחק) + 0.15*העדפה`.
- דירוג v2 (הפעיל ב-`search/v2`): `services/ranking_v2.py`. זמן נסיעה, מחיר מאומת, מדיניות לנתונים חסרים, מגבלות קשיחות (`apply_hard_constraints`, מרחק הליכה מקסימלי). המשקולות בקובץ מסומנות כניסיוניות ולא מכוילות.
- מחיר ותעריפים: `services/pricing.py`, `tariff_registry.py`, `tariff_repository.py`, `gis_tariff_normalization.py`.
- מקורות נתונים: `gis_client.py` (עיריית ת"א), `ingestion.py`, `occupancy_provider.py`, `routing_policy.py` + `navigation_provider.py` (זמני נסיעה).
- ביצועים: `search_singleflight.py`, `search_metrics.py`.
- קולי (דירוג מקומות מהקול): `services/ai_service/voice/place_ranking.py`.
- טסטים: `tests/public_lots_service/` (`test_ranking*.py`, `test_search_v2_endpoint.py`).

## 4. מודל חיזוי זמינות - `services/prediction_service/`
**מה זה:** לא רשת עצבית. מודל סטטיסטי: שכיחות היסטורית לפי (חניון, סוג יום, שעה) משולבת עם הסתברות מעבר בין מצבים (מרקוב). ככל שהאופק רחוק, משקל ההיסטוריה גדל. האופקים: 15, 30, 60, 120 דקות.

| שלב | קובץ |
|---|---|
| ליבת המודל (`predict_v1`, `HistoricalParkingModel`) | `services/prediction_service/v1.py` |
| **אימון** (בונה ארטיפקט JSON עם checksum) | `scripts/ml/train_prediction_v1.py` |
| ארטיפקט ורישום גרסאות | `registry.py` (JSON בלבד, ללא pickle), `s3_model_cache.py` |
| **הגשה** (מצבים: disabled / synthetic_demo / shadow / validated_real / experimental_preview) | `serving.py`, נקרא מ-`services/public_lots_service/routes/lots.py` |
| טורניר מודלים אופליין (persistence, עונתי, מרקוב), בלי דליפת עתיד | `tournament.py`, `forecast.py`, `evaluation.py`, `features.py`, `validation.py`, `pipeline.py` |
| הרצה בצל והשוואה למציאות | `shadow_worker.py`, `shadow_ledger.py` |
| טבלאות DB | `alembic/versions/*prediction*` |
| תצוגה בפרונט | `frontend/src/lib/forecast*.ts` |
| טסטים | `tests/prediction_service/` |
| ארכיטקטורה | `docs/architecture/parking-prediction-architecture.md` |

הערה: `services/public_lots_service/services/forecast_training.py` ו-`context_forecast.py` הם הערכות גסות/ניסיוניות נפרדות (לא החיזוי של `prediction_service`).

## 5. ראייה ממוחשבת - `services/cv_edge_service/` (פורט 8006)
- זיהוי רכבים: `detector.py` (YOLOv8n מוכן + ByteTrack), ספירת שער: `gate.py`, `video.py`.
- תפוסה לפי מקום חניה: `spots.py` (מסווג sklearn, `model.p`).
- **אימון המסווג:** `scripts/ml/train_parking_spots.py` (`python -m scripts.ml.train_parking_spots data/parking_spots/<lot>`).
- נתיבים: `routes/cv.py`, `routes/spots.py`. טסטים: `tests/cv_edge_service/`.

## 6. AI - קול, סוכן, RAG - `services/ai_service/` (פורט 8004)
- קול: `voice/transcribe.py` (דיבור לטקסט), `voice/interpret.py` + `bedrock_model.py` (Claude Haiku: משפט ל-JSON), `voice/resolve.py` (יעד אמיתי), `routes/voice.py`.
- סוכן: `agent/graph.py`, `tools.py`, `prompts.py`. RAG: `rag/` (indexer, embedder, retriever), תוכן ב-`docs/rag/`.
- פרונט: `frontend/src/components/Voice*.tsx`, `frontend/src/lib/voice*.ts`.
- טסטים: `tests/ai_service/`.

## 7. ערעורי חניה - `services/appeals_service/` (פורט 8005)
- חילוץ: `services/extraction.py`, ניסוח: `drafting.py` (Claude דרך Bedrock), תקציב: `bedrock_budget.py`, חוקים: `rules.py`, `legal_registry.py`, `classification.py`.
- ידע משפטי: `docs/legal-intelligence/v10.0/`.
- פרונט: `frontend/src/pages/AppealsPage.tsx`. טסטים: `tests/appeals_service/`, benchmark ב-`benchmarks/appeals/`.

## 8. שוק מארחים והזמנות - `services/marketplace_service/` (8003)
- `routes/listings.py`, `routes/bookings.py`. פרונט: `HostPage`, `BookingPage`, `MyBookingsPage`. טסטים: `tests/marketplace_service/`.

## 9. משתמשים - `services/user_service/` (8001)
- `routes/auth.py`, `routines.py`, `saved_locations.py`. קוד משותף לאימות: `services/shared/auth.py`.

## 10. נתונים ותשתית
- מיגרציות: `alembic/versions/`. הגדרות: `services/shared/config.py` + `.env`.
- Docker: `docker-compose.yml`, `Dockerfile`, `Dockerfile.cv`. CI: `.github/workflows/ci.yml`.
- איסוף GIS ענן: `lambda/gis_collector/`, `lambda/gis_poller/`; מקומי: `scripts/poll_gis.py`.
- ייבוא/seed נתונים: `scripts/import_*.py`, `scripts/seed_*.py`. נתוני תעריפים: `reports/audits/` (נקראים על ידי סקריפטי הייבוא).

## 11. סקריפטים - `scripts/`
מאורגנים לתת-תיקיות לפי נושא (`ml`, `data_import`, `seed`, `appeals`, `db`, `ci`, `ops`). פירוט ומה שנשאר בשורש בכוונה: `scripts/README.md`.

זרימת בקשת חיפוש מהדפדפן עד ההמלצות: `docs/REQUEST_FLOW.md`.
