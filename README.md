# Farmora — Livestock Health & Trading Platform

AI-powered livestock marketplace for Pakistan: listings, timed auctions, disease
detection (LSD/FMD), diet planning, price prediction, fraud detection, and
Vet-on-Demand consultations.

## Stack
- **Backend:** Django + Django REST Framework, JWT auth, Channels (WebSockets), PostgreSQL, Redis
- **Frontend:** React (Vite) + Tailwind CSS
- **Infra:** Docker Compose (local), designed for Railway/AWS EC2 deployment

## Project status: Phase 0 — Foundation
Implemented so far:
- Custom `User` model with role-based accounts (Buyer / Seller / Vet / Admin), CNIC + PVMC verification fields
- JWT authentication (register, login, refresh, profile) at `/api/auth/`
- `Listing` + `ListingImage` models with AI-result fields pre-wired (health status, predicted price range) for later phases
- Listing CRUD + search/filter/ordering API at `/api/listings/`
- React app with auth context, auto token-refresh axios client, Login/Register/Home pages
- Full Docker Compose setup (Postgres, Redis, backend, frontend)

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
1. **Phase 1 — Core Marketplace:** Timed Auction/Bidding (Channels), Messaging, Reviews, Admin Panel
2. **Phase 2 — AI Modules:** Price Prediction (Random Forest), Recommendation Engine, Fraud Detection (Isolation Forest), Disease Detection (Vision API + CNN), Diet Engine, Gemini Chatbot
3. **Phase 3 — Vet-on-Demand:** video consultation, appointment booking, PDF prescriptions, JazzCash/EasyPaisa payments
4. **Phase 4 — Hardening:** automated tests, rate limiting, monitoring, CI/CD, production deployment

## Security notes for a real startup launch
- Rotate `SECRET_KEY` before any public deployment — the one in `.env` is dev-only.
- Never commit `.env` (already in `.gitignore`).
- Enable `DEBUG=False` and the HTTPS/HSTS settings (already wired in `settings.py`) in production.
- CNIC and PVMC documents should eventually move to encrypted object storage (S3-compatible), not local disk.
