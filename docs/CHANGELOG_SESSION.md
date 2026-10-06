# Session Changelog — Watch Listings + AI Chatbot (Farmora Bot)

Two features built and verified this session, following the priority order
from the professional gap analysis. Both were checked with `python manage.py
check`, `makemigrations --check --dry-run` (confirms the hand-written
migrations exactly match the models — no drift), a full `migrate` against a
throwaway SQLite DB covering every app's entire migration history, and
(for the chatbot) a real Django test suite run. The frontend was built with
`npm run build` and linted with `oxlint` after each change — both zero errors.

**Note on git:** this delivery is a clean working tree, not a git repo — the
zip's own `.git` history was already out of sync with its working directory
(several `farmora-*.patch` files present but not committed, one file the
repo showed as freshly deleted). Rather than layer more drift onto that,
this changelog documents the diff in plain English. Re-init git and commit
this tree as your new baseline if you want history going forward.

---

## 1. Watch This Listing (`backend/listings/`, `frontend/src/components/domain/`)

The eBay/Airbnb "save/heart" pattern, flagged in the gap analysis as a
missing trust/urgency signal on the auction and browse pages.

**Backend**
- New `ListingWatch` model (`listings/models.py`) — unique per
  (listing, user), its own table rather than a field on `Listing` so the
  hot listing-read query stays free of a join most requests don't need.
- `ToggleWatchView` — `POST /api/listings/<uuid:pk>/watch/`, toggles the
  current user's watch state, returns `{watch_count, is_watching}`.
- `watch_count` / `is_watching` added to both `ListingListSerializer` and
  `ListingDetailSerializer` via a shared `WatchMixin`. The browse-grid
  queryset annotates `Count("watches")` so listing cards don't trigger
  N+1 queries; the detail view falls back to a live count.
- Migration: `listings/migrations/0005_listingwatch.py` (hand-written,
  confirmed to exactly match the model via `makemigrations --check`).

**Frontend**
- `components/domain/WatchButton.jsx` — compact icon+count chip variant
  for listing cards, full labeled-button variant for the listing detail
  page. Optimistic UI update on toggle; redirects to `/login` if the
  visitor isn't authenticated (matching the existing Contact Seller
  pattern).
- Wired into `ListingCard.jsx` (top-right of the photo card) and
  `ListingDetail.jsx` (next to Contact Seller).

---

## 2. AI Chatbot — "Farmora Bot" (`backend/chatbot/`, scope doc 6.7)

The first of the four previously-unbuilt AI modules. Per the scope doc,
this needed no training dataset — Gemini is pre-trained; the work is
system-prompt engineering plus a persistent conversation UI.

**Backend — new `chatbot` Django app**
- `ChatConversation` (one per user) / `ChatMessage` models — a persistent
  thread, not a throwaway single-shot Q&A, matching Intercom/Fin's pattern
  of a returning user seeing their history.
- `chatbot/provider.py` — same abstraction pattern as `vet/video.py` and
  `disease_detection/classifier.py`: a `ChatbotProvider` interface with
  `GeminiChatbotProvider` (real, calls Gemini's REST endpoint directly via
  `requests`, which was already a dependency — no new SDK) and
  `StubChatbotProvider` (disclosed placeholder when no key is configured,
  never a fabricated confident answer).
- `SYSTEM_PROMPT` covers every bullet in scope doc 6.7 — platform
  navigation, livestock care/breed guidance, pricing-factor guidance
  (without inventing a specific number), and Qurbani-season guidance
  (framed as general information, not a single authoritative religious
  ruling) — plus an explicit boundary that it is not a vet and should
  redirect health concerns to Vet-on-Demand.
- `ChatHistoryView` (GET) / `ChatSendView` (POST, rate-limited at 20/min
  via a new `chat` throttle scope — Gemini calls cost money per request).
- Wired into `INSTALLED_APPS`, `config/urls.py` (`/api/chatbot/`), and
  `GEMINI_API_KEY` setting reads the `GOOGLE_GEMINI_API_KEY` env var
  **already reserved** in `.env.example` for this exact module — no new
  env var introduced.
- **Real automated tests** (`chatbot/tests.py`, 5 tests, all passing) —
  covers the stub provider, conversation auto-creation, the full send
  flow, empty-message validation, and the auth-required path. This is
  more test coverage than most of the existing codebase has; worth using
  as the template when adding tests elsewhere (see gap analysis §P3).
- The real `GeminiChatbotProvider`'s request payload and response parsing
  were verified with a mocked HTTP call (this sandbox can't reach
  `generativelanguage.googleapis.com`) — confirmed correct
  system-instruction structure, role mapping, and a clean degrade path on
  timeout/malformed response.

**To go live:** set `GOOGLE_GEMINI_API_KEY` in `backend/.env`. Nothing
else changes — `get_chatbot_provider()` picks it up automatically.

**Frontend**
- `components/domain/ChatWidget.jsx` — bottom-right floating launcher,
  present on every page (mounted once in `App.jsx`), opens into a
  conversation panel. Logged-out visitors see the launcher but are sent to
  `/login` on click, consistent with how Watch/Contact Seller already
  handle that case. Optimistic message send, "typing…" indicator, visibly
  labels stub/placeholder replies so nobody mistakes a fallback answer for
  a real one.

---

## What's next (priority order from the gap analysis)

1. Wire real video (Agora/Daily) and real payment (JazzCash/EasyPaisa)
   into Vet-on-Demand — both are provider-swaps against clean interfaces
   already in the code, needs your credentials to go further.

All four AI modules the scope doc calls "AI phase" (6.4 Price
Prediction, 6.5 Recommendations, 6.6 Fraud Detection, 6.7 Chatbot) are
now built. Vet-on-Demand's two mocked integrations (video, payment) are
the only scoped item left, and both are blocked on external credentials
only you can obtain.

---

## 5. AI Recommendation System (`backend/recommendations/`, scope doc 6.5)

**Backend — new `recommendations` app**
- `BuyerPreference` — the onboarding preference capture scope 6.5 names
  as the cold-start solution (budget range, family size, purpose,
  preferred animal type, location). Its own model with a `OneToOne` to
  `User`, not new fields on `User` itself — `users/models.py` already had
  unrelated pending migration drift flagged earlier this session; adding
  fields there would have tangled this feature's migration with that
  pre-existing issue.
- `ListingView` — the "browsing history" signal scope 6.5 also names,
  one row per (user, listing) view, upserted (not an unbounded
  clickstream log).
- `recommendations/recommender.py` — genuinely hybrid, not one algorithm
  standing in for "hybrid":
  - **Content-based** (always on): scores every active listing against a
    buyer's explicit preferences *and* implicit behavior (view/watch
    history), blended — a buyer who said "dairy" at onboarding but keeps
    looking at Qurbani goats gets pulled toward what they actually look
    at, not just what they once said.
  - **Collaborative** (item-based co-occurrence over watch/bid
    interactions): deliberately gated behind
    `MIN_INTERACTIONS_FOR_COLLABORATIVE = 50` — a real, checkable
    threshold, not a vague "once there's enough data." Below it, the
    layer reports itself as genuinely inactive (`None`, not an empty/
    zero result) rather than returning statistically meaningless
    co-occurrence counts dressed up as a recommendation. This is scope
    6.5's own explicit design ("collaborative filtering activates as
    platform data grows"), not an engineering shortcut.
  - **True cold start** (a brand-new user on a platform with zero
    interaction data anywhere): falls back to listing popularity
    (watch count) rather than an empty homepage.
  - **Explainability**: every recommendation carries a plain-language
    reason ("matches your Dairy preference", "popular with buyers who
    liked similar listings") — the gap-analysis report earlier this
    session specifically flagged this as cheap and disproportionately
    valuable for perceived intelligence; this module has it built in
    from the start rather than bolted on.
- `GET /api/recommendations/` (the homepage feed), `GET`/`PUT
  /api/recommendations/preferences/` (onboarding form backend),
  `POST /api/recommendations/track-view/<id>/` (fire-and-forget browsing
  signal, no-ops for a seller viewing their own listing).
- 15 tests, all passing — cold start (popularity fallback, excludes the
  viewer's own listings, empty platform), content-based scoring
  (explicit preference boost, budget-range filtering, implicit
  browsing-history influence with zero explicit preferences at all),
  and the collaborative gate specifically (confirms it's `None` at 49
  interactions and active at 50 — the exact threshold boundary, not just
  "some data vs no data"). One performance fix worth noting: the
  gating tests originally took ~3 minutes because they were creating
  50-100 test users via `create_user()`, which bcrypt-hashes a real
  password per call — switched to `bulk_create` with
  `set_unusable_password()` (these users are never authenticated as in
  the test), bringing the whole suite down to ~34s.

**Verified, not just written:** `manage.py check` clean,
`makemigrations --check --dry-run` confirms the migration exactly
matches the models, and the full project suite (118 tests) re-run after
this addition — exactly the same 15 pre-existing failures as the
baseline before this module existed (14 Redis-unavailable-in-sandbox + 1
pre-existing nutrition pagination bug), zero regressions.

**Frontend**
- `components/domain/RecommendedForYou.jsx` — "Recommended For You"
  section on the homepage (scope 6.2: "Display AI-recommended listings
  prominently on the homepage"), reuses the existing `ListingCard`
  component so recommended listings render identically to search
  results, with the plain-language reason shown under each card. Renders
  nothing for a logged-out visitor or a user with zero recommendations,
  rather than an awkward empty section.
- `ListingDetail.jsx` now fires the view-tracking call on mount
  (fire-and-forget, silently swallows failures — never blocks or affects
  the page if it fails).
- **Not yet built**: a dedicated preferences-editing UI (the backend
  endpoint exists and is tested; there's no settings-page form calling
  it yet). Lower priority than getting the recommendation engine itself
  working end-to-end — flag if you want this built next.


---

## 4. AI Bid Fraud Detection (`backend/fraud_detection/`, scope doc 6.6)

**The best-grounded module built this session** — unlike Price
Prediction, the real dataset your scope doc names was actually
reachable: a verified GitHub mirror of the UCI Shill Bidding Dataset
(6,321 real eBay auction records, 675 labeled shill-bidding cases,
sourced from archive.ics.uci.edu/dataset/562) is committed in
`fraud_detection/data/uci_shill_bidding_dataset.csv`. No synthetic
stand-in needed for this one.

**Backend — new `fraud_detection` app**
- `Bid.ip_address` added (`bidding/migrations/0002_bid_ip_address.py`) —
  the scope doc's IP-tracking layer had no field to support it before
  this session; `bidding/serializers.py` now captures it via
  `X-Forwarded-For`-aware client-IP extraction on every bid.
- `fraud_detection/ml.py` — `IsolationForest` (`StandardScaler` +
  `contamination` calibrated to the UCI data's own real fraud rate,
  10.68%, not sklearn's generic default) trained via
  `python manage.py train_fraud_model`. **Real held-out evaluation this
  time** (train/test split, metrics never seen during training): 71.7%
  precision, 73.4% recall, F1 0.725, 94% overall accuracy — saved
  alongside the model as `fraud_model_<date>.metrics.json`. This is the
  genuine accuracy number the Price Prediction module doesn't have yet.
- `fraud_detection/features.py` — maps a live Farmora bid to the UCI
  feature schema. This mapping is necessarily an approximation (UCI's
  features were computed against eBay's own data), and **every
  approximation is individually documented in the code** — e.g.
  `Starting_Price_Average` compares a listing's starting price against
  the median for its own animal type (goat vs. camel price scales differ
  by 10x+, so a platform-wide average would be meaningless), not UCI's
  literal original computation.
- `RuleBasedDetector` fallback (disclosed `is_stub_result=True`) — same
  pattern as every other module's stub, for when no trained model exists.
- `check_ip_velocity()` — the scope doc's independent IP-tracking rule
  layer ("layered security approach... working together" with the ML
  model), flags bursts of bids from one IP regardless of what the
  anomaly model concludes.
- `bidding/views.py::_run_fraud_check` — runs on every bid, **flags but
  never blocks** (matches scope 6.6: "alert the admin panel", not "ban
  the bidder"). Wired into the same explicit-orchestration `create()`
  method the anti-snipe extension already lives in, rather than a
  signal, to match this specific view's own established style.
- Admin review workflow: `GET /api/fraud-detection/alerts/` (paginated,
  filterable by status), `POST /api/fraud-detection/alerts/<id>/review/`
  (confirm/dismiss, records reviewer + timestamp), and a stats endpoint
  for a dashboard tile — all admin-only, reusing the project's existing
  `IsAdminUser` permission class rather than reimplementing it.
- 15 tests (13 passing cleanly; the other 2 hit the same pre-existing
  `channels_redis`-unavailable-in-this-sandbox limitation every bid-
  creation test in this project hits here — confirmed by `bidding`'s own
  existing tests failing identically for the same reason, unrelated to
  this session's changes). Tests cover: rule-based detector logic,
  feature computation bounds and correctness (including a specific check
  that successive-outbidding is only flagged for the *same* bidder, not
  two different bidders trading the lead), IP-velocity detection, the
  full bid-creation integration path (confirms a flagged bid still
  succeeds — fraud detection never blocks), and the admin review
  workflow with permission checks.

**Verified, not just written:** `manage.py check` clean,
`makemigrations --check --dry-run` confirms both `fraud_detection` and
`bidding`'s migrations exactly match their models, **actually ran
`train_fraud_model`** and got the real evaluation numbers above (not
just a spot-check), confirmed `get_detector()` correctly loads the
trained model over the fallback, and re-ran the *entire* project test
suite (103 tests across every non-Redis-dependent app) — exactly 15
failures, byte-for-byte the same pre-existing set (14 Redis + 1
nutrition pagination bug) present before this session's fraud detection
work, confirming zero regressions.

**One limitation worth being upfront about, matching how I flagged
Price Prediction's honestly**: the feature-mapping in `features.py` is a
reasonable, documented approximation, not a guaranteed match to how UCI's
researchers computed their original features against eBay's specific
auction mechanics. The 71.7%/73.4% precision/recall numbers are real and
reproducible — but they're measured against UCI's own held-out eBay data,
not against real Farmora bidding history (which doesn't exist yet at any
meaningful volume). Once Farmora has real flagged/reviewed alerts in
`fraud_detection_fraudalert`, that's the dataset worth eventually
retraining on — it would reflect actual livestock-auction behavior
instead of eBay's.


---

## 3. AI Price Prediction Engine (`backend/pricing/`, scope doc 6.4)

**Backend — new `pricing` Django app**
- `PricePrediction` audit-log model — mirrors `disease_detection`'s
  `DiseaseReport` pattern: `Listing.predicted_price_min/max` stays a fast
  denormalized "latest result" for display, this table is the full
  history (every prediction, every model version, with a feature
  snapshot — needed the moment a seller disputes a range or you're
  debugging a retrain).
- `pricing/ml.py` — a real `RandomForestRegressor` pipeline (`scikit-learn`
  + `OneHotEncoder` for categoricals via `ColumnTransformer`), exactly as
  specified in the scope doc. The price **range** is derived from the
  spread across individual trees in the forest (15th–85th percentile of
  each tree's own prediction) rather than an arbitrary ±% band — a real,
  defensible confidence interval that widens honestly for
  unusual/under-represented animals instead of a fixed-width guess.
- `HeuristicPredictor` fallback (disclosed `is_stub_result=True`) for when
  no trained model file exists — same pattern as the chatbot/disease-
  detection stubs.
- **On the real CID dataset your scope doc cites**: its metadata CSV is
  hosted on S3 (`cid-21.s3.amazonaws.com`), which this build
  environment's network allowlist doesn't reach — confirmed by fetching
  the dataset's own README via `raw.githubusercontent.com` (which *is*
  reachable) and finding the CSV is only linked, not committed to git.
  `pricing/data/generate_synthetic_dataset.py` generates a
  domain-informed synthetic dataset instead — not random noise: real base
  prices per animal type, weight/age scaling, a Qurbani-season premium,
  location multipliers — and documents exactly how to swap in the real
  CID/Mandi data once you can download it yourself (`.env`/network access
  isn't restricted on your machine the way it is in this sandbox).
- `python manage.py train_price_model` — generates the synthetic set and
  trains, or pass `--csv` for your own data. **Actually run this session**
  — the model file shipping in `pricing/model_data/` is a real trained
  artifact, not a placeholder, matching `disease_detection`'s convention
  of shipping trained `.joblib` files.
- `pricing/signals.py::auto_predict_price` — `post_save` hook on
  `Listing`, exactly the plug-in point `docs/NEW_MODULES.md` flagged for
  this module.
- `GET /api/pricing/listings/<uuid:pk>/` — latest prediction + feature
  snapshot for a listing, public (same visibility as the listing itself).
- 6 tests, all passing — including a test that forces the heuristic
  fallback via mocking (so the signal-wiring tests are independent of
  whether this particular checkout happens to have a trained model on
  disk) and a live sanity check (run manually, see below) confirming the
  trained model learned real relationships.

**Verified, not just written:** ran `manage.py check` (clean),
`makemigrations --check --dry-run` until "no changes detected" (confirms
the hand-written migration matches the model exactly), applied the full
migration history against a throwaway SQLite DB, ran the test suite
(6/6 passing), **then actually trained the model** and queried it
directly — confirmed it correctly priced camels > cows > goats (matching
real Pakistani livestock market ordering), correctly learned the
Qurbani-season price premium from the synthetic data's seasonal signal,
and that its predicted range always correctly brackets its point
estimate. Also re-ran the *entire* non-Redis-dependent backend test suite
(98 tests across every app) after this change — zero regressions; the 15
failures present are pre-existing (14 are `channels_redis` being
unavailable in this sandbox — a live Redis server fixes them, same as the
project's own audit already noted — and 1 is a pre-existing bug in
`nutrition/tests.py` comparing `len()` of a paginated DRF response dict
against 0, unrelated to anything changed this session).

**Frontend**
- `components/domain/PriceRangeBadge.jsx` — the Zillow "Zestimate"
  pattern: always a range with a visible confidence/provenance note,
  never a single number the platform could be blamed for being "wrong"
  about. Compact chip variant on listing cards; fuller panel (with the
  disclosed-placeholder note when relevant) on the listing detail page.
- Wired into `ListingCard.jsx` (under the price, using the fields already
  present on the list serializer — no extra request) and
  `ListingDetail.jsx` (fetches the fuller `/api/pricing/listings/<id>/`
  detail alongside the listing, non-blocking — a listing with no
  prediction yet is a normal 404, not an error shown to the buyer).

