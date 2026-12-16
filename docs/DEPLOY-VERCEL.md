# Free hosting: Vercel + Supabase

Total cost **$0**, with no card needed. One Vercel project serves the website and the API at `https://voxline.vercel.app`. If that name is taken, Vercel picks a similar one.

```
visitor ──HTTPS──▶ Vercel project (vercel.json "services")
                     ├─ /api/*  → FastAPI service (Python, serverless) ──▶ Supabase PostgreSQL (transaction pooler)
                     └─ /*      → Next.js service ──(private binding: BACKEND_URL)──▶ FastAPI
cron-job.org ── every 2 min ──▶ /api/internal/cron?key=…   (setup, migrations, refunds, expiries)
```

> **Read this first: Vercel's free (Hobby) plan is for personal, non-commercial use.** A site that sells credits breaks
> those terms, and Vercel may pause it. When Voxline starts earning, move to Vercel Pro ($20/month) or another host
> (`docs/DEPLOY-RENDER.md`, `docs/DEPLOY.md`). No code changes are needed for either.

Limits on the free plans:

| Part | Free allowance | What to know |
|---|---|---|
| Vercel Hobby | 1M function calls, 4 h active CPU, 100 GB traffic a month | Fast and never sleeps. Runtime logs are kept for 1 hour. "Services" is a **beta** feature. |
| Supabase | 500 MB database | Pauses after 7 days without activity, which the cron calls prevent. No downloadable backups on free. |
| cron-job.org | Free | Runs the refunds and expiries. Serverless functions can't run background jobs, and Vercel's free scheduled jobs only run once a day. |

## 1. Put the code on GitHub

Apply the latest patch and push to `main` (see the chat for the exact commands).

## 2. Supabase: the database

1. Sign in at **supabase.com** with GitHub, then **New project**:
   - Name: `voxline`
   - Database password: **letters and numbers only**. Save it.
   - Region: **Central EU (Frankfurt)**
2. When the project is ready, click **Connect**, then **Transaction pooler** (port **6543**), and copy the URI:
   `postgresql://postgres.abcdefghij:[YOUR-PASSWORD]@aws-0-eu-central-1.pooler.supabase.com:6543/postgres`
   Replace `[YOUR-PASSWORD]`, including the brackets, with your password.

Voxline creates its own tables, and it locks Supabase's public Data API out of them.

## 3. Generate your secrets

On your computer, run:

```bash
python3 -c "import secrets,base64,os; print('SECRET_KEY='+secrets.token_urlsafe(48)); print('CREDENTIALS_ENCRYPTION_KEY='+base64.urlsafe_b64encode(os.urandom(32)).decode()); print('CRON_SECRET='+secrets.token_urlsafe(24))"
```

Keep the three lines in a password manager. **Never change `SECRET_KEY` or `CREDENTIALS_ENCRYPTION_KEY` later.** If they change, stored proxy
and RDP logins become unreadable and everyone is signed out.

## 4. Vercel: the website and API

1. Sign in at **vercel.com** with GitHub and choose the free **Hobby** plan.
2. **Add New → Project**, then import the `voxline` repository. If it isn't listed, click "Adjust GitHub App Permissions" and allow it.
3. Leave **Root Directory** as the repository root. Vercel reads `vercel.json` and finds two services, `web` (Next.js) and `api` (FastAPI).
4. Open **Environment Variables** and paste this block, with your values filled in (Vercel accepts a pasted `.env` block):
   ```
   DATABASE_URL=postgresql://postgres.abcdefghij:PASSWORD@aws-0-eu-central-1.pooler.supabase.com:6543/postgres
   SECRET_KEY=…
   CREDENTIALS_ENCRYPTION_KEY=…
   CRON_SECRET=…
   ADMIN_EMAIL=you@example.com
   ADMIN_PASSWORD=a-strong-password
   ```
5. Click **Deploy**. It takes a few minutes.
6. Optional but recommended: **Settings → Functions → Function Region → Frankfurt (fra1)**, so the API sits next to the database. Then redeploy.

Voxline detects Vercel automatically, so you don't need to set any of these:
- production mode
- secure cookies
- the site address used for the M-Pesa callback and CORS
- connections without a pool
- background loop off

## 5. First setup: open one link

In your browser, open:

```
https://YOUR-PROJECT.vercel.app/api/internal/cron?key=YOUR_CRON_SECRET
```

You should see something like `{"setup":{"migrated_to":"f6a2c8e01b37","supabase_locked_tables":20,"seeded":true,"admin_created":"you@example.com"},…}`.
That means the tables, countries, services, prices, sample listings and your admin account were created. Open the site, then go to `/admin/login`.

## 6. Refunds and expiries: cron-job.org

1. Make a free account at **cron-job.org**, then **Create cronjob**.
2. URL: the same link as step 5. Schedule: **every 2 minutes**. Save.

Each call refunds activations that got no code in time, releases unpaid reservations, ends finished rentals and re-checks M-Pesa payments whose callback never arrived.
It also applies new database migrations after an update. That's about 22,000 calls a month, well inside Vercel's 1M.

## 7. M-Pesa payments (Palpluss, when ready)

In the [Palpluss console](https://console.palpluss.com): finish KYC, create an **M-Pesa payment channel** (Payment Channels) and note its ID, create an **API key**, and top up the **service wallet** (each M-Pesa prompt costs a small fee from it, even if the customer cancels).
Under **Webhook signing**, add `the domain customers use (e.g. voxline.store)` (the exact host — the callback must not be redirected) and copy the `whsec_…` secret.

In Vercel, go to **Settings → Environment Variables**, add these, then redeploy (**Deployments → … → Redeploy**):

- `PALPLUSS_API_KEY` = `pp_live_…`
- `PALPLUSS_CHANNEL_ID` = the channel ID
- `PALPLUSS_WEBHOOK_SECRET` = `whsec_…`
- optional `PALPLUSS_CALLBACK_URL` (default `https://<your-domain>/api/payments/palpluss/webhook`)

Voxline sends that callback URL with every payment; nothing else needs setting in Palpluss. Admin → Dashboard should show **M-Pesa (Palpluss): configured**.
Try it first with a `pp_test_…` key (no channel needed; the number `0700000002` simulates a cancel, any normal number a success). In production a test-mode success adds no credits unless `PALPLUSS_ALLOW_TEST_MODE=true`, so switch to the live key, then pay for the $5 pack (KES 650) once with a real M-Pesa number.

If your domain redirects (for example `voxline.store` → `www.voxline.store`), set `PALPLUSS_CALLBACK_URL` to the final address, or fix the redirect, and add that exact host under Webhook signing. A redirected callback is not followed.

## 8. Sign in with Google (free)

The **Continue with Google** button appears on the sign-in and sign-up pages once these two settings exist.

1. Go to **console.cloud.google.com** and sign in with your Google account. Create a project (top bar → **New project**, name it `Voxline`).
2. **APIs & Services → OAuth consent screen** (called **Google Auth Platform** on newer screens) → **Get started**:
   - App name `Voxline`, your support email, audience **External**, your contact email. Save.
   - Under **Branding**, add your site address as the home page and `https://YOUR-PROJECT.vercel.app/privacy` as the privacy policy.
3. **Clients** (or **Credentials → Create credentials → OAuth client ID**):
   - Application type: **Web application**, name `Voxline`.
   - Authorised JavaScript origins: `https://YOUR-PROJECT.vercel.app`
   - Authorised redirect URIs: `https://YOUR-PROJECT.vercel.app/api/auth/google/callback`
   - Create, then copy the **Client ID** and **Client secret**.
4. **Audience** → **Publish app** (status "In production"). While it says "Testing", only the test users you list can sign in.
   Voxline asks only for name and email, so Google doesn't need to review the app.
5. In Vercel → **Settings → Environment Variables**, add `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then **Redeploy**.

If you change the site address later, add the new redirect URI in Google too.
Google sign-in with an email that already has an account signs into that account. New emails get a new account with a wallet.
Customers who joined with Google can set a password later in **Account**.

| Error | Fix |
|---|---|
| `redirect_uri_mismatch` on Google's page | The redirect URI in Google must match the site address exactly, including `https://` and with no trailing `/`. |
| "Access blocked: app not available" | Publish the app (step 4). |
| Back on the sign-in page with "Google sign-in didn't work" | The client secret is wrong or was reset. Copy it again into Vercel and redeploy. |

## 9. Google Search (SEO)

The site already provides everything search engines need:
- page titles and descriptions
- `https://yourname.store/sitemap.xml`, which lists every public page, including each number service, automatically
- `robots.txt`, which keeps the dashboard, wallet, checkout and admin out of results
- canonical links, so the `vercel.app` address doesn't compete with your domain
- link-preview images
- structured data

These all use `FRONTEND_URL`, so set it to your domain (step 3 of the domain setup) and redeploy.

1. Go to **search.google.com/search-console** → **Add property** → **Domain** → `yourname.store`.
2. Google shows a **TXT record**. Add it in your domain's DNS (same place as the A/CNAME records) and click **Verify**.
   - Prefer the **URL prefix** method instead? Choose **HTML tag**, copy only the `content="…"` code into a Vercel variable `GOOGLE_SITE_VERIFICATION`, redeploy, and verify.
3. **Sitemaps** → enter `sitemap.xml` → **Submit**.
4. **URL inspection** → paste your home page address → **Request indexing**. Repeat for `/numbers`, `/proxies` and `/rdps`.
5. Optional: **bing.com/webmasters** → **Import from Google Search Console** (this also covers DuckDuckGo and Yahoo).

New sites usually appear in Google within a few days to a few weeks. **Performance** in Search Console shows the searches people find you with.

| Check | Where |
|---|---|
| Link preview (WhatsApp, Facebook, X) | Paste your address into a chat, or use **opengraph.xyz** |
| Structured data | **search.google.com/test/rich-results** with your home page or `/numbers/whatsapp` |
| Speed and mobile | **pagespeed.web.dev** |

## Updating

Push to `main` and Vercel deploys automatically. New database migrations apply on the next cron call, within 2 minutes.
To apply them straight away, open the step 5 link.

Pushes to other branches create **preview** deployments that use the **same database**, so keep work-in-progress migrations off GitHub until they're ready.

## Backups

The free Supabase plan has no downloadable backups. Now and then, run this from your computer (port 5432, the session pooler, works best for this):

```bash
pg_dump "postgresql://postgres.abcdefghij:PASSWORD@aws-0-eu-central-1.pooler.supabase.com:5432/postgres" \
  --no-owner --schema=public > voxline-backup-$(date +%F).sql
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Pages load but lists are empty, or the API returns 500 | Step 5 hasn't run yet. Open the cron link. |
| `prepared statement … does not exist` in logs | Use the **Transaction pooler** URI (port 6543). |
| Cron link returns 404 | `CRON_SECRET` isn't set in Vercel, or you haven't redeployed since adding it. |
| Cron link returns 401 | The `key=` in the link doesn't match `CRON_SECRET`. |
| Import fails on `services` | Services is in beta. Use the two-project setup below instead. |

### Fallback: two Vercel projects (no beta features)

1. **API project:** import the repo, set **Root Directory** to `backend`, and add the environment variables from step 4 plus
   `FRONTEND_URL=https://<website-project>.vercel.app`.
2. **Website project:** import the repo again, set **Root Directory** to `frontend`, and add `BACKEND_URL=https://<api-project>.vercel.app`.

The website forwards `/api/*` to the API project, so cookies keep working. Use the **website** address in the cron link and as the Palpluss signing domain.

## Good to know

- Sign-in rate limits are kept in memory, so on serverless they're weaker: each instance counts on its own.
- `ADMIN_PASSWORD` only creates the first admin. Changing it later does nothing, and you can delete it after step 5.
- Logs: Vercel → project → **Logs** (kept for 1 hour on Hobby).
