# Voxline

Voxline is a virtual phone number platform. Customers browse numbers by country, pay from a prepaid wallet funded through Paystack, follow each order on a Progress page and manage their numbers under My Numbers. Administrators manage inventory, countries, orders, transactions and users from a separate dashboard.

```
voxline/
├── backend/     FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL
├── frontend/    Next.js 15 (App Router) · React 19 · Tailwind CSS 4 · TypeScript
└── docs/API.md  REST API reference (interactive docs at /api/docs)
```

## Architecture

```
Browser ──► Next.js (port 3000) ──/api/* rewrite──► FastAPI (port 8000) ──► PostgreSQL
                                                         │
                                                         ├──► Paystack API (server-side only)
                                                         └──► Telecom provider adapter (future)
```

- The browser only ever talks to the Next.js origin. Next.js proxies `/api/*` to FastAPI, so the session cookie stays first-party and the app needs no CORS setup in production.
- All business rules and authorisation live in the backend. Frontend route guards only improve the experience.

### Backend layout

```
backend/
├── main.py               app factory, middleware, routers, Swagger at /api/docs
├── database.py           engine, session, Base
├── core/                 config (env), security (bcrypt, JWT), deps (auth/RBAC)
├── middleware/           CSRF guard, auth rate limiting, security headers
├── models/               User, Wallet, WalletTransaction, Transaction, Country, PhoneNumber,
│                         Order, OrderEvent, Notification, InboundMessage, CallRecord
├── schemas/              Pydantic request/response models
├── routes/               auth, account, numbers, orders (progress), my_numbers, wallet,
│                         payments, telecom, admin
├── services/
│   ├── wallet_service.py         locked, idempotent ledger credits/debits
│   ├── order_service.py          order state machine, refunds, reservation expiry
│   ├── paystack_service.py       initialise / verify / webhook signature / idempotent crediting
│   ├── inventory_service.py      catalogue queries, provider sync
│   ├── provisioning_service.py   number purchasing / activation / release
│   ├── messaging_service.py      SMS reception
│   ├── voice_service.py          calls
│   └── providers/                TelecomProvider interface, NullProvider, registry
├── alembic/              migrations
├── scripts/              seed, create_admin, maintenance (cron)
└── tests/                API tests (Paystack mocked)
```

## Requirements

- Python 3.11+ (tested on 3.13)
- Node.js 20+
- PostgreSQL 14+ (tested on 17)

## Local development

### 1. Database

```bash
sudo -u postgres psql -c "CREATE USER voxline WITH PASSWORD 'voxline';"
sudo -u postgres psql -c "CREATE DATABASE voxline OWNER voxline;"
```

### 2. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then edit SECRET_KEY, DATABASE_URL, etc.

alembic upgrade head            # create the schema
python -m scripts.seed          # countries + seeded development inventory
python -m scripts.create_admin you@yourdomain.com "Your Name"   # prompts for a password

uvicorn main:app --reload --port 8000
```

API docs: http://localhost:8000/api/docs

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local      # BACKEND_URL=http://127.0.0.1:8000
npm run dev                     # http://localhost:3000
```

Sign in with the admin account you created. The Admin link appears in the header.

## Environment variables

**backend/.env** (see `backend/.env.example`)

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development` or `production`. In production the app refuses to start without a real `SECRET_KEY`. |
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/db` |
| `SECRET_KEY` | Key used to sign JWTs. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Session lifetime. Default is 7 days. |
| `COOKIE_SECURE` | Must be `true` in production (HTTPS). |
| `COOKIE_DOMAIN` | Usually left empty. |
| `FRONTEND_URL` | Public site URL. Used to build the Paystack callback URL (`/wallet/callback`). |
| `CORS_ORIGINS` | Comma-separated list. Only matters if clients call the API directly. |
| `PUBLIC_API_URL` | Public base URL that reaches `/api`, used for telecom webhooks. Defaults to `FRONTEND_URL`. |
| `CURRENCY` | Currency for prices and wallets, e.g. `KES`, `NGN`, `GHS`, `ZAR` or `USD`. Your Paystack account must support it. |
| `PAYSTACK_SECRET_KEY` | `sk_test_…` or `sk_live_…`. **If empty, deposits are disabled and users see a clear notice.** |
| `PAYSTACK_PUBLIC_KEY` | Optional. Exposed through `/api/payments/config`. |
| `MIN_DEPOSIT` / `MAX_DEPOSIT` | Deposit limits in major units. |
| `ORDER_RESERVATION_MINUTES` | How long an unpaid order holds a number. |
| `TELECOM_PROVIDER` | Stays `none` until a provider adapter is implemented. |

**frontend/.env.local**

| Variable | Purpose |
|---|---|
| `BACKEND_URL` | Where Next.js proxies `/api/*`. This is server-side only. It is read when `next build` runs, so set it before building. |

## Database migrations

```bash
cd backend
alembic upgrade head                               # apply all migrations
alembic revision --autogenerate -m "describe it"   # after changing models/
alembic downgrade -1                               # roll back one step
alembic history                                    # list revisions
```

Always review autogenerated migrations before committing them.

## Seeded inventory

`python -m scripts.seed` adds 12 countries and 19 sample numbers. Seeded numbers are marked `is_seeded=true` and `provider="seed"`, carry an internal note, and show a **Seeded** badge in the admin numbers table. **They are not real lines.** Before launch:

```bash
python -m scripts.seed --purge   # deletes seeded numbers that have no orders
```

Then add real numbers in **Admin → Numbers**.

## Paystack setup

1. Put `PAYSTACK_SECRET_KEY` (and optionally `PAYSTACK_PUBLIC_KEY`) in `backend/.env`, then restart the API.
2. In the Paystack dashboard, go to **Settings → API Keys & Webhooks** and:
   - set the **Callback URL** to `https://your-domain/wallet/callback` (the backend also sends this on each transaction);
   - set the **Webhook URL** to `https://your-domain/api/payments/paystack/webhook`.
3. Test with Paystack test cards while using `sk_test_…` keys.

The payment flow:
- `POST /api/payments/paystack/initialize` creates a `pending` transaction and redirects the user to Paystack.
- Paystack redirects back to `/wallet/callback?reference=…`. The page asks the backend to **verify with Paystack server-to-server**.
- The webhook (`charge.success`) is checked against its HMAC signature and then re-verified with Paystack's API.
- The wallet is credited exactly once (row lock, `processed_at`, and a unique ledger reference `DEP-<ref>`). Amount and currency must match.

## Order fulfilment (manual mode)

With no telecom provider connected, admins fulfil orders by hand:

1. A customer pays and the order becomes **Payment confirmed**.
2. In **Admin → Orders → Manage**, move it to **Processing** while you arrange the line.
3. Move it to **Active**. The number is assigned to the customer and its expiry date is set.
4. If the order can't be fulfilled, mark it **Failed** or **Cancelled**. The customer is refunded automatically.

Numbers stay **Not connected** and SMS/calls stay disabled in the UI until a provider confirms the connection.

## Connecting a telecom provider later

1. Create `backend/services/providers/<name>.py` that implements `TelecomProvider` (`services/providers/base.py`): search, availability, acquire, activate, renew, release, fetch messages, and parsing/verifying the SMS and voice webhooks.
2. Register it in `services/providers/registry.py` and set `TELECOM_PROVIDER=<name>` plus its credentials.
3. Point the provider's webhooks at `/api/telecom/sms` and `/api/telecom/voice`.

The existing tables (`phone_numbers.provider*`, `inbound_messages`, `call_records`) and services (`inventory_service.sync_from_provider`, `provisioning_service`, `messaging_service`, `voice_service`) already route through the adapter. No other part of the app needs rewriting.

## Housekeeping

Unpaid reservations and ended number terms are also checked lazily whenever relevant pages load. In production, run this on a schedule as well:

```cron
*/5 * * * * cd /srv/voxline/backend && .venv/bin/python -m scripts.maintenance
```

## Tests

```bash
sudo -u postgres psql -c "CREATE DATABASE voxline_test OWNER voxline;"
cd backend && pytest -q
```

The 19 tests cover auth, CSRF, token invalidation, catalogue filters, Paystack (not configured, idempotent verify, amount mismatch, webhook signature and replay, ownership), the full order lifecycle with refunds, access isolation between users, and admin RBAC.

```bash
cd frontend && npm run typecheck && npm run build
```

## Production

**Backend**

```bash
cd backend
ENVIRONMENT=production alembic upgrade head
uvicorn main:app --host 127.0.0.1 --port 8000 --workers 4 --proxy-headers
```

Run it under systemd or another process manager. Set `COOKIE_SECURE=true` and a strong `SECRET_KEY`.

**Frontend**

```bash
cd frontend
BACKEND_URL=http://127.0.0.1:8000 npm run build
npm run start            # binds 0.0.0.0:3000
```

**Reverse proxy (nginx example)**

```nginx
server {
    server_name voxline.example.com;
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Terminate TLS at nginx (for example with certbot). Next.js forwards `/api/*` to FastAPI, which includes the Paystack webhook.

**Before launch:** purge the seeded inventory, set live Paystack keys and the webhook URL, schedule the maintenance cron, review the Terms and Privacy pages with counsel, and change the support email on `/support`.

## Security summary

- bcrypt password hashing (cost 12). Login timing is equalised so it doesn't reveal which emails exist.
- JWTs in httpOnly SameSite=Lax cookies, plus a CSRF header requirement. Bearer tokens are supported for API clients.
- Each token carries a version that is bumped on password change, "sign out everywhere" and suspension.
- Role-based access: every `/api/admin/*` route depends on `require_admin`, and user queries are always scoped to the current user.
- Money changes use row locks, an immutable ledger with unique references, and a CHECK constraint that keeps balances non-negative.
- Rate limiting on login and registration. Security headers (`nosniff`, `X-Frame-Options`, `Referrer-Policy`).
