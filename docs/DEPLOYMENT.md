# Deploying Farmora

This guide takes Farmora from this repository to a live HTTPS site on one
Linux server. Everything runs in Docker; one command starts it.

```
Internet ─▶ caddy (HTTPS on :80/:443, automatic Let's Encrypt)
              └─▶ frontend (Nginx: the React app + routing)
                    ├─▶ backend (Django + Daphne: API, WebSockets, admin)
                    └─▶ /media (uploaded photos, from a shared volume)
backend, worker (Celery), beat (scheduler) ─▶ db (PostgreSQL), redis
backup ─▶ daily database dump
```

## 1. What you need

| Item | Notes |
|---|---|
| A Linux server | Ubuntu 22.04/24.04, **4 GB RAM minimum** (the disease-detection model loads PyTorch), 2 vCPU, 40 GB disk. E.g. AWS EC2 `t3.medium`, DigitalOcean 4 GB droplet, Hetzner CX32. |
| A domain | Point an **A record** for `yourdomain.com` (and `www`) at the server's IP. |
| SMTP email | Required — verification codes and password resets go by email. Amazon SES, Brevo, Mailgun, Zoho, etc. |
| JazzCash merchant account | Required — the app refuses to start in production with mock payments. Sandbox credentials work for a soft launch. |
| Open ports | 80 and 443 (TCP), 443 (UDP). Nothing else needs to be public. |

Optional: a Sentry account (error alerts), an S3/Cloudflare R2 bucket (uploads),
Google OAuth client (Google sign-in), Gemini key (chatbot).

## 2. Install Docker on the server

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # then log out and back in
```

## 3. Get the code and configure

```bash
git clone <your-repo-url> farmora && cd farmora
cp .env.production.example .env.production
nano .env.production
```

Fill in at least:

- `DOMAIN`, `ACME_EMAIL`, `ALLOWED_HOSTS`, `FRONTEND_URL`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS`
- `SECRET_KEY` — generate one: `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
- `DB_PASSWORD` — a long random password
- the `EMAIL_*` block
- the `JAZZCASH_*` block

Copy the ML model files if they aren't in your git repo (they're large):
`backend/disease_detection/model_data/`, `backend/pricing/model_data/`,
`backend/fraud_detection/model_data/`.

## 4. Start it

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

The first build takes 5–10 minutes. Then:

```bash
# Watch it come up (Ctrl+C to stop watching)
docker compose -f docker-compose.prod.yml logs -f backend caddy

# Create your admin account
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

Open `https://yourdomain.com` — Caddy fetches the HTTPS certificate on the
first request (give it a minute). Admin logins need the 6-digit code that's
emailed to the admin account.

**Tip:** save typing with an alias:
`alias fp='docker compose -f docker-compose.prod.yml --env-file .env.production'`
then `fp ps`, `fp logs -f backend`, etc.

## 5. Checks after going live

- `https://yourdomain.com/api/health/` returns `{"status": "ok", ...}`
- Register a new account → the code arrives by email
- Upload a listing photo → it shows on the listing page
- Place a test bid in two browsers → it appears live in both (WebSockets)
- `fp logs beat` shows the periodic jobs firing
- `fp logs backup` shows `backup written`
- Point an uptime monitor (UptimeRobot, Better Stack — both free) at `/api/health/`

## 6. Updating

```bash
git pull
fp up -d --build
```

Migrations run automatically when the backend restarts.

## 7. Backups

- **Database:** the `backup` service writes a compressed dump every 24 hours
  into the `backups` volume and keeps 14 days (`BACKUP_KEEP_DAYS`).
  **Copy them off the server** — e.g. a nightly `rclone copy` of
  `/var/lib/docker/volumes/farmora_backups/_data` to S3/R2/Google Drive. A
  backup on the same disk doesn't survive losing the disk.
- **Uploads:** in the `media` and `private_media` volumes (unless you use S3,
  which has its own durability). Back these up the same way.
- **Restore** a database dump:
  ```bash
  fp exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"' < <(gunzip -c farmora-YYYYMMDD-HHMMSS.sql.gz)
  ```
  Test a restore once before you need it.

## 8. Optional upgrades

**Uploads on S3 / Cloudflare R2.** Fill in the `AWS_*` block in
`.env.production`. Public photos go under `media/` (set a CDN domain in
`AWS_S3_CUSTOM_DOMAIN`), private files (CNIC, prescriptions, chat photos)
under `private/` with no public access. Move existing files across with
`aws s3 sync` before switching. Needed before running more than one server.

**Error alerts.** Create a free project at sentry.io, paste the DSN into
`SENTRY_DSN`, restart. Crashes arrive with their stack trace; personal data
isn't sent.

**API docs.** `https://yourdomain.com/api/docs/` — log in to Django admin
first (staff only in production).

**Own video server.** Calls use the free public Jitsi server, which asks the
first participant to sign in and can't be embedded in the page. A self-hosted
Jitsi (or a paid Jitsi-as-a-Service account) removes both: set `JITSI_DOMAIN`.

## 9. Scaling later

The stack runs comfortably on one server for the first thousands of users.
When it doesn't:

1. Move uploads to S3/R2 (step 8) and PostgreSQL to a managed database
   (RDS, DigitalOcean Managed DB) — set `DB_HOST` accordingly.
2. Add a second server running `backend` + `worker` behind a load balancer;
   keep exactly **one** `beat`.
3. Run `python manage.py migrate` as a separate release step instead of on
   backend start.

## Troubleshooting

| Symptom | Look at |
|---|---|
| Site doesn't load / certificate error | `fp logs caddy` — DNS must point at the server and ports 80/443 be open |
| `502 Bad Gateway` | `fp ps` — is `backend` healthy? `fp logs backend` |
| Backend exits with `PAYMENT_PROVIDER is MOCK` | Set `PAYMENT_PROVIDER=JAZZCASH` and its credentials |
| No emails arrive | `fp logs worker` — SMTP errors are logged and retried 5 times |
| Auctions don't close | `fp logs beat` and `fp logs worker` |
| Photos 404 | `fp exec frontend ls /srv/media` — or check the S3 settings |
