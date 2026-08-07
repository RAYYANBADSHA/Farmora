# New Modules: Diet & Nutrition + Vet-on-Demand

Added on top of the existing Phase 0/1 marketplace (auth, listings, bidding,
messaging, reviews, notifications, admin). Two new Django apps: `nutrition`
and `vet`. Frontend: a new "Health Center" section, browsable without login.

## How to get this running

```bash
cd backend
pip install -r requirements.txt   # adds reportlab
python manage.py migrate           # applies nutrition/0001 and vet/0001
python manage.py runserver
```

The migrations were hand-written (no network access to run `makemigrations`
against a live DB in the environment this was built in). Before relying on
them: run `python manage.py makemigrations --check --dry-run` — it should
report no changes. If it does, run `makemigrations` normally; Django will
either confirm the hand-written ones are equivalent or generate the (small)
diff.

Frontend: no new npm packages required — everything reuses your existing
UI components (Button, Panel, FormField, Alert, Badge, DashboardShell,
EmptyState, ErrorState, Skeleton) and the same axios client / AuthContext.

## What "separate section" means here

Per your requirement: Disease Detection, the Diet Advisor, and Vet-on-Demand
each work two ways:

1. **Auto-triggered in the selling flow** — a `post_save` signal on
   `Listing` (`nutrition/signals.py`) generates a `DietPlan` the moment a
   listing is created, tagged `source=LISTING` and linked back to the
   listing. (Disease detection's equivalent hook isn't built yet — that's
   still an AI-phase module — but the same signal pattern is exactly where
   it'll plug in.)
2. **Standalone in a public "Health Center"** (`/health`) — anyone can
   browse the Diet Advisor and the Vet directory with no login. Login is
   only enforced at the point of *booking* a vet or *saving* a diet plan
   (calculating one is always free/anonymous — see
   `nutrition/views.py::DietCalculateView`).

The disease-detection card on `/health` is present but disabled ("Coming
Soon") so the section's shape is already right when that module gets built.

## Diet & Nutrition (`backend/nutrition/`)

- **Formula-based, not ML** — per your scope doc, no training dataset
  needed. `engine.py` implements dry-matter-intake heuristics (species +
  purpose + health status -> green fodder / dry fodder / concentrate /
  water / expected weight gain). Documented assumptions inline; these are
  defensible estimates, not literal NRC table lookups — worth having a vet
  or animal-science advisor sanity-check the constants in `engine.py`
  before this goes to real users.
- `DietPlan` model stores every calculation a logged-in user makes (both
  standalone and listing-triggered) — visible at `/health/my-activity`.
- Anonymous calculations are never persisted.

## Vet-on-Demand (`backend/vet/`)

- **Becoming a vet**: no new flow needed — this reuses what already
  existed. Register with `role=VET` + `pvmc_license_number`, upload the
  PVMC document from Profile, admin approves via the existing
  verification-requests endpoint. Only `pvmc_verified=True` vets appear in
  the public directory.
- **Availability**: vets publish simple time slots (`VetSlot`) from
  `/dashboard/vet/availability`. Deliberately not a recurring-schedule
  engine — a flat list a vet actually keeps current beats a complex rule
  system nobody maintains.
- **Booking → lifecycle**: `PENDING` (booked, awaiting vet) → `CONFIRMED`
  (vet accepted) → `COMPLETED`. Either side can `CANCEL` while pending or
  confirmed; cancelling frees the slot back up.
- **Payment is mocked** (`MockPaymentView`) — marks `payment_status=PAID`
  instantly, no real gateway. This is a deliberate placeholder for the
  Payment Integration module (JazzCash/EasyPaisa) in your scope doc, which
  isn't built yet. Swapping it for a real gateway only touches this one
  view — the `Appointment.payment_status` field and everything that gates
  on it (video access) don't change.
- **Video is stubbed** (`vet/video.py`) — no Agora/Daily keys were
  available at build time. `VideoRoomProvider` is a clean interface;
  `StubVideoRoomProvider` produces a real room id and a working
  booking → confirm → pay → join flow end-to-end, just without an actual
  RTC connection (`ConsultationRoom.jsx` shows a placeholder panel instead
  of a live video feed). Implement `AgoraVideoRoomProvider` or
  `DailyVideoRoomProvider` against the same interface once you have keys,
  and flip `VIDEO_PROVIDER` in settings.
- **Prescriptions**: PDF generated via ReportLab the moment a vet submits
  one for a `COMPLETED` appointment (`vet/pdf.py`), matching the tooling
  choice in your scope doc. Downloadable from both the patient's
  `/health/my-activity` and the vet's dashboard.

## Still needed before these two modules are "done done"

- Real video provider (Agora/Daily keys)
- Real payment gateway (JazzCash/EasyPaisa)
- A vet-nutrition domain expert reviewing the diet engine's constants
- Everything else in your scope doc that's still unbuilt: Price Prediction,
  Recommendation Engine, Bid Fraud Detection, Chatbot, Disease Detection —
  saved for the AI phase, as agreed.
