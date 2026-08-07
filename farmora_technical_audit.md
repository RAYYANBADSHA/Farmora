# Farmora — Technical Audit Report

**Prepared by:** Principal Engineer Review
**Scope:** Full codebase as of commit `5327915` (Phase 0 + Phase 1 + Design Pass)
**Codebase size:** ~1,233 lines of application code (Python + JSX) across 45 backend files and 15 frontend files
**Method:** Static inspection of every source file, config file, and dependency manifest. No code was modified for this report.

---

## Executive Summary

The codebase is an early-stage MVP (auth, listings, live-bidding auctions) with a working end-to-end flow. Architecture decisions are reasonable for the current scale (modular Django apps, JWT auth, Channels for WebSockets). However, it is **not production-ready**: there is one active bug affecting local dev (static files), one **critical security issue** (CNIC/PVMC identity documents are publicly readable with no auth), a **latent bug** that will break token refresh in production (`token_blacklist` app not installed), zero automated test coverage, and no rate limiting anywhere. None of this is unusual for an MVP at this stage — but the priority list at the end should be treated as required work before any real user data touches this system.

---

## 1. Project Folder Structure

```
farmora/
├── backend/                  Django project
│   ├── config/                Settings, URLs, ASGI, JWT WS middleware
│   ├── users/                 Custom User model + auth API
│   ├── listings/               Listing model + API
│   ├── bidding/                Bid model + API + WebSocket consumer
│   ├── notifications/          Notification model + API + WebSocket consumer
│   └── media/                  Uploaded files (dev only, disk-backed)
├── frontend/                 React (Vite) SPA
│   └── src/
│       ├── api/                 axios client, WebSocket hook
│       ├── context/             AuthContext (global auth state)
│       ├── components/          Shared UI (currently: Header only)
│       └── pages/               Route-level components
├── nginx/                    Empty — created, never used
├── docs/                     Empty — created, never used
└── docker-compose.yml        5 services: db, redis, backend, scheduler, frontend
```

**Observations:**
- `nginx/` and `docs/` are empty placeholder directories with no content — dead scaffolding.
- No `tests/` directory at project root; tests are per-Django-app but all are stub files (see §16).
- No `scripts/` or `Makefile` for common dev tasks (migrate, seed data, lint) — every operation is a raw `docker compose exec` command, which is fine for one developer but will cause friction across a 3-person team.

---

## 2. Frontend Architecture

- **Stack:** React 19, Vite 8, React Router 7, Tailwind CSS 4 (via `@tailwindcss/vite`), axios.
- **State management:** React Context only (`AuthContext`). No Redux/Zustand — appropriate at current scope, but auction/notification state is currently re-fetched per-page rather than centralized, which will duplicate logic as more pages need live bid/notification data.
- **Routing:** Flat route table in `App.jsx` (5 routes). No route guards — e.g. `/listings/new` renders a "not a seller" message *after* the component mounts and fetches data, rather than redirecting before render. No `PrivateRoute`/`RequireAuth` wrapper exists at all; an unauthenticated user can navigate to `/listings/new` and see a flash of the form before any check occurs (there currently is no check at all on the unauthenticated case — only role is checked, not login state).
- **WebSocket handling:** One hook (`useAuctionSocket`), used once. Reasonable, but there's no shared WebSocket manager — the notification WebSocket route (`/ws/notifications/`) defined on the backend (`config/routing.py`) is **never connected to from the frontend**. Notifications are modeled and broadcast server-side but there is no UI that displays them. This is a backend/frontend integration gap, not a bug.
- **No loading/error boundary components** — each page hand-rolls its own `loading`/`error` state with duplicated patterns (see §10, §18).
- **No environment-based API URL fallback safety** — `client.js` defaults to `http://localhost:8000/api` if `VITE_API_URL` is unset, which is correct for dev but would silently misroute if forgotten in a prod build.

---

## 3. Backend Architecture

- **Stack:** Django 6.0.7, Django REST Framework 3.17, Django Channels 4.3 (ASGI/WebSockets), Daphne as the ASGI server, PostgreSQL, Redis (channel layer).
- **App structure:** Four Django apps (`users`, `listings`, `bidding`, `notifications`), each following a consistent model → serializer → view → urls pattern. This is idiomatic Django and easy to extend — good foundation for the AI modules planned next.
- **ASGI setup:** `config/asgi.py` combines HTTP and WebSocket protocols via `ProtocolTypeRouter`, with a custom `JWTAuthMiddleware` authenticating WebSocket connections via a `?token=` query param. This is a reasonable pattern, though query-param tokens are logged in most reverse-proxy/load-balancer access logs by default — worth switching to a subprotocol-header-based handshake before production.
- **No service layer separation for business logic beyond `notifications/services.py`** — most business logic (bid validation, auction closing) lives directly in serializers and management commands. Fine at this size; will need extraction as AI modules add complexity.
- **Scheduled jobs:** auction-closing runs via a **`while True: sleep(30)` shell loop in a dedicated container**, not Celery Beat or a cron job. This works but is not observable (no retry/backoff, no failure alerting, no distributed lock if scaled to multiple replicas — running two replicas of this container would double-process every auction close and could send duplicate notifications).

---

## 4. Database Structure

| Model | Key fields | Notes |
|---|---|---|
| `users.User` | UUID PK, role (enum), CNIC/PVMC verification fields, rating aggregate fields | Extends `AbstractUser` — correct approach for a custom user model from project start. |
| `listings.Listing` | UUID PK, FK seller, FK winner (nullable), AI-result fields (`health_status`, `predicted_price_min/max`), status enum | AI fields are present but unpopulated — correctly pre-wired for Phase 2. |
| `listings.ListingImage` | UUID PK, FK listing, `is_primary` flag | No max-image-count constraint — a seller can upload unlimited images per listing. |
| `bidding.Bid` | UUID PK, FK listing, FK bidder, amount | No `unique_together` or DB-level constraint preventing duplicate simultaneous bids at the same amount (race condition — see §12). |
| `notifications.Notification` | UUID PK, FK user, type enum, generic `related_listing_id` (not a real FK) | `related_listing_id` is a raw UUID field, not a ForeignKey — no referential integrity, no cascade delete, no join capability. Deliberate for genericity but worth reconsidering. |

**Missing indexes:** `Bid.listing + amount` is indexed (good — it's the hot query for "current highest bid"). `Notification.user + is_read` is indexed. No composite index on `Listing(status, listing_mode, auction_deadline)`, which is exactly the query the auction-closing scheduler runs every 30 seconds — currently a sequential-ish scan as listing volume grows.

**Migrations:** All four apps have clean, auto-generated migrations with no manual edits or squashing needed yet. `listings` has 3 migrations already (0001, 0002 initial fields, 0003 adding `winner`) — normal for iterative development, no action needed.

---

## 5. Authentication Implementation

- **Scheme:** JWT via `djangorestframework-simplejwt`. Access token: 30 min. Refresh token: 7 days, rotating, with `BLACKLIST_AFTER_ROTATION = True`.
- **Bug (latent, will break in practice):** `BLACKLIST_AFTER_ROTATION = True` requires `rest_framework_simplejwt.token_blacklist` to be in `INSTALLED_APPS` with its own migrated tables. **It is not present in `INSTALLED_APPS`.** As currently configured, calling the refresh endpoint will either silently fail to blacklist rotated tokens (defeating the security purpose of rotation) or raise a runtime error, depending on library version behavior. This has likely not been noticed yet because most manual testing sessions don't run long enough to trigger a token refresh.
- **Token storage:** Access and refresh tokens are stored in `localStorage` (`AuthContext.jsx`, `client.js`). This is a standard but known-risky pattern — any successful XSS on the frontend can exfiltrate both tokens. `httpOnly` cookies would be more secure but require CSRF handling and a same-site deployment topology; a reasonable tradeoff to revisit before production, not necessarily wrong for an MVP.
- **WebSocket auth:** Custom middleware decodes the JWT from a query string (see §3) — functionally correct, verified working, but the token appears in plaintext in the connection URL (and therefore in browser devtools network logs, and potentially proxy/server access logs).
- **Password policy:** Standard Django validators (min length 8, common-password check, similarity check, not-all-numeric). No custom complexity requirement beyond Django defaults — acceptable baseline.
- **Role verification is not actually enforced anywhere yet:** `cnic_verified` and `pvmc_verified` fields exist and default to `False`, but no code path currently sets them to `True` other than manual admin edits. There is no admin UI, endpoint, or workflow for an admin to review a `cnic_document`/`pvmc_document` upload and approve it. The fields are structurally correct but functionally inert.

---

## 6. Existing APIs

| Endpoint | Method | Auth | Purpose |
|---|---|---|---|
| `/api/auth/register/` | POST | Public | Create account (role-aware) |
| `/api/auth/login/` | POST | Public | Obtain JWT pair |
| `/api/auth/login/refresh/` | POST | Public | Refresh access token (see §5 bug) |
| `/api/auth/profile/` | GET/PATCH | Authenticated | View/edit own profile |
| `/api/listings/` | GET | Public | Browse active listings (search/filter/order) |
| `/api/listings/` | POST | Authenticated | Create a listing |
| `/api/listings/<id>/` | GET/PUT/PATCH/DELETE | Mixed (see §12) | Listing detail / edit / delete |
| `/api/listings/<id>/bids/` | GET/POST | Authenticated | Bid history / place bid |
| `/api/notifications/` | GET | Authenticated | List own notifications |
| `/api/notifications/<id>/read/` | POST | Authenticated | Mark notification read |
| `ws://.../ws/auction/<id>/` | WS | JWT via query param | Live bid broadcast |
| `ws://.../ws/notifications/` | WS | JWT via query param | Live notification push (unused by frontend, see §2) |

No API versioning (`/api/v1/...`) — fine for pre-launch, but retrofitting versioning after external clients exist is painful; worth adopting now while it's free.

No OpenAPI/Swagger schema generation configured (no `drf-spectacular` or similar) — there is no machine-readable API contract, which will slow down frontend/backend coordination as the team grows past 3 people.

---

## 7. Components (Frontend)

Only one shared component currently exists: `Header.jsx`. Every page (`Login`, `Register`, `CreateListing`, `ListingDetail`) re-implements its own:
- Text input styling (`inputClass` string, duplicated verbatim in `CreateListing.jsx` and inlined differently in `Login.jsx`/`Register.jsx`)
- Form error display (`<p className="text-clay text-sm">{error}</p>` pattern repeated 4 times)
- Submit button styling (repeated 4 times with identical Tailwind classes)

There is no `<Button>`, `<Input>`, `<Card>`, or `<FormError>` primitive. This is the single biggest frontend maintainability gap — see §10 and §18.

---

## 8. Pages

| Page | Route | State |
|---|---|---|
| `Home` | `/` | Functional. Fetches and lists active listings. |
| `Login` | `/login` | Functional. |
| `Register` | `/register` | Functional, role-conditional fields. |
| `CreateListing` | `/listings/new` | Functional, but no client-side redirect for logged-out users (see §2). |
| `ListingDetail` | `/listings/:id` | Functional, live bidding works. "Buy Now" button for fixed-price listings is **non-functional** — it renders but has no `onClick` handler (dead UI, see §17). |

No 404 page. No account/dashboard page for buyers/sellers/vets despite the scope document specifying per-role dashboards. No listing edit/delete UI (API supports it via `ListingDetailView`, frontend never calls PUT/PATCH/DELETE). No search/filter UI on the frontend despite the backend fully supporting it (`DjangoFilterBackend`, `SearchFilter`, `OrderingFilter` all configured and unused by the client).

---

## 9. AI Modules

**None are implemented yet.** This is expected per the project roadmap (Phase 2), but worth stating precisely for this audit: `Listing.health_status`, `Listing.health_confidence_score`, `Listing.predicted_price_min/max` are schema-ready columns with no code path that ever writes to them. No `requirements.txt` entries for `scikit-learn`, `google-cloud-vision`, or `google-generativeai` yet (correct — not needed until Phase 2 starts).

---

## 10. Reusable Code

**Backend** has a reasonable amount of reuse: `notifications/services.py`'s `notify()` helper is used consistently from both the bid view and the auction-closing command — this is a good pattern to keep extending.

**Frontend has almost no reuse.** As noted in §7, four separate forms duplicate identical input/button/error styling. The `Object.values(data).flat().join(" ")` error-parsing pattern from axios error responses is copy-pasted verbatim in `Login.jsx`, `Register.jsx`, `CreateListing.jsx`, and `ListingDetail.jsx` — this should be a single `parseApiError(err)` utility.

---

## 11. Code Quality

- **Backend code is consistent and idiomatic** — consistent naming, docstrings on non-obvious logic (e.g., the outbid-notification comment in `bidding/views.py`), sensible use of DRF generics rather than hand-rolled views.
- **No linting/formatting configuration** for Python — no `ruff`, `black`, `flake8`, or `pyproject.toml` present. Code style has been consistent so far by discipline, not by tooling, which won't hold as more contributors touch the codebase.
- **Frontend has `oxlint` configured** (`package.json` `lint` script) but there's no evidence it's run in CI (there is no CI configured at all — see §14) or a pre-commit hook enforcing it.
- **No type checking** on either side — no `mypy`/Pydantic-based validation beyond DRF serializers on the backend, no TypeScript on the frontend. For a startup planning to scale a 3-person team, introducing TypeScript now (before the component count grows) would pay for itself quickly.

---

## 12. Security Issues

Ranked by severity:

1. **Critical — Identity documents are publicly readable.** `cnic_document` and `pvmc_document` (CNIC scans, PVMC licenses) are stored in `MEDIA_ROOT` and served via the unauthenticated `static(settings.MEDIA_URL, ...)` route in `config/urls.py`. Anyone with (or able to guess/enumerate) the file path can view another user's national ID document. There is currently no ownership check on media file access at all. This must be fixed before any real user uploads a real CNIC.
2. **High — `ListingDetailView` exposes non-active listings to anyone.** Its queryset is `Listing.objects.all()` with no status filter, and its only permission class is `IsSellerOrReadOnly`, whose `has_permission` (unset, defaults to `True`) allows anonymous `GET` on **any** listing regardless of status — including `PENDING_REVIEW`, `REJECTED`, or `DRAFT` listings that haven't been approved for public visibility. An attacker (or a curious user) can enumerate listing UUIDs from the admin or from a bid notification's `related_listing_id` and view unapproved/rejected content.
3. **Medium — Token refresh is misconfigured** (see §5) — blacklist app missing despite being enabled in settings.
4. **Medium — No rate limiting anywhere.** `REST_FRAMEWORK` settings have no `DEFAULT_THROTTLE_CLASSES`. The login, register, and bid-placement endpoints are all unthrottled — trivially brute-forceable and open to bid-spam.
5. **Low-Medium — WebSocket JWT passed as a URL query parameter** (see §5) — appears in logs/devtools.
6. **Low — No file-type/size validation beyond Django's default `ImageField` validation** on listing images or verification documents — no explicit max upload size configured, so a user could upload a very large file bound only by server/proxy defaults (none configured here).
7. **Informational — `DEBUG` defaults to `False`** in code (`config("DEBUG", default=False, ...)`), which is the correct secure default; but the fact that the reporter's local environment is currently serving broken static files strongly suggests `DEBUG` is evaluating `False` in their running container despite `.env.example` specifying `True` — worth a full audit of `.env` loading in Docker before relying on `DEBUG`-gated logic for anything security-relevant (see open issue below).

---

## 13. Performance Issues

- **N+1 query risk in `ListingListSerializer.get_primary_image`** — calls `obj.images.filter(is_primary=True).first() or obj.images.first()` per listing in the list view. Even though `prefetch_related("images")` is applied at the queryset level, this method still issues a **filtered** query per object rather than iterating the prefetched Python list, which defeats the prefetch and results in one extra query per listing on every homepage load.
- **Auction-closing scheduler polls every 30 seconds regardless of load** — fine at low volume, but the underlying query (`Listing.objects.filter(status=ACTIVE, auction_deadline__lte=now)`) has no supporting composite index (see §4), so this cost grows linearly and untracked as listings scale.
- **No caching layer** — Redis is already a running dependency (used for the channel layer) but is not used for query caching, session caching, or rate-limit counters. Low-hanging fruit once traffic exists.
- **Frontend re-fetches the full listing + full bid list on every WebSocket message indirectly** — actually no, this is handled correctly via incremental state updates (`setBids((prev) => [...])`), which is good practice and avoids unnecessary refetches. Noted as a positive, not an issue.

---

## 14. Scalability Issues

- **Auction-closing via a `while True` loop in a single container is a single point of failure and cannot be horizontally scaled** without introducing duplicate processing (see §3). Needs to become Celery Beat + Celery worker (or a managed cron) before running more than one instance.
- **Media files stored on local container disk** (`MEDIA_ROOT`), not object storage (S3/GCS/Azure Blob). This means uploaded images and documents do not survive container recreation/redeployment and cannot be shared across horizontally scaled backend replicas. This is flagged in the project's own README as a known gap — correctly identified already, just not yet actioned.
- **No CI/CD pipeline** exists (no `.github/workflows`, no equivalent) — every deploy today would be manual.
- **Single Postgres instance, no read replicas or connection pooling (e.g., pgbouncer)** — acceptable at MVP scale, worth flagging as the first infra addition once real traffic arrives.
- **WebSocket channel layer uses a single Redis instance with no clustering/HA configuration** — acceptable for MVP, would need Redis Sentinel/Cluster for production HA.

---

## 15. Missing Features Compared to a Production SaaS Application

- No email verification on registration (any email string is accepted).
- No password-reset flow.
- No admin-facing UI beyond raw Django admin (no custom dashboard, despite being module 6.13 in the original scope doc).
- No audit logging (who approved which listing, who changed a user's verification status, etc.).
- No pagination UI on the frontend (backend paginates at 20/page; frontend fetches page 1 only and never exposes "next page").
- No file upload progress/validation feedback beyond a generic error string.
- No environment-specific settings split (`settings/base.py`, `settings/production.py`, etc.) — a single `settings.py` toggling on `DEBUG` is workable short-term but brittle long-term.
- No health-check endpoint (`/healthz`) for container orchestration/load balancer probes.
- No structured logging or error tracking (Sentry or equivalent) configured anywhere.
- No terms-of-service/privacy-policy acceptance flow — relevant given CNIC/identity document collection.

---

## 16. Technical Debt

- All four `tests.py` files are unedited Django stubs (`# Create your tests here.`) — **0% automated test coverage**, backend or frontend. Given the amount of business logic already encoded in bid-validation and auction-closing, this is the most urgent process debt: it's currently only possible to catch regressions (like the two bugs already hit this week) via manual testing.
- The "admin approval" workflow for listings is currently a bulk Django-admin action rather than a real feature. Sufficient for testing, explicitly called out in the README as temporary, but will need to become a real reviewed feature.
- Static-file serving for the admin is DEBUG-gated and fragile (see §12 item 7) — a `whitenoise`-based unconditional static serving setup would be more robust for both dev and prod than the current `if settings.DEBUG` branch.

---

## 17. Dead Code

- **`ListingDetail.jsx`: the "Buy Now" button has no click handler** — purely decorative, does nothing when clicked. Not yet wired to any purchase flow (expected, since Phase 3/payments hasn't started — but it currently misleads a user into thinking a purchase happened).
- **`frontend/src/assets/hero.png`, `react.svg`, `vite.svg`** — Vite template default assets, never imported or referenced anywhere in the codebase.
- **`ws://.../ws/notifications/` consumer** (`notifications/consumers.py`) is fully implemented and routed but **never connected to from the frontend** — dead on the client side, live but unused on the server side.
- **`frontend/README.md`** — the default Vite-generated README, superseded by the root `README.md`, never updated or removed.

---

## 18. Duplicate Code

- Input/button/error-message styling duplicated across `Login.jsx`, `Register.jsx`, `CreateListing.jsx` (see §7, §10) — same Tailwind class strings retyped rather than extracted.
- The axios error-parsing one-liner (`Object.values(data).flat().join(" ")`) is copy-pasted in four separate files.
- `ANIMAL_TYPES` (list of animal type strings) is hardcoded in `CreateListing.jsx` and duplicated conceptually in `listings/models.py`'s `Listing.AnimalType` choices — no shared source of truth; if a new animal type is added to the backend, the frontend dropdown silently goes stale until manually updated.

---

## 19. Recommended Folder Structure

The current structure is sound and doesn't need a large-scale reorganization. Targeted additions:

```
farmora/
├── backend/
│   ├── config/
│   │   └── settings/              # split into base.py / dev.py / production.py
│   ├── core/                       # NEW: shared utilities (permissions, pagination, exceptions)
│   ├── users/ listings/ bidding/ notifications/
│   └── tests/                      # NEW, or per-app tests/ package instead of tests.py stub
├── frontend/
│   └── src/
│       ├── components/
│       │   └── ui/                 # NEW: Button, Input, FormError, Card primitives
│       ├── hooks/                  # NEW: separate from api/, e.g. useAuctionSocket, useNotifications
│       ├── utils/                  # NEW: parseApiError, formatCurrency, etc.
│       └── pages/
│           └── dashboard/          # NEW: role-specific dashboards (buyer/seller/vet)
├── .github/workflows/              # NEW: CI (lint, test, build) — currently absent
└── docs/                            # currently empty — populate with API contract, ADRs, or remove
```

---

## 20. Priority List of Improvements

**P0 — Before any real user data is collected:**
1. Lock down media file access — CNIC/PVMC documents must not be publicly readable (§12.1).
2. Fix `ListingDetailView` to hide non-active listings from unauthorized users (§12.2).
3. Fix the JWT blacklist app misconfiguration (§5, §12.3).
4. Add rate limiting to auth and bid endpoints (§12.4).

**P1 — Before onboarding real sellers/buyers beyond the founding team:**
5. Add automated tests for bid validation and auction closing — this logic already has real money implications (§16).
6. Replace the `while True` auction scheduler with Celery Beat, or document and accept the single-instance limitation explicitly (§3, §14).
7. Move media storage to S3-compatible object storage (§14) — already flagged in your own README.
8. Build the missing admin/verification workflow for CNIC/PVMC approval (§5) — fields exist but nothing sets them.

**P2 — Before scaling the team past 3 developers:**
9. Extract shared frontend UI primitives to kill the duplication in §7/§10/§18.
10. Add CI (lint + test on every push) — currently nonexistent.
11. Add API schema generation (drf-spectacular) so frontend/backend can work from a shared contract.
12. Split `settings.py` into environment-specific files.

**P3 — Quality-of-life, not blocking:**
13. Remove dead Vite template assets and unused `frontend/README.md`.
14. Wire up the already-built (but unused) notifications WebSocket to an actual UI.
15. Add a health-check endpoint and basic structured logging/error tracking.
