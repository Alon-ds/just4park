# Voice UI stages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** להציג באתר את שלבי העיבוד אחרי ההקלטה (מתמלל, מבין, מחפש מקום), עם ביטול, ושגיאת תמלול עם "נסה שוב" ו"הקלד במקום".

**Architecture:** מכונת מצבים קטנה וטהורה ב-`lib/voiceStage.ts`, קומפוננטת תצוגה `VoiceStatus` ללא לוגיקה, והפאנל מעדכן את השלב בנקודות הקיימות של `handleAudio` בלי לשנות את הלוגיקה שלה.

**Tech Stack:** React, TypeScript, Vitest + Testing Library (`frontend/`).

**Spec:** [2026-12-27-voice-ui-stages-design.md](../specs/2026-12-27-voice-ui-stages-design.md)

## Global Constraints

- היקף: `frontend/` בלבד. אין שינוי ב-`frontend-mobile/`, בשרת או בזיהוי היעד.
- כל הטקסטים בעברית ב-`voiceHe` (`frontend/src/lib/voice.ts`).
- הבדיקות הקיימות ב-`VoiceSearchPanel.test.tsx`, `VoiceSearchButton.test.tsx` ו-`e2e/voice-search.spec.ts` ממשיכות לעבור.
- שינוי שלב מוכרז ב-`role="status"`.
- ענף `devloper`, checkout `~/just4park`.

## Review Focus

- ביטול באמצע תמלול: אחרי "בטל" לא נשאר שלב או שגיאה, ותשובה מאוחרת של השרת לא משנה את המסך.
- "נסה שוב" אחרי כשל משתמש באותו אודיו, לא בהקלטה חדשה.
- הקלטה חדשה בזמן שגיאה מנקה את השגיאה.
- כשל במודל ההבנה (`interpret`) לא מציג שגיאה: הלוגיקה המקומית ממשיכה כרגיל.
- "הקלד במקום" בלי תמלול קיים פותח שדה עריכה ריק שאפשר להקליד בו.

---

### Task 1: מכונת המצבים והטקסטים

**Files:**
- Create: `frontend/src/lib/voiceStage.ts`
- Create: `frontend/src/lib/voiceStage.test.ts`
- Modify: `frontend/src/lib/voice.ts` (הוספה ל-`voiceHe`)

**Interfaces:**
- Produces:
  - `type VoiceStage = "idle" | "transcribing" | "understanding" | "resolving" | "failed"`
  - `isProcessing(stage: VoiceStage): boolean` (נכון ל-transcribing, understanding, resolving)
  - `stageLabel(stage: VoiceStage): string | null` (הטקסט מ-`voiceHe`, או null ב-idle)
  - מפתחות חדשים ב-`voiceHe`: `transcribing: "מתמלל..."`, `understanding: "מבין מה ביקשת..."`, `resolving: "מחפש את המקום..."`, `retry: "נסה שוב"`, `typeInstead: "הקלד במקום"`, `cancelProcessing: "בטל"`

- [ ] **Step 1: כתוב בדיקות נכשלות ב-`voiceStage.test.ts`**
  - `isProcessing` נכון לשלושת שלבי העיבוד ושקר ל-`idle` ול-`failed`.
  - `stageLabel("transcribing") === voiceHe.transcribing`, וכך לשני השלבים האחרים.
  - `stageLabel("failed") === voiceHe.transcriptionFailed` ו-`stageLabel("idle") === null`.
- [ ] **Step 2: הרץ ווודא כישלון:** `cd frontend && npx vitest run src/lib/voiceStage.test.ts`. צפוי: FAIL (מודול חסר).
- [ ] **Step 3: מימוש** `voiceStage.ts` והוספת המפתחות ל-`voiceHe`.
- [ ] **Step 4: הרץ שוב.** צפוי: PASS.
- [ ] **Step 5: Commit** `feat(voice-ui): add voice stage model and labels`

### Task 2: קומפוננטת `VoiceStatus` ו-`busyLabel` בכפתור

**Files:**
- Create: `frontend/src/components/VoiceStatus.tsx`
- Create: `frontend/src/components/VoiceStatus.test.tsx`
- Modify: `frontend/src/components/VoiceSearchButton.tsx` (פרופ `busyLabel?: string`; כשיש `busy` הטקסט במצב `uploading` הוא `busyLabel ?? voiceHe.uploading`)
- Test: `frontend/src/components/VoiceSearchButton.test.tsx` (בדיקה אחת חדשה)

**Interfaces:**
- Consumes: `VoiceStage`, `isProcessing`, `stageLabel` מ-Task 1.
- Produces: `VoiceStatus({ stage, onCancel, onRetry, onTypeInstead }: { stage: VoiceStage; onCancel: () => void; onRetry: () => void; onTypeInstead: () => void }): JSX.Element | null`

- [ ] **Step 1: בדיקות נכשלות**
  - `VoiceStatus` ב-`idle` לא מרנדר כלום (`container` ריק).
  - ב-`transcribing`: `role="status"` עם `voiceHe.transcribing`, וכפתור `voiceHe.cancelProcessing` שקורא ל-`onCancel`.
  - ב-`failed`: `role="alert"` עם `voiceHe.transcriptionFailed`, כפתורים `voiceHe.retry` ו-`voiceHe.typeInstead` שקוראים לפונקציות שלהם, ואין כפתור ביטול.
  - בכפתור: עם `busy` ו-`busyLabel="מתמלל..."` מוצג "מתמלל..." ולא `voiceHe.uploading`.
- [ ] **Step 2: הרץ:** `npx vitest run src/components/VoiceStatus.test.tsx src/components/VoiceSearchButton.test.tsx`. צפוי: FAIL.
- [ ] **Step 3: מימוש.** `VoiceStatus` רק מציג לפי `stage`; אין בו state.
- [ ] **Step 4: הרץ שוב.** צפוי: PASS, כולל הבדיקות הישנות של הכפתור.
- [ ] **Step 5: Commit** `feat(voice-ui): add VoiceStatus and busyLabel`

### Task 3: חיווט בפאנל

**Files:**
- Modify: `frontend/src/components/VoiceSearchPanel.tsx`
- Test: `frontend/src/components/VoiceSearchPanel.test.tsx`

**Interfaces:**
- Consumes: `VoiceStage`, `stageLabel`, `VoiceStatus`, `busyLabel`.
- Produces: אין ממשק ציבורי חדש; `VoiceSearchPanelProps` לא משתנה.

נקודות החיווט ב-`VoiceSearchPanel.tsx`:
- state `stage: VoiceStage` ו-`lastAudioRef: useRef<Blob | null>`.
- תחילת `handleAudio`: שמירת ה-blob ב-`lastAudioRef` ו-`setStage("transcribing")`.
- לפני `interpretFreeForm`: `setStage("understanding")`. לפני `voiceApi.resolve`: `setStage("resolving")`.
- ב-`catch` הקיים: `setStage("failed")` במקום `setError`, והפסקת הצגת `<p className="error">` (השגיאה מוצגת ב-`VoiceStatus`). ההקראה נשארת.
- ב-`finally` (כשהמספר הסידורי תואם) וב-`close()`: `setStage` ל-`idle`, פרט למקרה כשל.
- `handleStart`: `setStage("idle")` כדי לנקות שגיאה קודמת.
- `onRetry`: `void handleAudio(lastAudioRef.current)` אם קיים. `onTypeInstead`: `setStage("idle")` ו-`setTranscript("")` כך שהשדה הערוך מוצג. `onCancel`: `close()`.
- הכפתור מקבל `busyLabel={stageLabel(stage) ?? undefined}`; `VoiceStatus` מוצג מתחתיו רק כשהשלב הוא `failed` או כשצריך כפתור ביטול.

- [ ] **Step 1: בדיקות נכשלות** (עם הקיימים: `transcribe`/`interpret`/`resolve` כ-mocks):
  - `transcribe` תלוי ופתוח: מופיע `voiceHe.transcribing`; לחיצה על `voiceHe.cancelProcessing` מעלימה אותו, ותשובה מאוחרת של `transcribe` אחרי הביטול לא מציגה תוצאה.
  - `transcribe` נדחה: מופיע `voiceHe.transcriptionFailed` עם `role="alert"`; לחיצה על `voiceHe.retry` קוראת ל-`transcribe` שוב עם אותו ה-`Blob` (בדיקת זהות על הארגומנט הראשון) ובהצלחה מציגה את התוצאה.
  - אחרי כשל, לחיצה על "mic" מנקה את ההודעה.
  - `interpret` נדחה (ברירת המחדל בבדיקות) ואין הודעת שגיאה.
  - `voiceHe.typeInstead` פותח את שדה `voiceHe.transcriptLabel` ריק.
- [ ] **Step 2: הרץ:** `npx vitest run src/components/VoiceSearchPanel.test.tsx`. צפוי: הבדיקות החדשות נכשלות, הישנות עוברות.
- [ ] **Step 3: מימוש החיווט לפי הרשימה.** בלי שינוי בענפי ההחלטה של `handleAudio`.
- [ ] **Step 4: הרץ את כל הסט:** `npm run lint && npx tsc --noEmit && npm test`. צפוי: הכול עובר.
- [ ] **Step 5: בדיקה ידנית בדפדפן** (`npm run dev`, מקליטים בקשה, מוודאים שהשלבים מתחלפים ושביטול עובד), ואם קיים סביבה: `npm run test:e2e -- voice-search`.
- [ ] **Step 6: Commit** `feat(voice-ui): show processing stages and retry on transcription failure`

---

## Self-review

- כיסוי המסמך: שלבים (Task 1, 3), ביטול (Task 2, 3), שגיאה עם נסה שוב והקלד במקום (Task 2, 3), `busyLabel` נגד טקסט כפול (Task 2), בדיקות קיימות (Task 3 שלב 4).
- עקביות שמות: `VoiceStage`, `stageLabel`, `isProcessing`, `busyLabel`, `lastAudioRef` זהים בכל המשימות.
- בלתי נכלל במכוון: מצב ללא יד נראה, מובייל, סוגי שגיאה נוספים (הקוד מבחין כרגע בכשל תמלול אחד; חוסר היעד והאזור כבר מטופלים בפאנל).
