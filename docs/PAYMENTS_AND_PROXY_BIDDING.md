# Payments + Proxy Bidding

Two gaps closed. Backend only — frontend is the next piece.

## How to apply

Unzip over `backend/`, then:

```bash
pip install -r requirements.txt          # no new dependencies
python manage.py makemigrations --check --dry-run   # expect: No changes detected
python manage.py migrate
python manage.py test --settings=config.settings_test
```

`--settings=config.settings_test` runs the suite on in-memory SQLite so you
don't need PostgreSQL or Redis up. Full suite: **170 tests, all passing**
(was 167 with 3 failing — see "Pre-existing bugs fixed" below).

Schedule the new command next to `close_expired_auctions`:

```
*/5 * * * *  python manage.py expire_featured_placements
```

---

## 1. Payments (`backend/payments/`)

**Farmora does not process payment for the animals.** Buyer and seller
settle directly, as they do at a mandi and on OLX. The platform charges
for its own two services only:

| Purpose | Who pays | What it buys |
|---|---|---|
| `FEATURED_LISTING` | Seller | A promotion window on their own listing |
| `VET_CONSULTATION` | Patient | The consultation fee for a booked appointment |

This is the right call commercially as well as technically. Holding buyer
funds against a live animal makes you a money-services business with
escrow, refund and dispute obligations you are not licensed to carry, and
it is the single fastest way to turn an FYP into a legal problem. Charging
for platform services instead is the standard marketplace model — and it
gives you a revenue slide the panel will actually ask about.

### Featured listing tiers

Defined in `FeaturedPlacement.TIERS`, served to the frontend at
`GET /api/payments/featured/tiers/`. Change prices there, not in the
frontend.

| Tier | Price | Duration |
|---|---|---|
| Spotlight | Rs. 300 | 7 days |
| Featured | Rs. 500 | 14 days |
| Premium | Rs. 900 | 30 days |

Buying a second window while one is live **extends** it rather than
overwriting it. Overwriting would silently delete time the seller already
paid for.

### Vet consultation split

`VET_PLATFORM_COMMISSION_RATE` (default 15%) is recorded **per payment at
the rate in force that day**, not applied at payout time — so a vet's
earnings statement stays correct after you change the rate. Same model
Vetster runs: the platform takes a cut of each consultation and the vet
receives the remainder after fees.

`GET /api/payments/vet/earnings/` returns gross / commission / net. Your
vet dashboard currently has an "earnings" heading with nothing behind it;
this is what goes there.

### Endpoints

```
GET  /api/payments/featured/tiers/          public price card
POST /api/payments/featured/checkout/       {listing, tier} -> checkout instruction
POST /api/payments/consultation/checkout/   {appointment}   -> checkout instruction
GET  /api/payments/history/                 the user's own payments
GET  /api/payments/vet/earnings/            vet only
POST /api/payments/callback/                gateway return (signed)
GET  /api/payments/mock/<ref>/              dev-only fake gateway page
```

Checkout returns an instruction, not HTML:

```json
{"method": "POST", "url": "https://sandbox.jazzcash...", "fields": {...}, "is_mock": false}
```

The frontend auto-submits a hidden form for `POST`, or assigns
`location` for `REDIRECT`. Keeping markup out of the backend is what
lets the same endpoint serve a mobile app later.

### Gateway

`PAYMENT_PROVIDER=MOCK` ships as the default: a local page with Approve
and Decline buttons, no credentials, no internet. **Use this for the
demo.** A live gateway that times out in front of the panel is a bad
afternoon.

For the real thing, register free sandbox credentials at
`sandbox.jazzcash.com.pk` — self-registration, no company required — and
set:

```
PAYMENT_PROVIDER=JAZZCASH
JAZZCASH_MERCHANT_ID=
JAZZCASH_PASSWORD=
JAZZCASH_HASH_KEY=
FRONTEND_URL=http://localhost:5173
```

`MockProvider` refuses to run when `DEBUG=False`, so shipping with the
default set fails loudly rather than handing out free featured listings.
There is a test asserting exactly that.

**Verify the field list against the live sandbox docs before production.**
`providers.py` was written against the published hosted-checkout contract,
not against a live account. Two things to check first: the HMAC-SHA256
signing routine, and that amounts are sent in **paisa** (`pp_Amount` is
`30000` for Rs. 300 — sending rupees is a silent 100× undercharge and the
most common integration bug with this gateway).

Easypaisa slots in as a third class implementing `PaymentProvider`. It is
deliberately not written yet: an untested signature routine for a gateway
you have no credentials for looks finished and silently isn't.

### Security notes

- Prices come from the tier table, never the request. A client-supplied
  amount is a client-supplied discount. There's a test for it.
- Callbacks are signature-verified with a constant-time compare. Without
  that, anyone who knows a reference can POST themselves a free promotion.
- Settlement is **idempotent**. Gateways retry, users refresh, mobile
  connections deliver the same POST twice. Two tests cover this.
- A payment that has already SUCCEEDED or FAILED can never be re-settled.
- `PaymentAdmin` is fully read-only with add and delete disabled. If an
  admin can hand-edit an amount, the ledger stops being evidence.

---

## 2. Proxy bidding (`backend/bidding/proxy.py`)

You already had anti-sniping (2-minute extension, Bring a Trailer's rule).
What was missing is the other half: **maximum bids**.

A bidder submits the most they'll pay, not the amount they want to bid.
The system bids for them, one increment at a time, only as high as needed:

```
Alice sets max 500,000  ->  Alice leads at 200,000 (the opening price)
Bob   sets max 300,000  ->  Bob is bid to 300,000, Alice counters at
                            305,000 and still leads. Bob is out instantly.
```

**The winner pays one increment over the runner-up's maximum, never their
own.** That property is what makes it safe to enter an honest number, so
this isn't a convenience feature — it changes the incentive to bid truthfully.

It also matters more here than on a desktop auction site: your buyer is
frequently a farmer on an intermittent mobile connection. Without proxy
bidding a timed auction is an availability contest, won by whoever has
signal at 11:47pm rather than whoever values the animal most. Stocklive
markets the feature in exactly those terms — set a maximum and forget it.

### Increment ladder

A flat increment is wrong across two orders of magnitude. Rs. 500 is a
real step on a goat and noise on a breeding buffalo, so the step scales:

| Current price | Increment |
|---|---|
| under 25,000 | Rs. 500 |
| under 100,000 | Rs. 1,000 |
| under 500,000 | Rs. 5,000 |
| under 1,000,000 | Rs. 10,000 |
| above | Rs. 25,000 |

**This changes existing behaviour:** a one-rupee raise is no longer a
valid bid. It was technically higher and practically a denial of service
on the other bidder's attention, which is why every auction house
publishes an increment table. One of your existing tests asserted the old
behaviour and has been updated with a comment saying why.

### Rules worth knowing

- **Never bids you against yourself.** A single standing maximum enters at
  the opening price, not at its own ceiling. This is the bug that destroys
  trust in auto-bid the first time a user hits it.
- **Ties go to whoever committed first.** The only rule that doesn't reward
  refreshing the page.
- **Maximums can be raised, never lowered.** Lowering mid-auction would let
  a bidder withdraw support they've publicly committed.
- **Nobody can read your maximum.** There is no endpoint that lists other
  people's maximums at any permission level, including admin — a leaked
  maximum lets a counterparty extract the bidder's entire surplus.
- **Automatic bids are flagged** (`is_auto`) and must be labelled in the UI.
  A bid history where half the rows were never consciously placed, with no
  indication, reads as the platform faking activity.
- **Automatic bids aren't fraud-scored.** They're the platform executing an
  instruction it already accepted; scoring them would flood the admin panel
  with alerts about your own engine.

### Endpoints

```
PUT /api/listings/<id>/autobid/   {max_amount}  set or raise your maximum
GET /api/listings/<id>/autobid/                 your own maximum, or 404
```

`POST .../bids/` now returns a richer body:

```json
{"bid": {...}, "current_highest": {...}, "next_valid_bid": "41000.00",
 "auction_deadline": "...", "extended": false}
```

`current_highest` may be a different bidder than `bid` — that's a standing
maximum responding. The UI should show the outcome, not the submission.

---

## 3. Pre-existing bugs fixed

Three tests were already failing before any of this landed. All three were
real, and one of them matters.

**Fraud alerts fired on essentially every opening bid.** The Isolation
Forest is trained on eBay data where every bidder has history; a brand-new
bidder's first bid has near-empty behavioural features and scores as
anomalous almost every time. An admin queue that's 90% noise is a queue
nobody reads — worse than no fraud detection at all. Fixed with a
cold-start guard: the model's opinion counts only once a bidder has at
least 2 bids on a listing (`MIN_BIDS_FOR_ML_ALERT`). Rule-based signals
like IP velocity still alert immediately, because rules fire on observed
facts rather than on statistical distance from a population this bidder
isn't part of yet.

**A stale fraud test** asserted `is_stub_result` was True — written before
you trained the model, and a trained one now ships in `model_data/`.

**A nutrition test** read `len(response.data)` on a paginated response,
which is 4 (the envelope keys) regardless of row count. The view filters
correctly; only the assertion was wrong. Worth knowing this pattern is in
your codebase — it silently passes when it should fail.

**`makemigrations` never settled.** This one is worth reading.

`users/storage.py` passed a `FileSystemStorage` *instance* to
`FileField(storage=...)`. Django serialises that instance into every
migration touching the field — including the absolute path of whichever
machine ran `makemigrations`:

```python
storage=FileSystemStorage(location='/home/someone/farmora/backend/private_media')
```

Three things go wrong. One developer's laptop path gets committed to the
repo. The path is wrong inside Docker and in production. And because the
serialised path never matches the freshly-computed one on anyone else's
machine, `makemigrations` detects a change *every single time* and
generates an identical migration forever — which trains the whole team to
ignore migration drift, at which point a real schema change slips through
unnoticed.

Fixed by making `verification_document_storage` a **callable**. Django
resolves it lazily and serialises it as a plain reference, so the
migration carries no machine-specific state and each environment resolves
`PRIVATE_MEDIA_ROOT` to its own correct path. Worth checking your Docker
deploy after this — CNIC and PVMC uploads were writing to whatever path
happened to be baked in.

There was also index-name drift from the hand-written migrations in `vet`
and `nutrition`. All generated properly, so `makemigrations --check` is
now clean — and stays clean.

---

## Next

Frontend for both of these: the tier picker and checkout redirect,
`/billing/result`, a Billing tab on the account dashboard, the vet
earnings panel, the max-bid control on the listing page, and the featured
rail on the homepage.

The `featured_until` field and its index are already on `Listing`, and
`Listing.is_featured` is live, so the homepage rail is a one-line ordering
change whenever you want it.
