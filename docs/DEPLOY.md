# Deploying Voxline

One small Linux server runs everything in Docker: PostgreSQL, the API, and the website. Cloudflare provides
the domain, DNS, HTTPS and DDoS protection, and a **Cloudflare Tunnel** carries visitors to the server.

```
visitor ──HTTPS──▶ Cloudflare ──tunnel──▶ cloudflared ─▶ website (Next.js :3000) ─/api─▶ API (FastAPI :8000) ─▶ PostgreSQL
```

The server opens **no web ports**. Only SSH is allowed in. You don't manage any certificates, and the API and
database can't be reached from the internet. The API's built-in housekeeping (activation refunds, expiries) runs every 60 s.

## What you need

| Item | Suggestion | Cost |
|---|---|---|
| Domain | Cloudflare Registrar (sold at cost, e.g. `.com` ≈ $10/yr). `.co.ke` isn't sold there; buy it from a KENIC registrar (Truehost, HostPinnacle, Safaricom…) and point its nameservers to Cloudflare. | $10–15/yr |
| Server | Hetzner CX23: 2 vCPU, **4 GB RAM**, 40 GB, Ubuntu 24.04. 2 GB minimum; 4 GB recommended so the site build doesn't run short. DigitalOcean, Vultr or Contabo also work. | ≈ €5.50/mo |
| Cloudflare account | Free plan | $0 |

## 1. Domain and Cloudflare

1. Create a free account at dash.cloudflare.com.
2. **Domain Registration → Register Domains**, then buy the domain. It's added to Cloudflare automatically.
   *Bought elsewhere?* Use **Add a domain**, pick the Free plan, then replace the nameservers at your registrar with the two Cloudflare shows. Activation takes minutes to a few hours.
3. **SSL/TLS → Edge Certificates**: switch on **Always Use HTTPS**.
4. Leave **Bot Fight Mode off** (Security → Bots), because it can block the Palpluss payment callbacks.

## 2. Server

1. Create an Ubuntu 24.04 server, and add your SSH key when asked.
2. Log in and prepare it:
   ```bash
   ssh root@SERVER_IP
   apt-get update && apt-get install -y git
   git clone https://github.com/herbaddest/voxline.git /srv/voxline   # private repo: use a deploy key or a token
   bash /srv/voxline/deploy/server-setup.sh                            # Docker, firewall (SSH only), swap, auto security updates
   ```

## 3. Cloudflare Tunnel

1. Go to Cloudflare dashboard → **Zero Trust** → **Networks → Tunnels** → **Create a tunnel** → **Cloudflared**, and name it `voxline`.
2. On the install screen, copy the **token**: the long string after `--token` (starts with `eyJ`). You don't need to install anything; Docker runs cloudflared.
3. **Public hostnames → Add**:
   - `yourdomain.com` → Type **HTTP**, URL **`frontend:3000`**
   - `www.yourdomain.com` → Type **HTTP**, URL **`frontend:3000`**
   Cloudflare creates the DNS records itself.
4. Optional: **Rules → Redirect Rules → template "Redirect from WWW to root"**, so `www` goes to the bare domain.

## 4. Configure and start

```bash
cd /srv/voxline/deploy
./init-env.sh yourdomain.com          # writes deploy/.env with fresh secrets
nano .env                             # paste TUNNEL_TOKEN (Palpluss keys can come later)
docker compose up -d --build          # first build takes 3–6 minutes
docker compose ps                     # db, backend, frontend, tunnel should be "running"/"healthy"
docker compose exec backend python -m scripts.seed
docker compose exec -e ADMIN_PASSWORD='choose-a-strong-one' backend python -m scripts.create_admin you@example.com "Your Name"
```

Open `https://yourdomain.com`. The admin console is at `https://yourdomain.com/admin/login`.

**Back up `CREDENTIALS_ENCRYPTION_KEY`** from `deploy/.env` in a password manager. Without it, stored proxy and RDP logins can't be read.

## 5. M-Pesa payments (Palpluss)

In the [Palpluss console](https://console.palpluss.com): finish KYC, create an **M-Pesa payment channel** (Payment Channels) and note its ID, create an **API key**, and top up the **service wallet** (each M-Pesa prompt costs a small fee from it, even if the customer cancels).
Under **Webhook signing**, add `yourdomain.com` (the exact host — the callback must not be redirected) and copy the `whsec_…` secret.

Put these in `deploy/.env`, then run `docker compose up -d`:

- `PALPLUSS_API_KEY` = `pp_live_…`
- `PALPLUSS_CHANNEL_ID` = the channel ID
- `PALPLUSS_WEBHOOK_SECRET` = `whsec_…`
- optional `PALPLUSS_CALLBACK_URL` (default `https://yourdomain.com/api/payments/palpluss/webhook`)

Payments are sent by Voxline with that callback URL on every request; nothing else needs setting in Palpluss. Admin → Dashboard should show **M-Pesa (Palpluss): configured**.
Try it first with a `pp_test_…` key (no channel needed; the number `0700000002` simulates a cancel, any normal number a success). In production a test-mode success adds no credits unless `PALPLUSS_ALLOW_TEST_MODE=true`, so switch to the live key, then pay for the $5 pack (KES 650) once with a real M-Pesa number.

## Backups

```bash
crontab -e
# add:
15 3 * * * /srv/voxline/deploy/backup.sh >> /var/log/voxline-backup.log 2>&1
```

Backups go to `/srv/backups`, and the last 14 days are kept. Copy them off the server now and then, or turn on your host's snapshots.
To restore: `gunzip -c FILE.sql.gz | docker compose exec -T db psql -U voxline -d voxline`.

## Updating

```bash
cd /srv/voxline/deploy && ./update.sh   # backup → git pull → rebuild → migrations (automatic) → seed
```

## Useful commands

```bash
docker compose logs -f backend          # API logs (also: frontend, tunnel, db)
docker compose restart backend
docker compose exec db psql -U voxline  # database shell
curl -s http://127.0.0.1:3000/api/health
```

## Before launch

- Live Palpluss key, channel ID and webhook secret set; signing domain added; one real M-Pesa top-up tested.
- Seeded inventory reviewed. Seeded numbers aren't real lines; replace or archive them in Admin.
- Support email on `/support`, plus the Terms and Privacy pages.
- `CREDENTIALS_ENCRYPTION_KEY` backed up; nightly backup cron added.
