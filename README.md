# Anchorline Capital: News-Driven Pilot

An autonomous system that trades US stocks on an **Alpaca paper account** based on news. Every trade has a written reason and a news link, is sold within 3 trading days, and stays inside the risk rules. It reads instructions emailed by Karthik, sends a daily report before the US open, and has a three-view dashboard.

The full design, including how each requirement of the brief is met and every judgement call, is in [DESIGN.md](DESIGN.md).

```
bot/         Python trading bot (one "tick" every 15 minutes)
db/          Postgres schema (Neon)
dashboard/   Next.js dashboard (Vercel): /karthik, /family/<name>, /anand
tests/       pytest suite for risk rules, email policy and dates
.github/     GitHub Actions: the 15-minute tick and the tests
```

## How it runs ($0)

| Piece | Service | Free tier |
|---|---|---|
| Trading | Alpaca paper API | Free |
| News | Alpaca/Benzinga news, PR Newswire RSS, SEC 8-K filings | Free |
| AI | Gemini 3.5 Flash-Lite (screen), Gemini 3.5 Flash (decide) | Free tier |
| Schedule | GitHub Actions, triggered every 15 min by cron-job.org | Free |
| Database | Neon Postgres | Free |
| Dashboard | Vercel | Free |
| Email | Google Workspace IMAP/SMTP with an app password | Free |

Each tick reads the inbox, applies any rule changes, pulls news, screens it with AI, decides on trades, places bracket orders (stop-loss and take-profit at the broker), sells anything at its 3-day limit, and sends the daily report once a day before the open.

## Setup

1. **Local environment**
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   copy .env.example .env   # then fill it in
   .venv\Scripts\python -m bot setup
   .venv\Scripts\python -m pytest -q
   ```
   `python -m bot setup --configure-account` also makes the paper account cash-only (no margin, no shorting).

2. **GitHub Secrets** (repo → Settings → Secrets and variables → Actions)
   - Secrets: `ALPACA_KEY_ID`, `ALPACA_SECRET_KEY`, `GEMINI_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `DATABASE_URL`
   - Variables: `DASHBOARD_URL`, `SEC_USER_AGENT` (must contain a contact email, as SEC requires), `DRY_RUN` (`1` to rehearse without orders)

3. **Reliable 15-minute trigger.** GitHub's own cron can run late. On cron-job.org, create a job every 15 minutes that sends a `POST` to
   `https://api.github.com/repos/<owner>/<repo>/actions/workflows/tick.yml/dispatches`
   with headers `Authorization: Bearer <fine-grained token with Actions: write on this repo>`, `Accept: application/vnd.github+json`, and body `{"ref":"main"}`.

4. **Dashboard on Vercel.** Import the repo, set the root directory to `dashboard`, and add `DATABASE_URL` as an environment variable (use Neon's pooled URL).

## Commands

```powershell
.venv\Scripts\python -m bot tick              # one full cycle
.venv\Scripts\python -m bot report --preview  # print today's report without sending
.venv\Scripts\python -m bot status            # account, positions, rules
```

Dashboard locally: `cd dashboard`, then `npm install` and `npm run dev`. Setting `DEMO=1` shows sample data for design checks only, with a banner saying so.

## Safety

- Paper only: the bot refuses any URL other than `paper-api.alpaca.markets` and any account number that isn't a paper account.
- Email: the bot only reads mail from the squad address set in `REPORT_TO`, and can only send to that address. Instructions that aren't clearly from Karthik get an "are you saying this as Karthik?" reply before anything risky is applied.
- Secrets live in `.env` (gitignored) and GitHub Secrets, never in the code.

## Submission checklist

- [ ] Live dashboard link opens (check it in a private window)
- [ ] GitHub repo link
- [ ] Paper key pair (fresh keys after resetting the paper account before the window)
- [ ] The email address the bot sends from and reads (`GMAIL_ADDRESS`)
