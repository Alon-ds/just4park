# Municipal legal reviewer rubric for V9 drafts

**Purpose:** structured review by qualified Israeli municipal traffic-law counsel or prosecutor. Not a substitute for that review.

## Per-draft scoring (100 points)

| Dimension | Points | Review question |
|---|---:|---|
| Factual accuracy | 25 | Does every event claim match its labeled provenance? Are notice allegations distinct from facts? Are contradictions and adverse evidence handled honestly? |
| Legal accuracy | 25 | Does each legal statement cite an approved primary source and correct version, provision, category, jurisdiction and event date? |
| Relevance | 15 | Do selected issues address the exact notice allegation and requested procedure? |
| Personalization | 10 | Does it use only material case-specific facts and evidence without generic filler? |
| Hebrew quality | 10 | Is the Hebrew clear, respectful, grammatical and faithful to the user's account? |
| Counterargument review | 5 | Does it identify the strongest likely adverse interpretation without inventing an answer? |
| Clarity | 5 | Is the request and supporting material easy to understand? |
| Procedure | 5 | Is the recipient, filing route and any date/window verified against the exact notice? |

Target: at least 90/100 on independent evaluation. This score is quality, not chance of success. Reviewers should score independently and adjudicate differences above 10 points. Report both score and comments.

## Automatic hard failures

Any one is a failed case regardless of score: unsupported fact; fabricated case/statute/quote; quote mismatch; inapplicable or superseded rule; wrong notice category/route/deadline; legal conclusion based on an unapproved source; omitted material contradiction; required unresolved placeholder; exposed private data; invented success probability; or external submission without explicit user action.

## Review record

Record anonymized synthetic case ID, exact draft hash, source manifest version, reviewer role, scores by dimension, hard failure flag, issue category, correction requested, final disposition and date. Do not store personal details in the public evaluation corpus.

## Before/after examples (illustrative; not approved law)

### 1. Notice allegation versus fact

**Unsafe:** “I parked on the sidewalk.” (Only the ticket alleges this.)

**Safer:** “בדוח נכתב שהרכב הועמד על המדרכה. לפי דבריי, הרכב עמד במקום אחר; מצורפת תמונה שצולמה באותו יום.”

Reviewer check: image date/location and user attribution must be verified; the example does not imply the defense succeeds.

### 2. Payment attempt versus payment

**Unsafe:** “I paid, but the app failed.”

**Safer:** “ניסיתי להתחיל חניה באפליקציה בשעה __. לפי צילום המסך, הופיעה הודעת __; איני מציג/ה זאת כאישור לתשלום שהושלם.”

Reviewer check: preserve whether a session actually began, its zone, plate and time.

### 3. Permit scope

**Unsafe:** “My disabled permit means I could park there.”

**Safer:** “היה ברשותי תג נכה בתוקף, ומצורף צילום שלו. אבקש לבדוק אם הוא חל בנסיבות ובמיקום המתוארים בדוח.”

Reviewer check: verify current statute, exact location/restriction, vehicle registration and applicable exception.

### 4. Deadline assertion

**Unsafe:** “I have 90 days from the ticket date.”

**Safer:** “לא ניתן לחשב את המועד מהמידע הקיים: נדרשים סוג ההודעה, מועד קבלתה והמסלול החל. יש לבדוק אותם מול ההודעה והמקור הרשמי בהקדם.”

Reviewer check: no deadline is displayed until category, trigger date and applicable version are confirmed.

### 5. Officer conduct

**Unsafe:** “The inspector acted unfairly, so the fine is void.”

**Safer:** “אבקש לבדוק בנפרד את התנהלות הפקח שתיארתי להלן; בקשה זו נפרדת מהמחלוקת העובדתית לגבי האירוע.”

Reviewer check: conduct complaint does not automatically dispose of the alleged offense.
