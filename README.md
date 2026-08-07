# Farmora — Livestock Health & Trading Platform

AI-powered livestock marketplace for Pakistan: listings, timed auctions, disease
detection (LSD/FMD), diet planning, price prediction, fraud detection, and
Vet-on-Demand consultations.

## Stack
- **Backend:** Django + Django REST Framework, JWT auth, Channels (WebSockets), PostgreSQL, Redis
- **Frontend:** React (Vite) + Tailwind CSS
- **Infra:** Docker Compose (local), designed for Railway/AWS EC2 deployment

## Project status: Phase 1 — Core Marketplace (Timed Auction & Bidding) ✅

Implemented so far:
- **Phase 0:** Custom `User` model (Buyer/Seller/Vet/Admin roles, CNIC + PVMC verification), JWT auth, `Listing` model + CRUD/search API, React auth flow, Docker Compose.
- **Phase 1:**
  - `Bid` model + `/api/listings/<id>/bids/` — enforces: must exceed current highest bid (or starting price), auction must be ACTIVE and not expired, sellers can't bid on their own listings.
  - **Live bidding over WebSockets** (Django Channels) — every connected client sees new bids instantly, no polling. JWT-authenticated WebSocket connections (`config/jwt_auth_middleware.py`).
  - **Outbid notifications** — the previous highest bidder is notified in-app the moment they're outbid (`Notification` model + `/api/notifications/`).
  - **Automatic auction closing** — a scheduler service (`auction-scheduler` in docker-compose) checks every 30s for expired auctions, determines the winner, marks the listing `SOLD`, and notifies both winner and seller. (This simple loop is fine for now; swap for Celery Beat before production scale.)
  - **Admin approval workflow** — new listings start as `PENDING_REVIEW`; approve/reject them from Django admin (`/admin/`) using the bulk actions on the Listings page. Full custom admin panel UI is a later module.
  - Frontend: `CreateListing` page (sellers), `ListingDetail` page with live bid history and a WebSocket-connected bidding form.

## How to test Phase 1 end-to-end

1. `docker compose up --build` (now starts 5 containers: db, redis, backend, auction-scheduler, frontend)
2. Register **two accounts**: one Seller, one Buyer (use the role picker on `/register`)
3. As the Seller: click **"List an Animal"**, choose **Timed Auction**, set the deadline a few minutes out, upload a photo, publish
4. Go to `localhost:8000/admin/`, log in as your superuser, open **Listings**, select the new listing, run the **"Approve selected listings"** action
5. As the Buyer: open the listing, place a bid — it should appear instantly in Bid History
6. Open the same listing in **two browser tabs** (or two browsers) logged in as different users — place a bid in one tab and confirm it appears live in the other, without refreshing
7. Wait for the auction deadline to pass (check within ~30s after) — the listing should flip to `SOLD` in admin, and both buyer/seller should have a new row in `/api/notifications/`

## Getting Started (Docker — recommended)

```bash
git clone <your-repo-url> farmora
cd farmora

# Backend env is already templated — review backend/.env.example and
# copy your own backend/.env (already created for local dev with a
# generated SECRET_KEY, but rotate it before you ever deploy).
cp backend/.env.example backend/.env   # if starting fresh
cp frontend/.env.example frontend/.env

docker compose up --build
```

- Backend API: http://localhost:8000/api/
- Django admin: http://localhost:8000/admin/
- Frontend: http://localhost:5173/

First time only, create a superuser to access the admin panel:
```bash
docker compose exec backend python manage.py createsuperuser
```

## Getting Started (without Docker)

**Backend**
```bash
cd backend
python -m venv venv
source venv/bin/activate      # venv\Scripts\activate on Windows
pip install -r requirements.txt
# Requires a local Postgres running with credentials matching .env
# (or temporarily switch DATABASES ENGINE to sqlite3 for quick testing)
python manage.py migrate
python manage.py runserver
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```

## Repo structure
```
farmora/
├── backend/
│   ├── config/          # Django project settings, urls, asgi
│   ├── users/            # Custom User model, auth API
│   ├── listings/         # Listing model + API
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/          # Axios client with JWT auto-refresh
│   │   ├── context/       # AuthContext
│   │   ├── pages/         # Login, Register, Home
│   │   └── components/    # (empty — shared UI pieces go here)
│   └── Dockerfile
├── docker-compose.yml
└── .gitignore
```

## Roadmap (next steps)
1. ~~**Phase 1 — Core Marketplace:** Timed Auction/Bidding (Channels)~~ ✅ done. Still pending in this phase: Messaging, Reviews, full Admin Panel dashboard.
2. **Phase 2 — AI Modules:** Price Prediction (Random Forest), Recommendation Engine, Fraud Detection (Isolation Forest), Disease Detection (Vision API + CNN), Diet Engine, Gemini Chatbot
3. **Phase 3 — Vet-on-Demand:** video consultation, appointment booking, PDF prescriptions, JazzCash/EasyPaisa payments
4. **Phase 4 — Hardening:** automated tests, rate limiting, monitoring, CI/CD, production deployment

## Security notes for a real startup launch
- Rotate `SECRET_KEY` before any public deployment — the one in `.env` is dev-only.
- Never commit `.env` (already in `.gitignore`).
- Enable `DEBUG=False` and the HTTPS/HSTS settings (already wired in `settings.py`) in production.
- CNIC and PVMC documents should eventually move to encrypted object storage (S3-compatible), not local disk.
