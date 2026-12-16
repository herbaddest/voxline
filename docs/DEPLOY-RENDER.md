# Free hosting: Render + Supabase

Total cost **$0**, with no card needed. The site lives at `https://voxline.onrender.com`. If that name is taken, Render adds a suffix.

```
visitor ──HTTPS──▶ Render (one free web service: website on $PORT → API on 127.0.0.1:8000) ──▶ Supabase PostgreSQL (free)
```

Each part, and what to know about it:

| Part | Free allowance | What to know |
|---|---|---|
| Render web service | 512 MB RAM, 750 hours a month, 5 GB traffic a month | Sleeps after 15 min without visitors, then takes about a minute to wake. Step 4 keeps it awake. The CPU is slow, so pages load slower than on a paid server. |
| Supabase database | 500 MB, shared CPU | Pauses after 7 days without activity. Voxline queries it every minute, so it stays active while the site is awake. No automatic backups on the free plan. |

## 1. Put the code on GitHub

Apply the latest patch and push to `main` (see the chat for the exact commands). Render deploys from GitHub.

## 2. Supabase: the database

1. Sign in at **supabase.com** with GitHub, then click **New project**.
2. Fill in the project:
   - Name: `voxline`
   - Database password: click **Generate**, or type one using **only letters and numbers**, and save it.
   - Region: **Central EU (Frankfurt)**, the same region as the Render service.
3. When the project is ready, click **Connect** at the top, then **Session pooler**, and copy the URI. It looks like
   `postgresql://postgres.abcdefghij:[YOUR-PASSWORD]@aws-0-eu-central-1.pooler.supabase.com:5432/postgres`.
   Replace `[YOUR-PASSWORD]`, including the brackets, with your password. Use the **Session pooler** URI: the "Direct connection" one doesn't work from Render.

You don't create any tables yourself; Voxline does that on its first start. It also locks Supabase's public Data API out of your tables, so nothing can be read through Supabase's anon key.

## 3. Render: the website and API

1. Sign in at **render.com** with GitHub. When asked, give Render access to the `voxline` repository (private is fine).
2. **New → Blueprint**, choose the `voxline` repository, and Render reads `render.yaml`.
3. Fill in the values:
   - `DATABASE_URL`: the Supabase URI from step 2
   - `ADMIN_EMAIL` and `ADMIN_PASSWORD`: your admin login (at least 8 characters)
   - `PALPLUSS_API_KEY`, `PALPLUSS_CHANNEL_ID` and `PALPLUSS_WEBHOOK_SECRET`: leave empty for now (M-Pesa stays off until step 5)
4. Click **Apply**. The first build takes about 5–10 minutes. The log should end with
   `Created admin …` and `Ready`.
5. Open the URL Render shows. The admin console is at `/admin/login`.

On the first start the site creates the tables, adds the countries, services, prices and sample listings, and creates your admin.
Later starts don't change any of that. They only run new database migrations.

*No Blueprint option?* Use **New → Web Service** instead and pick the repository:
- Language: **Docker**
- Dockerfile path: `./deploy/render/Dockerfile`
- Docker build context: `.`
- Instance type: **Free**
- Health check path: `/api/health`

Then add the same environment variables, plus `SECRET_KEY` (any long random string) and `DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`.

## 4. Keep it awake (free)

1. Create a free account at **cron-job.org**, then **Create cronjob**.
2. URL: `https://YOUR-SITE.onrender.com/api/health`. Schedule: **every 10 minutes**. Save.

This keeps the site awake, so visitors don't wait and activation refunds run on time. It uses about 744 of Render's 750 free hours a month,
so **don't create a second free Render service** in the same account.

## 5. M-Pesa payments (Palpluss, when ready)

In the [Palpluss console](https://console.palpluss.com): finish KYC, create an **M-Pesa payment channel** (Payment Channels) and note its ID, create an **API key**, and top up the **service wallet** (each M-Pesa prompt costs a small fee from it, even if the customer cancels).
Under **Webhook signing**, add `YOUR-SITE.onrender.com (or your own domain)` (the exact host — the callback must not be redirected) and copy the `whsec_…` secret.

In Render → your service → **Environment**, set these, then save (Render redeploys):

- `PALPLUSS_API_KEY` = `pp_live_…`
- `PALPLUSS_CHANNEL_ID` = the channel ID
- `PALPLUSS_WEBHOOK_SECRET` = `whsec_…`
- optional `PALPLUSS_CALLBACK_URL` (default `https://YOUR-SITE.onrender.com/api/payments/palpluss/webhook`)

Voxline sends that callback URL with every payment; nothing else needs setting in Palpluss. Admin → Dashboard should show **M-Pesa (Palpluss): configured**.
Try it first with a `pp_test_…` key (no channel needed; the number `0700000002` simulates a cancel, any normal number a success). In production a test-mode success adds no credits unless `PALPLUSS_ALLOW_TEST_MODE=true`, so switch to the live key, then pay for the $5 pack (KES 650) once with a real M-Pesa number.

## Updating

Push to `main` on GitHub and Render rebuilds and redeploys automatically. Database migrations run on start.

## Backups

The free Supabase plan has no downloadable backups. Now and then, run this from your own computer (needs the PostgreSQL client):

```bash
pg_dump "postgresql://postgres.abcdefghij:PASSWORD@aws-0-eu-central-1.pooler.supabase.com:5432/postgres" \
  --no-owner --schema=public > voxline-backup-$(date +%F).sql
```

## Good to know

- **Encryption key:** proxy and RDP logins are encrypted with a key derived from `SECRET_KEY`. **Don't change `SECRET_KEY`**, or stored logins become unreadable and everyone is signed out. To rotate it later, first set your own `CREDENTIALS_ENCRYPTION_KEY`.
- **Admin password:** changing `ADMIN_PASSWORD` later doesn't change it in the site. It's only used to create the first admin. You can delete the variable after the first start.
- **Logs:** Render → your service → **Logs**.
- **Moving to your own domain or a paid server later** needs no code changes. See `docs/DEPLOY.md` for the VPS setup, or add a custom domain in Render's settings.
