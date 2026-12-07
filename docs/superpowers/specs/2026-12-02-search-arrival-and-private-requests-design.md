# Search Arrival and Private Requests Design

## Intent

Drivers search by address, receive a traffic aware arrival estimate, and may override arrival manually. They can request a private parking interval. Hosts review requests in arrival order, chat with applicants, and approve one compatible request. Payment begins only after approval.

## Boundaries

- Google Places resolves addresses and landmarks; browser geolocation requires permission. A manually selected origin remains available.
- Google Routes supplies duration and traffic aware arrival. Provider failure leaves the arrival field editable and never invents a duration.
- Search uses explicit arrival and exit times, radius, maximum price, and vehicle size. Saved routines propose a route; current travel time must be fetched again.
- Prediction is a separate input to public lot ranking and remains unavailable until its release gate passes. No weather or camera input enters predictions.
- Private request, message, and host block records live in separate tables. Listings are available by default except during host blocks and confirmed bookings. Pending requests do not reserve capacity.
- Approval locks the listing, checks blocks and confirmed bookings, creates the booking and reservation atomically, and transitions competing requests. Database overlap constraints remain the final guard.
- Only request participants can read their messages. Hosts choose when to start a conversation. A host may decline or close a conversation; the driver is notified.
- No payment is taken for a pending request. The existing mock payment path must not claim a real charge. Real payment capture requires an explicit provider integration and a verified failure flow.
- All timestamps are stored in UTC and shown in Asia/Jerusalem. Half open intervals permit adjacent reservations.

## Delivery

First ship address and ETA with manual override. Then ship requests, calendar blocks, conversation, approval, and post approval payment state. Public lot ranking and tariff calculations follow as separate deliverables after their data contracts are verified.

## Approaches

The existing instant booking flow could be extended, but it currently confirms and marks mock payment immediately. A separate request subsystem was selected to protect the existing flow and make the host approval boundary explicit. The new subsystem must reuse the booking overlap constraint at approval rather than inventing a parallel reservation truth.
