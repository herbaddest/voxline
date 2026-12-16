# Voxline

Voxline is a marketplace for three kinds of digital services: **virtual phone numbers**, **proxies** and **RDP (remote desktop) servers**. Customers browse each catalogue by country, pay with M-Pesa (through Palpluss) — either into one prepaid credit wallet or directly for a single order — follow every order on the Progress page and manage what they've bought under My Services. Administrators manage the catalogues, prices, stock, orders, deliveries, transactions and users from a separate dashboard.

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
                                                         ├──► Palpluss API: M-Pesa STK push (server-side only)
                                                         ├──► Telecom provider adapter (future)
                                                         └──► Proxy / RDP provider adapters (future; manual today)
```

- The browser only ever talks to the Next.js origin. Next.js proxies `/api/*` to FastAPI, so the session cookie stays first-party and the app needs no CORS setup in production.
- All business rules and authorisation live in the backend. Frontend route guards only improve the experience.

### Service categories

Each category is a self-contained module with its own models and services. Auth, wallets, payments, notifications and the order engine are shared.

| Category | Catalogue model | Service instance | Handler |
|---|---|---|---|
| Numbers | `NumberService` + `NumberServicePrice` (what numbers are sold for, priced per country) and `PhoneNumber` (one row per line, no price) | the `PhoneNumber`, assigned to the user for one activation or a rental | `services/numbers/handler.py` |
| Proxies | `ProxyProduct` (stock-tracked listing) | `ProxyOrder` (spec snapshot + encrypted credentials) | `services/proxies/handler.py` |
| RDPs | `RDPPlan` (stock-tracked listing) | `RDPOrder` (spec snapshot + encrypted credentials) | `services/rdps/handler.py` |

Every purchase is a row in the shared `orders` table (`service_type` = `number` / `proxy` / `rdp`), so wallet debits, refunds, the status timeline and notifications work the same way for all three. The order engine (`services/orders/service.py`) calls the category's `ServiceHandler` for anything category-specific: reserving an item, delivering it, releasing it, and ending its term. Adding a fourth category means writing a model, a handler and routes. The order engine itself doesn't change.

### Backend layout

```
backend/
├── main.py               app factory, middleware, routers, Swagger at /api/docs
├── database.py           engine, session, Base
├── core/                 config (env), security (bcrypt, JWT), deps (auth/RBAC)
├── middleware/           CSRF guard, auth rate limiting, security headers
├── models/               User, Wallet, WalletTransaction, Transaction, Country, PhoneNumber,
│                         Order, OrderEvent, Notification, InboundMessage, CallRecord,
│                         ProxyProduct, ProxyOrder, RDPPlan, RDPOrder
├── schemas/              Pydantic request/response models
├── routes/               auth, account, numbers, catalog (proxies + RDPs), orders (progress),
│                         my_numbers, my_services (proxies + RDPs, credentials), wallet,
│                         payments, telecom, admin, admin_services
├── services/
│   ├── wallet_service.py         locked, idempotent ledger credits/debits
│   ├── palpluss_service.py       M-Pesa STK push, status checks, signed callbacks, idempotent crediting
│   ├── notification_service.py   in-app notifications
│   ├── credentials.py            Fernet encryption for proxy / RDP access details
│   ├── orders/                   shared order engine
│   │   ├── service.py            state machine, wallet payment, refunds, expiry (all categories)
│   │   ├── base.py               ServiceHandler contract
│   │   ├── stocked.py            shared logic for stock-tracked products (proxies, RDPs)
│   │   └── registry.py           service_type → handler
│   ├── numbers/                  handler, inventory, provisioning, messaging, voice,
│   │                             providers/ (TelecomProvider interface, NullProvider)
│   ├── proxies/                  handler, catalog, provider (ProxyProvider, manual)
│   └── rdps/                     handler, catalog, provider (RDPProvider, manual)
├── alembic/              migrations
├── scripts/              seed, create_admin, maintenance (cron)
└── tests/                API tests (Palpluss mocked; no real payments)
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

There are two files because the frontend and backend run as separate programs:

- **`backend/.env`** holds every secret: the database, signing keys, the Palpluss API key and webhook secret, and the starting exchange rate. Never commit it.
- **`frontend/.env.local`** is optional and holds only `BACKEND_URL`, which already defaults to `http://127.0.0.1:8000`. The browser never sees any secrets.

**backend/.env** (see `backend/.env.example`)

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development` or `production`. In production the app refuses to start without a real `SECRET_KEY`. |
| `DATABASE_URL` | `postgresql+psycopg://user:pass@host:5432/db` |
| `SECRET_KEY` | Key used to sign JWTs. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Session lifetime. Default is 7 days. |
| `COOKIE_SECURE` | Must be `true` in production (HTTPS). |
| `COOKIE_DOMAIN` | Usually left empty. |
| `FRONTEND_URL` | Public site URL (links in e-mails, CORS, and the default base for the Palpluss callback URL). |
| `CORS_ORIGINS` | Comma-separated list. Only matters if clients call the API directly. |
| `PUBLIC_API_URL` | Public base URL that reaches `/api`, used for telecom webhooks. Defaults to `FRONTEND_URL`. |
| `CURRENCY` | Legacy setting from v1–v6 KES wallets; M-Pesa always charges KES. |
| `PALPLUSS_API_KEY` | `pp_live_…` (or `pp_test_…` for test mode). **If empty, M-Pesa payments are off and customers see a clear notice.** Server-side only. |
| `PALPLUSS_CHANNEL_ID` | Your M-Pesa payment channel (Palpluss console → Payment Channels). Needed with a live key unless the channel is set as default. |
| `PALPLUSS_WEBHOOK_SECRET` | `whsec_…` signing secret for your callback domain (Palpluss console → Webhook signing). With it, unsigned or forged callbacks are refused. |
| `PALPLUSS_CALLBACK_URL` | Optional. Defaults to `<PUBLIC_API_URL>/api/payments/palpluss/webhook`. Must be public HTTPS. |
| `PALPLUSS_BASE_URL` | Default `https://api.palpluss.com/v1` (the same for live and test keys). |
| `PALPLUSS_ALLOW_TEST_MODE` | `false` (default): with `ENVIRONMENT=production`, a simulated (test-mode, `livemode: false`) success never adds credits, so no one can get free credits from a test key left in place. |
| `PALPLUSS_MAX_STK_KES` | Largest single M-Pesa payment (default `150000`). The documented minimum, KES 10, is fixed in code. |
| `MIN_DEPOSIT` / `MAX_DEPOSIT` | Unused since v7 (customers buy fixed credit packs). Still accepted so old `.env` files load. |
| `ORDER_RESERVATION_MINUTES` | How long an unpaid order holds a number. |
| `ACTIVATION_WINDOW_MINUTES` | How long an activation holds a number for one code (default 20). With no code by then, the customer is refunded. |
| `MIN_SERVICE_NUMBER_USD` / `MIN_GENERAL_NUMBER_USD` / `MIN_PROXY_USD` | Price floors (defaults `5.00`, `10.00`, `8.00`). `MIN_PROXY_USD` applies to every proxy, IPv4 and IPv6 (the old name `MIN_IPV4_PROXY_USD` is still read). Admin prices below them are rejected. |
| `TELECOM_PROVIDER` | Stays `none` until a provider adapter is implemented. |
| `USD_KES_RATE` | Starting USD→KES rate (default `129.90`). The migration records it as the first rate. After that, manage the rate in **Admin → Pricing**; this variable is only a fallback. |
| `CREDENTIALS_ENCRYPTION_KEY` | Fernet key that encrypts proxy and RDP access details. **Required in production.** Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep it safe: if you lose it, the stored credentials can't be read. In development, a key is derived from `SECRET_KEY` if this is empty. |
| `PROXY_PROVIDER` / `RDP_PROVIDER` | `manual` (default): admins enter access details. Change these once an automatic adapter exists. |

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

### Upgrading to v8.1 (M-Pesa through Palpluss)

`alembic upgrade head` (revision `b8e1f4c2d9a6`) adds the M-Pesa columns to `transactions` (phone, provider status and IDs, result code, receipt, amount paid, livemode, last check), unique indexes on the Palpluss transaction ID and the M-Pesa receipt, and the `cancelled` status. Paystack attempts that were still `pending` are closed as `abandoned`, since they can no longer be checked; finished Paystack rows stay as history. Remove `PAYSTACK_*` from your environment and set the `PALPLUSS_*` variables. The old return page `/wallet/callback` permanently redirects to `/wallet/payment`. `alembic downgrade` drops the new columns and turns `cancelled` rows into `failed`.

### Upgrading to v7 (credits and instant numbers)

Migration `c4d81f2a9e55` switches the wallet to **prepaid USD credits** (1 credit = $1):

- creates `credit_packs`; migration `e3b9a7d41c62` then sets the packs on sale to **$5, $10, $15, $20, $25 ("Most popular") and $50**. Packs always start at $5 and go up in $5 steps (the API rejects anything else). Edit them in **Admin → Pricing → Credit packs**;
- adds `fee_amount` and `credit_pack_id` to `transactions`;
- **converts every existing KES wallet balance to credits** at the latest saved USD/KES rate (or `USD_KES_RATE` if none was saved). Each conversion is written to the ledger as `CNV-KES-<wallet>` (KES debit to zero) and `CNV-USD-<wallet>` (credit in USD), so the history explains the change. `alembic downgrade` converts back and removes those rows.

Behaviour changes:

- **Credits only.** Numbers, proxies and RDPs are paid only from credits. Credit packs were bought through Paystack (replaced by M-Pesa/Palpluss in v8.1, which can also pay a single order — see “Payments: M-Pesa through Palpluss”).
- **The top-up fee** (Admin → Pricing) is added to the KES price of a credit pack. Orders have no fee.
- **Instant numbers.** Paying for a number assigns the line and makes the order `active` in the same request; the customer lands on the number with a countdown and waits for the code. No admin step.
- **Customer cancel.** An activation can be cancelled for a full refund until a code arrives (`POST /api/orders/{ref}/cancel`). After a code, or for rentals, it returns 409.

```bash
cd backend && source .venv/bin/activate
git pull
alembic upgrade head
python -m scripts.seed   # renames seeded proxies (no city names) and raises seeded IPv6 proxies to $8
cd ../frontend && npm run build
```

**Catalogue countries (migration `f6a2c8e01b37`).** Kenya, Nigeria, Ghana, South Africa, Uganda, Tanzania and Rwanda are switched off. An inactive country hides its numbers, proxies and RDPs from customers, but past orders and active services stay untouched. The migration also marks the seeded proxies and RDP plans in those countries `inactive`. After it, `python -m scripts.seed` adds Australia and China with UK, Australian and Chinese lines, UK/USA/Australia/China proxies and UK/USA/Australia RDP plans. Seeded proxies get renamed to the full-country style ("USA ISP Static", "UK IPv6 Datacenter"). To bring a country back, switch it on in Admin → Countries. On customer pages a country is always written out (USA, UK, Australia …); the admin console keeps the ISO code.

Tell customers before upgrading that balances will be shown in dollars from now on.

### Upgrading to v6 (number services)

Migration `7b2e4c9d1a03` adds `number_services` and `number_service_prices`, adds `ip_version` to proxy products (existing ones become `ipv4`), and adds the service, mode, delivery and activation-window columns to `orders`. Numbers are now priced per service and country; the old per-line `price`/`currency` columns become nullable and are no longer used. Existing number orders are kept.

```bash
cd backend && source .venv/bin/activate
git pull
alembic upgrade head
python -m scripts.seed         # adds the number services and prices, extra lines and IPv6 proxies; reprices seeded IPv4 proxies to at least $8
cd ../frontend && npm run build
```

Then set real prices in **Admin → Number services** and schedule `scripts.maintenance` (see Housekeeping) so activations without a code are refunded.

### Upgrading an existing v1 install

Migration `12d1bd9c86ec` adds proxies and RDPs. Migration `5c3f8a1d2e47` adds dual-currency pricing: it creates `pricing_rates` (seeded from `USD_KES_RATE`) and backfills existing orders with their KES amount and that rate. It keeps existing number orders: `orders.number_snapshot` is renamed to `item_label`, and `service_type` is backfilled to `number`.

```bash
cd backend && source .venv/bin/activate
git pull                       # or copy the new files over
pip install -r requirements.txt        # adds cryptography
echo "CREDENTIALS_ENCRYPTION_KEY=$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" >> .env
echo "PROXY_PROVIDER=manual" >> .env && echo "RDP_PROVIDER=manual" >> .env
alembic upgrade head
python -m scripts.seed         # optional: adds the seeded proxy products and RDP plans
cd ../frontend && npm install && npm run build
```

## Seeded inventory

`python -m scripts.seed` adds 7 countries (United Kingdom, United States, Canada, Germany, Netherlands, Australia, China), 29 sample number lines, 8 number services with prices (General use and seven apps), 16 proxy products (5 of them IPv6) and 9 RDP plans. Proxy names start with the country written out (USA, UK, Australia, China …). Every seeded row is marked `is_seeded=true`, carries an internal note, and shows a **Seeded** badge in the admin tables. **Seeded numbers are not real lines, and no upstream proxies or servers sit behind the seeded proxy and RDP listings.** Before launch:

```bash
python -m scripts.seed --purge   # deletes seeded numbers, number services, proxy products and RDP plans that have no orders
```

Then add your real inventory in **Admin → Numbers / Number services / Proxies / RDP plans**. Seeded items that already have orders are kept; archive them from the admin pages instead.

## Pages for visitors and customers

- **`/` (landing page):** shown to signed-out visitors. It has a short introduction, the three services with their "from" prices, and how it works. It has no buy buttons. A signed-in customer who opens `/` is sent to `/dashboard`.
- **`/numbers`, `/proxies`, `/rdps`:** public, so anyone can browse items and prices. Numbers are browsed by service: `/numbers` lists General use and the apps, `/numbers/<service>` lists countries with prices and stock, and Select leads to `/checkout/number/<service>?country=XX`. Pressing Select or Buy while signed out opens sign-in, with tabs for "I have an account" and "I'm new here". The page shows the item being bought, and after signing in or creating an account the visitor returns to that item's checkout.
- **`/dashboard`:** shows the customer's credit balance, active services, next expiry, orders in progress, a warning for services expiring within 7 days, recent credit activity, and links to get a new service.
- **`/wallet` (Credits):** the balance in $, the credit packs with the exact KES amount M-Pesa will charge (KES price, top-up fee, rounding to whole shillings, rate), the M-Pesa phone field, credit history and top-ups (with phone and M-Pesa receipt). Checkout links here with `?need=<cents>&return=<checkout>` when the balance is short; the smallest pack that covers the shortfall is pre-selected and the customer returns to the checkout after paying.
- **`/my-services/numbers/<id>`:** for an active activation this is the waiting screen: the number with Copy buttons, a countdown, a status line that refreshes every 5 seconds, the inbox, and **Cancel & refund** while no code has arrived.
- **Navigation:** visitors see Numbers, Proxies and RDPs. Signed-in customers see Dashboard, Numbers, Proxies, RDPs, Progress, My Services, Credits and Account, plus their credit balance in the header.
- **`/admin` (admin console):** separate from the customer site and never linked from it. It has its own header (with email, View site and Sign out), its own navigation and its own sign-in page at **`/admin/login`**. Signed-out visitors to any `/admin/*` page are sent there and returned to that page after signing in. Customer accounts are refused, and the API enforces the admin role on every `/api/admin/*` route. Admin pages are marked `noindex`.

## Pricing and currencies

Every product shows its price in **USD first, with the KES equivalent underneath**. Customers pay for orders with **credits** (1 credit = $1, stored in USD cents). **M-Pesa charges KES**: for a credit pack, or for a single order paid directly at checkout — the KES price at the current rate (the order's frozen KES price) plus the top-up fee, **rounded up to whole shillings** because M-Pesa only takes whole shillings.

- **Original prices are kept.** Each proxy product and RDP plan stores its own `price` and `currency` (`USD` or `KES`). Admins choose the currency when adding or editing an item. Number prices live in the per-service price matrix and are always USD.
- **One conversion service.** `backend/services/pricing.py` does every conversion. The API returns `price_usd` and `price_kes` with each item, so the frontend never converts or stores a rate. Price sorting compares KES values, so USD- and KES-priced items sort together correctly.
- **An admin manages the rate.** **Admin → Pricing** sets the USD/KES rate plus an optional top-up fee (a percentage and/or a fixed KES amount; both default to 0) and the credit packs on sale. Each rate change is a new row in `pricing_rates`, and the page shows the full history with who changed it.
- **Historical prices are frozen.** Each order stores `list_price`, `list_currency`, `price_usd`, `price_kes` (reference), `fx_rate` and `pricing_rate_id`; new orders have `amount = price_usd`, `currency = USD`. Each top-up stores the KES `amount`, `fee_amount`, `fx_rate`, `credit_pack_id` and the credits bought in `amount_usd`. KES-priced items are converted to credits at the rate in force when ordered. Orders placed before v7 (in KES) are refunded in credits at their own stored rate.
- **Checkout** shows the product, the service, the price in credits with the KES reference, the customer's balance and the balance after the order. If the balance is short it offers **Pay by M-Pesa** (exact KES amount), **Top up credits** and **Reserve, pay later**. `GET /api/orders/quote` provides these figures.

Rounding is half-up to the nearest cent: $3.85 at 129.90 is KES 500.12.

## Payments: M-Pesa through Palpluss

Customers pay with **M-Pesa STK push** through [Palpluss](https://docs.palpluss.com): they type their M-Pesa number, get a prompt on the phone and enter their PIN. There is no card or redirect flow. Implementation: `backend/services/palpluss_service.py` and `backend/routes/payments.py`.

### Setup

1. In the Palpluss console: finish KYC, create an **M-Pesa payment channel** (Payment Channels) and copy its ID, create a **live API key**, and top up the **service wallet** (Palpluss takes a small fee per STK push from it, even when the customer cancels).
2. Under **Webhook signing**, add the domain your callback uses (the final host, e.g. `voxline.store` — no redirects) and copy the `whsec_…` secret.
3. Set `PALPLUSS_API_KEY`, `PALPLUSS_CHANNEL_ID` and `PALPLUSS_WEBHOOK_SECRET` (and optionally `PALPLUSS_CALLBACK_URL`), then restart the API. **Admin → Dashboard** shows “M-Pesa (Palpluss): configured”.
4. Schedule the maintenance cron (`/api/internal/cron?key=…`, every 1–2 minutes). It re-checks unfinished payments in case a callback was missed.

Test mode (`pp_test_…`) needs no channel and settles about 5 s after the request: `0700000001` → failed (insufficient funds), `0700000002` → cancelled, `0700000003` → failed, any other number → success with a `TEST…` receipt. In production a test-mode success is recorded as failed and adds no credits, unless `PALPLUSS_ALLOW_TEST_MODE=true`.

### Flows

- **Credit pack:** `POST /api/payments/palpluss/stk/topup {pack_id, phone}`. The pack is priced now (credits × rate + fee, rounded up to whole KES) and stored on the transaction.
- **One order:** `POST /api/payments/palpluss/stk/order {order_reference, phone}` for a `pending`, unpaid order. Amount = the order's frozen KES price + today's fee, rounded up. Checkout reserves the order first (`pay_now: false`), then sends the prompt; Progress offers the same for any pending order. On success the payment is credited (`DEP-<tx>`) and the order paid from it in the same database transaction (`PAY-<order>`, `payment_method = mpesa`). If the order expired or was cancelled meanwhile, the money stays as credits and the customer is notified.
- The browser polls `GET /api/payments/palpluss/transactions/{reference}` (first check at 5 s, then every 4 s, up to 3 minutes). The backend only asks Palpluss again if the last check is ≥ 8 s old, so many tabs can't use up the 60 requests/minute key limit.
- Palpluss posts the final status to `/api/payments/palpluss/webhook`. The signature (Standard Webhooks: HMAC-SHA256 over `id.timestamp.body`, ±5 minutes) is checked, and the result is **re-fetched from `GET /transactions/{id}`** before anything is credited. Duplicates are expected and harmless.

### Rules that keep money correct

- **Credited only after verification**, and only for `SUCCESS` with the exact KES amount, currency `KES`, type `STK` and result code 0 — and, in production, `livemode: true`. Anything else is marked failed with the reason (“Payment didn't match…”) for an admin, and nothing is credited. A reused M-Pesa receipt is refused too.
- **Exactly once:** the transaction row is locked (`SELECT … FOR UPDATE`), `processed_at` is set once, the ledger reference `DEP-<ref>` and order `PAY-<ref>` are unique, and the Palpluss transaction ID and M-Pesa receipt each have a unique index. Tests run 8 parallel polls + callbacks against one payment.
- **Never auto-retried:** a failed or rate-limited STK request is shown to the customer (“wait N seconds”), never re-sent by the server. A second prompt for the same item within 20 s is refused.
- `FAILED`, `CANCELLED`, `REVERSED` and `EXPIRED` close the attempt without credit (`failed` / `cancelled` / `abandoned`). Attempts with no answer after 15 minutes are checked one last time and then closed.
- Limits: minimum KES 10, maximum `PALPLUSS_MAX_STK_KES`; 6 prompt requests per minute (rate limit on both STK routes); Palpluss itself allows 2 prompts per phone per minute.
- Phone numbers are stored for support and shown masked to customers (`2547****678`). Admins see the full number, receipt, Palpluss transaction ID, result code and a **Check** button for pending attempts (**Admin → Transactions**).
- Refunds always go to credits. Sending money back to M-Pesa is a manual step in the Palpluss console.

## Numbers by service

Numbers are sold **for a service** (WhatsApp, Telegram, Facebook, Instagram, TikTok, Google, X, …) or for **General use**. The customer picks a service and a country and pays with credits; Voxline assigns a free line from that country's inventory and shows it immediately, as on other SMS-activation sites.

- **Two ways to buy.** *Activation*: the line is held for `ACTIVATION_WINDOW_MINUTES` (20) for one code, starting at payment. The customer can **Cancel & refund** while no code has arrived; if the window ends without a code, the order fails and the credits are refunded automatically. *Rental*: the same line for 7 or 30 days, receiving that service's codes as often as needed. General-use numbers show messages from any sender; service numbers show only messages that match the service's keywords.
- **SMS or voice call.** The customer chooses how the code is delivered. Voice costs the same as SMS and is only offered when a voice-capable line is free.
- **Prices** are set per service in **Admin → Number services**: a default row for every country plus optional country rows. An empty field in a country row falls back to the default; a country can also be marked "not sold". Floors: $5.00 for service numbers, $10.00 for General use (see `MIN_*` settings). Lines themselves have no price.
- **No reuse.** A line that was activated or is in progress for a service is never assigned to anyone else for that service again, but it can still be sold for other services.
- **Honest delivery.** With no telecom provider connected, the delivery choice is stored but every page says codes can't arrive yet.

## Proxies: IPv4 and IPv6

Each proxy product has an `ip_version`. **Every proxy starts at $8.00** (`MIN_PROXY_USD`), IPv4 and IPv6 alike. Only about half of websites accept IPv6 (Google Search, YouTube and most webmail don't), so the catalogue, checkout and My Services show that compatibility note on every IPv6 product.

Product names don't include a city. The country appears as a tag next to the name, and USA listings keep "USA" in the name. The admin form's City field is optional: leave it empty and customers see only the country.

## Order fulfilment (manual mode)

### Numbers

Number orders need no admin action: payment, assignment and activation happen in one request (`pending → payment_confirmed → processing → active`, all recorded in the timeline). Activations get their 20-minute window from that moment; rentals get their 7- or 30-day expiry.

Admins can still step in from **Admin → Orders → Manage**: marking an activation that has no code **Failed** or **Cancelled** refunds the customer's credits; a rental can be marked **Completed** to end it early.

Numbers stay **Not connected** and SMS/calls stay disabled in the UI until a provider confirms the connection.

### Proxies and RDPs

1. A customer pays. The order becomes **Payment confirmed**, and one unit of stock is taken from the product.
2. **Admin → Overview** shows how many orders are waiting. Open **Admin → Orders → Awaiting delivery → Manage**.
3. Set up the proxy or server with your supplier, then enter its **access details** (host, port, username, password, plus optional customer instructions). They are encrypted straight away. Admins can replace them later but can never read them back.
4. Move the order to **Processing**, then **Active**. The term starts now (`expires_at` = now + the plan's period), and the customer sees the service in **My Services** with a "Show access details" button.
5. From the same dialog you can **Suspend** or **Resume** an active service. Suspension hides the credentials from the customer.
6. If you **Cancel** or **Fail** an order before it's active, the customer is refunded and the stock goes back. If you do it after the service is active, the service is marked terminated, with no automatic refund (use a wallet adjustment if you want to give one).

Customers on IP-whitelist proxies can enter their allowed IPs in My Services. The list appears in the admin order dialog so you can apply it at the supplier.

When the term ends, housekeeping marks the service **expired** and the order **completed**.

### Automating delivery later

Implement `ProxyProvider` (`services/proxies/provider.py`) or `RDPProvider` (`services/rdps/provider.py`) for your upstream API. When `is_automatic()` returns true, `provision()` is called as the order becomes Active, and `terminate()` is called if an active service is cancelled. Register the class in `PROVIDERS` and set `PROXY_PROVIDER` / `RDP_PROVIDER`.

## Connecting a telecom provider later

1. Create `backend/services/numbers/providers/<name>.py` that implements `TelecomProvider` (`services/numbers/providers/base.py`): search, availability, acquire, activate, renew, release, fetch messages, and parsing/verifying the SMS and voice webhooks.
2. Register it in `services/numbers/providers/registry.py` and set `TELECOM_PROVIDER=<name>` plus its credentials.
3. Point the provider's webhooks at `/api/telecom/sms` and `/api/telecom/voice`.

The existing tables (`phone_numbers.provider*`, `inbound_messages`, `call_records`) and services (`services/numbers/inventory.sync_from_provider`, `provisioning`, `messaging`, `voice`) already route through the adapter. No other part of the app needs rewriting.

## Housekeeping

Unpaid reservations and ended service terms (numbers, proxies and RDPs) are also checked lazily whenever relevant pages load. Ended number activations are closed by the scheduled job: completed if a code arrived, otherwise failed and refunded. In production, run it every few minutes:

```cron
*/5 * * * * cd /srv/voxline/backend && .venv/bin/python -m scripts.maintenance
```

## Tests

```bash
sudo -u postgres psql -c "CREATE DATABASE voxline_test OWNER voxline;"
cd backend && pytest -q
```

The tests (132 at v8.1) cover auth, CSRF, token invalidation, catalogue filters, M-Pesa/Palpluss payments (not configured, test-mode guard, phone validation, signed/unsigned/forged/stale callbacks, idempotent and concurrent crediting, amount and currency mismatch, failed/cancelled/expired/reversed outcomes, provider errors and rate limits, order payment and expiry, ownership), the full order lifecycle with refunds, access isolation between users, and admin RBAC. They also cover currency conversion and rounding, mixed-currency sorting, admin rate changes, frozen order pricing, fees, proxy and RDP catalogues and filters, stock reservation and restocking, delivery gating, encrypted storage, credential privacy (other users, anonymous visitors, list payloads, admins), suspension, term expiry, IP whitelists and admin product CRUD.

```bash
cd frontend && npm run typecheck && npm run build
```

## Production

**Free hosting (Vercel + Supabase, $0):** follow [`docs/DEPLOY-VERCEL.md`](docs/DEPLOY-VERCEL.md). It's one Vercel project with `vercel.json` services (Next.js + FastAPI), set up by `/api/internal/cron`, which cron-job.org calls every 2 minutes. Vercel's Hobby plan is for non-commercial use only.

**Free hosting (Render + Supabase, $0):** follow [`docs/DEPLOY-RENDER.md`](docs/DEPLOY-RENDER.md). It runs as one free web service, uses `render.yaml`, and sets itself up on first start.

**Hosting with Docker and Cloudflare:** follow [`docs/DEPLOY.md`](docs/DEPLOY.md). It covers one VPS with `deploy/docker-compose.yml` (PostgreSQL, API, website, Cloudflare Tunnel), a domain on Cloudflare, Palpluss (M-Pesa) setup, backups and updates. The notes below are for running without Docker.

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

Terminate TLS at nginx (for example with certbot). Next.js forwards `/api/*` to FastAPI, which includes the Palpluss callback (`/api/payments/palpluss/webhook`).

**Before launch:** set `CREDENTIALS_ENCRYPTION_KEY` (and back it up), purge the seeded inventory, set the live Palpluss key, channel ID and webhook signing secret (with the final callback host registered as a signing domain), schedule the maintenance cron, review the Terms and Privacy pages with counsel, and change the support email on `/support`.

## Security summary

- bcrypt password hashing (cost 12). Login timing is equalised so it doesn't reveal which emails exist.
- JWTs in httpOnly SameSite=Lax cookies, plus a CSRF header requirement. Bearer tokens are supported for API clients.
- Each token carries a version that is bumped on password change, "sign out everywhere" and suspension.
- Role-based access: every `/api/admin/*` route depends on `require_admin`, and user queries are always scoped to the current user.
- Proxy and RDP credentials are encrypted at rest (Fernet: AES-128-CBC + HMAC). They never appear in list, detail, order or admin payloads. Only the owner can decrypt them, through a dedicated endpoint that sends `Cache-Control: no-store` and works only while the service is active. Admins have write-only access. The audit log records that details were set, never the values.
- Money changes use row locks, an immutable ledger with unique references, and a CHECK constraint that keeps balances non-negative.
- Rate limiting on login and registration. Security headers (`nosniff`, `X-Frame-Options`, `Referrer-Policy`).
