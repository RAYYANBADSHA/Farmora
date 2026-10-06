# Farmora — Livestock Marketplace for Pakistan

Buy and sell cows, buffaloes, goats, sheep and camels with verified sellers,
live auctions and online vet consultations. English and Urdu.

**Marketplace** — fixed-price listings and timed auctions (automatic
maximum bids, hidden reserve prices, anti-sniping), city search, photo/video
listings, chat with photos, saved listings, featured (paid) placement,
two-way reviews, reporting and blocking.
**Trust** — CNIC-verified sellers, PVMC-verified vets, admin review queue,
fraud alerts on suspicious bidding, scam-pattern warnings in chat, audit log.
**Health** — Vet-on-Demand (booking, payment, video call, PDF prescription),
diet advisor, AI disease screening for cattle photos, AI price estimates,
assistant chatbot.
**Payments** — JazzCash hosted checkout for featured listings and vet fees;
refunds and vet payouts tracked for admins.

## Stack

| | |
|---|---|
| Backend | Django 6 + Django REST Framework, JWT auth, Channels (WebSockets), Celery |
| Frontend | React 19 (Vite) + Tailwind CSS 4, installable PWA, English/Urdu (RTL) |
| Data | PostgreSQL 16, Redis 7 |
| Production | Docker Compose: Caddy (HTTPS) → Nginx → Daphne; Celery worker + beat; daily DB backups |

## Run it locally

Needs Docker Desktop.

```bash
cp backend/.env.example backend/.env       # then set SECRET_KEY
cp frontend/.env.example frontend/.env
docker compose up --build
docker compose exec backend python manage.py createsuperuser
```

- App: http://localhost:5173
- API: http://localhost:8000/api/ · API docs: http://localhost:8000/api/docs/
- Django admin: http://localhost:8000/admin/

In development, emails (verification codes, password resets, admin login
codes) are printed to the logs instead of sent: `docker compose logs -f worker backend`.
Payments use a mock gateway with Approve/Decline buttons.

## Tests

```bash
docker compose exec backend python manage.py test --settings=config.settings_test
docker compose exec frontend sh -c "npm run lint && npm run build"
```

CI (GitHub Actions) runs both on every push.

## Deploying

See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** — one server, one command,
automatic HTTPS.

## Repository layout

```
backend/
  config/            settings, URLs, ASGI, Celery, health check
  users/             accounts, auth (JWT, Google, OTP, admin 2FA), verification
  listings/          listings, photos, cities, expiry, SEO/share pages
  bidding/           bids, proxy bidding, auction closing, non-paying winners
  messaging/         buyer–seller chat (WebSockets, photos, scam hints)
  reviews/           two-way and vet reviews
  notifications/     in-app + email notifications, preferences
  payments/          JazzCash, featured listings, refunds, vet payouts
  vet/               vet directory, booking, video rooms, prescriptions
  safety/            reports, blocks, contact form
  audit/             admin action log
  nutrition/ disease_detection/ pricing/ fraud_detection/ recommendations/ chatbot/
frontend/src/
  pages/ components/ hooks/ i18n/ (en, ur) api/
deploy/              Caddyfile, backup script
docs/                deployment guide, design system, module notes
docker-compose.yml        local development
docker-compose.prod.yml   production
```
