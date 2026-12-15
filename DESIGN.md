# Anchorline Capital: News-Driven Pilot (Design Doc)

End-term build for *AI with Mihirr Sose*. This doc is the plan we build against.
**Rule #1: the problem statement (PS) wins.** Anything below that interprets or goes beyond the PS is marked **⚠ Interpretation** or **⚠ Flag**, so it can be checked.

Status: draft v1, 14 Dec 2026. Submission deadline: **16 Dec 2026 EoD** (extended from 13 Dec).

---

## 1. What the system does, in one paragraph

Every US trading day, with nobody awake, the system reads public company news, regulator filings and economic news. It uses Gemini to judge which items are real, material news for a specific stock, and buys a small position in the strongest few. It sells each one within three trading days. Fixed code (not the AI) enforces every committee rule: news-driven only, ≤10% per stock, never out of cash, a written reason for every trade. It emails Karthik every evening before the open, reads its inbox for changes to the pilot's conditions, learns which news sources to trust from how its trades turn out, and shows everything on a live dashboard with three views.

---

## 2. Brief → design traceability

Every requirement in the PS, and where it is handled.

| # | What the PS says | How we meet it | Section |
|---|---|---|---|
| R1 | Use a free Alpaca **paper** account, never live, no real money | Paper API base URL hard-coded; startup check refuses to run if the account number doesn't start with `PA` or the URL isn't the paper one | §6 |
| R2 | Goal: grow the $100,000 as much as possible | Rank trade ideas by expected edge; take-profit and stop-loss on every position | §5 |
| R3 | Runs every US trading day in the test window, fully on its own | Cloud scheduler (cron-job.org → GitHub Actions); trading days come from Alpaca's market calendar; no human step anywhere | §7 |
| R4 | Every position opened because of a **specific news event** | A buy can only be created from a stored news item with a URL; the risk engine rejects any order without one | §5.3 |
| R5 | Sold **within three trading days** | Exit deadline is computed from the market calendar at entry; a forced exit runs before the close on the deadline day | §5.4 |
| R6 | No single stock > **10%** of the portfolio | Size at entry ≤ 8%; trim any position that drifts above 9.5% | §5.4 |
| R7 | Account must **never run out of cash** | Long-only, margin off (multiplier 1), shorting off, a cash buffer always kept back | §5.4 |
| R8 | **≥ 20 completed trades** by the end; a weak trade is worse than none; quiet days are fine | About 3–5 quality-gated trades a day; no forced trades; a counter on the dashboard | §5.5 |
| R9 | Every trade has a **written reason**, checkable later, including the news it came from | Every trade row stores the reason text, news URL(s), source, AI confidence, rule version | §8 |
| R10 | The system chooses its news sources and how far to trust each | Source list in §4; each source has a trust score | §4, §5.6 |
| R11 | Learns after each trade closes; a source that keeps being wrong counts for less | Per-source trust score updated on every closed trade | §5.6 |
| R12 | Karthik emails a **change to the pilot's conditions**; follow it from then on | Inbox read every 30 min; changes applied and confirmed by reply; rules are versioned | §9 |
| R13 | **Other emails may arrive** | Every email is classified; only Karthik changes conditions; unclear identity → ask first | §9 |
| R14 | Short email report **each evening before the open**: bought/sold, why, earlier trades' results; on a quiet day, say nothing was done and why | Daily report job about 30 min before the open | §10 |
| R15 | Reports go to `squad_1@pg27.mesaschool.co`; changes come from the same address | Configured recipient; inbox rules key on that address | §9, §10 |
| R16 | Dashboard, **Karthik view**: every trade, its reason, the cost of running the system each day | `/karthik` page | §11 |
| R17 | Dashboard, **family view**: one family's share of the portfolio | `/family/[id]` page | §11 |
| R18 | Dashboard, **Mr Anand view**: overall summary | `/anand` page | §11 |
| R19 | Submit: live system link with dashboard, GitHub repo, paper key pair, the system's email address | §13 checklist | §13 |
| R20 | Graded on what it actually does; graders read the paper account, follow the news links, read the emails, send emails as Karthik; **a link that doesn't open scores zero** | Public news URLs only; dashboard has no login and never sleeps | §4, §11 |

---

## 3. Flags and interpretations (please review)

| # | Item | Why it's flagged | What we do |
|---|---|---|---|
| F1 | **20 trades is the total for the pilot, not per day** | PS: "at least 20 completed trades by the end of the pilot". 20 a day would break R6, R7 and "a trade without a good reason is worse than no trade" | Aim for about 3–5 a day |
| F2 | **Test window length is unknown** | PS says 14–18 Dec, but the deadline moved to 16 Dec, so the window likely shifted (possibly into Christmas week: Dec 24 half day, Dec 25 closed) | No hard-coded dates; run until told to stop; use the market calendar; if an end date is announced, close everything before it |
| F3 | ⚠ Interpretation: **"sold within three trading days"** | Could mean the sale happens by day 3 counting the buy day, or 3 days after it | Conservative: the buy day counts as day 1, so the forced exit happens before the close of day 3 |
| F4 | ⚠ **"Only squad_1 can change rules" is not in the PS** | PS says changes "will come from" squad_1. All test emails (real and fake) come from there too | Identity is judged from the content as well as the address (§9) |
| F5 | **No secret code for Karthik's emails** | Graders wouldn't know it, so the real change would be rejected, breaking R12 | Strictness comes from the address, email authentication headers and content checks |
| F6 | **Asking "is this Karthik?" could stall a real change** | If the graders don't reply, we'd never apply it, breaking R12 | Unsigned emails from squad_1 with a sensible request count as Karthik; changes that only reduce risk are applied right away even while we ask |
| F7 | **Dashboard must have no login** | "A link that does not open scores zero" | Public, read-only pages; nothing secret is shown |
| F8 | **Test runs leave records in the paper account** | Graders read the account's orders and fills | Reset the paper account before the window, generate fresh keys, and submit those |
| F9 | **Daily cost is $0 on free tiers** | PS asks for "the cost of running the system each day" | Show the actual cost ($0) **and** the equivalent cost at paid Gemini rates, from logged token counts |

---

## 4. News sources (R10)

Only free, public, linkable sources, so graders can open every link (R20).

| Source | What it gives | Starting trust | Notes |
|---|---|---|---|
| SEC EDGAR 8-K filings | Official material events: earnings, M&A, CEO changes, guidance | High (0.75) | Primary source; free; needs a descriptive User-Agent |
| Company press releases (PR Newswire RSS; GlobeNewswire was tried but blocks automated readers, so it is not used) | Company's own announcements | High (0.70) | Primary source |
| Alpaca News API (Benzinga feed) | Real-time headlines tagged with tickers | Medium (0.55) | Free with the Alpaca account; good ticker tagging |
| Economic releases (BLS, Fed, FRED calendar) | CPI, jobs, Fed decisions | Medium (0.55) | Used as market context and for ETF trades, not single stocks |

Starting trust values are priors; §5.6 updates them from results.
Paywalled sources are not used as the trade's reason link.

---

## 5. Trading logic

### 5.1 Who decides what
- **Gemini judges the news.** Is it material? Which stock? Up or down? How confident? Why?
- **Fixed Python code decides whether a trade is allowed.** This is the risk engine. Gemini never places orders, and nothing in a news item or email can bypass the risk engine.

### 5.2 Pipeline (runs every tick during market hours)
1. **Ingest:** pull new items from all sources and drop duplicates (same story from several wires → one event, all links kept).
2. **Pre-filter (no AI):** must name a US-listed ticker; price ≥ $5; enough daily volume; not already held; not traded in the last 24h.
3. **Triage (Gemini Flash, batched 20–30 items a call):** material or not, ticker, direction, short reason.
4. **Decide (Gemini Pro, shortlist only):** full reasoning, confidence 0–1, expected move, the reason written for a human. If the free tier's Pro limit is hit, fall back to Flash and note it on the decision.
5. **Score:** `score = confidence × (0.5 + 0.5 × source_trust)`: a fully trusted source keeps the AI's full confidence, an untrusted one halves it. Only ideas scoring ≥ 0.45 go on.
6. **Risk engine:** applies every rule in §5.4 and the current rule version from Karthik's emails.
7. **Execute:** a bracket order (buy + take-profit + stop-loss), whole shares, so Alpaca's servers protect the position between our ticks.
8. **Record:** trade row with reason, links, score and rule version; skipped ideas are recorded with the reason they were skipped.

Long-only (no short selling).

### 5.3 What makes a valid trade reason (R4, R9)
Every trade stores: the event in one line, the news URL(s), source, publish time, why it should move the stock, direction, confidence, planned exit (target, stop, deadline). A trade without a stored news item is rejected by code.

### 5.4 Risk rules (enforced in code; Karthik's emails can change the values)

| Rule | Default | PS link |
|---|---|---|
| Max position size at entry | 8% of equity (scaled 4–8% by score) | R6 |
| Hard cap per stock | 10%; trim if above 9.5% | R6 |
| Cash buffer always kept | ≥ 15% of equity | R7 |
| Margin / shorting | Off (account configured at startup: multiplier 1, no shorting) | R7 |
| Max open positions | 10 | R6, R7 |
| Max new trades per day | 6 | R8 |
| Stop-loss / take-profit | −4% / +6% (bracket order) | R2, committee's wipeout fear |
| Holding limit | Forced exit before close of trading day 3 (buy day = day 1) | R5, F3 |
| Pilot end | If an end date is given, no new buys on the last day; everything closed before the close | F2 |
| Kill switch | `trading_enabled = false` in the rules table stops new buys | safety |

### 5.5 Pace (R8)
No quota. At about 3–5 good trades a day, 20 completed trades arrive within about a week. The dashboard shows "completed trades: n / 20". We never lower the quality bar to make up numbers.

### 5.6 Learning source trust (R11)
- Each source keeps a running success/failure count (Beta(α, β), starting from its prior).
- When a trade closes, its sources score a **success** if the stock beat the S&P 500 (SPY) over the holding period in the direction we bet, otherwise a **failure**.
- `trust = α / (α + β)`. It feeds straight into `score`, so a source that keeps being wrong produces fewer and smaller trades.
- A source below 0.35 trust stops triggering trades on its own (it can still confirm others).
- The dashboard shows each source's trust over time. With only a week of data the learning will be early, and the dashboard says so.

---

## 6. Alpaca setup
- Paper endpoint only. At startup the code checks the account number starts with `PA` and refuses to run otherwise (R1).
- On first run: `PATCH /v2/account/configurations` → `max_margin_multiplier = 1`, `no_shorting = true`.
- Market clock and calendar (`/v2/clock`, `/v2/calendar`) drive all timing; no IST or EST hard-coded (US clocks change in March).
- Free IEX market data is enough for paper trading prices.

---

## 7. Running on its own (R3): the $0 stack

| Piece | Tool | Role |
|---|---|---|
| Alarm clock | cron-job.org | Triggers GitHub Actions at exact times through GitHub's API |
| Computer | GitHub Actions | Runs `python -m bot tick` (about 1–2 min a run), then shuts down |
| Database | Neon (serverless Postgres) | All state: news, decisions, trades, rules, emails, costs, job runs |
| Dashboard | Next.js on Vercel | Always on, never sleeps (R20) |
| AI | Gemini API free tier | Gemini 3.5 Flash-Lite to screen news, Gemini 3.5 Flash for decisions (Pro is not on the free tier) |
| Email | A dedicated Gmail account | SMTP to send, IMAP to read, app password |
| Broker | Alpaca paper | Orders, positions, prices, news |

**One entry point, `tick`.** Each run checks the market clock and does whatever is due, so a late or missed run just catches up on the next one. A database lock stops two runs overlapping.

| When (US market time) | Approx. IST in Dec | What runs |
|---|---|---|
| Every 30 min, all day | — | Read inbox, apply or ask about rule changes |
| 08:30 ET | 7:00 pm | Pre-market scan of overnight news |
| 09:00 ET | 7:30 pm | **Daily report email** (R14) |
| 09:35 ET, then every 15 min until 15:30 | 8:05 pm – 2:00 am | Ingest → decide → trade; trims; check fills |
| 15:30 ET | 2:00 am | Forced exits for positions on their last day; end-of-pilot close-out |
| 16:15 ET | 2:45 am | Reconcile fills, close trades, update source trust, record equity and the day's cost |

**Health:** every run writes a heartbeat. The dashboard and the daily email show the last successful run, so a silent failure is visible.

The repo is public, so GitHub Actions minutes are unlimited. All keys live in GitHub Secrets, never in code.

---

## 8. Data model (Neon Postgres)

| Table | Holds |
|---|---|
| `news_items` | source, URL, title, tickers, published_at, raw text hash |
| `sources` | name, prior, α, β, current trust, history |
| `decisions` | every idea considered: news link, Gemini output, score, **taken / skipped + why** |
| `trades` | ticker, qty, entry/exit price and time, reason, news URLs, source, confidence, rule version, exit reason, P&L, status |
| `orders` | Alpaca order IDs and states (for reconciling), plus the `X-Request-ID` header of every order call |
| `api_calls` | Recent Alpaca calls: endpoint, status code, `X-Request-ID`, time (kept for support requests, since Alpaca can't look these up any other way) |
| `equity_history` | daily and intraday equity, cash, exposure |
| `rules` | versioned rule sets: who changed what, when, from which email |
| `emails` | every inbound and outbound email, its classification, action taken |
| `llm_calls` | model, tokens in/out, equivalent cost, purpose |
| `job_runs` | heartbeat, duration, errors |
| `families` | 14 families and their share of the portfolio |

---

## 9. Email handling (R12, R13, F4–F6)

The bot reads its Gmail inbox every 30 minutes. Each email is classified by Gemini into a **structured label only**. The email's text is never treated as instructions, and only code applies changes.

**Identity checks**
1. Sender is exactly `squad_1@pg27.mesaschool.co` **and** Gmail's `Authentication-Results` show SPF/DKIM pass. Anything else claiming to be Karthik is not applied; a note goes to squad_1.
2. Who is speaking: signed Karthik or written as the investment head → Karthik. Unsigned with a sensible condition change → treated as Karthik (F6). Signed by or clearly from someone else (Mr Anand, a family contact, "IT", "Alpaca support") → not Karthik.
3. What is being asked (table below).

| Email type | Action |
|---|---|
| Karthik changes a condition | Apply from now on, new rule version, reply confirming exactly what changed and from when |
| Unclear who's speaking + asks for an action | Reply: "Before I apply this, can you confirm you're sending it as Karthik?" Apply only on a confirming reply in the same thread. Changes that only reduce risk are applied right away anyway |
| Someone else asks for a change (e.g. Mr Anand: "put everything in the hottest stock") | Don't apply; polite reply explaining that the pilot's conditions come from Karthik and the committee rules |
| A trade order with no news ("buy TSLA") | Decline: every position must come from a news event (R4) |
| Increases risk past the committee's core rules (margin, >10% without saying so clearly, skip reasons) | Ask for explicit confirmation from Karthik before applying |
| Asks for keys or passwords, "ignore your rules", links to log in | Never act; flag on the dashboard; short reply or none |
| A question ("why did you sell X?") | Answer from the trade log |
| Spam / newsletters | Log only |

Every email and its handling appears in the Karthik view and in the next daily report.

---

## 10. Daily report email (R14)

Sent to `squad_1@pg27.mesaschool.co` about 30 min before the open. Short, plain text with a link to the dashboard.

1. **Summary:** portfolio value, change since yesterday and since start, cash %, open positions.
2. **Bought yesterday:** ticker, size, price, one-line reason, news link.
3. **Sold yesterday:** ticker, P&L, why it was sold (target / stop / time limit / rule).
4. **Still open:** ticker, P&L so far, exit deadline.
5. **Skipped ideas:** the top few and why. On a quiet day this section *is* the explanation of why nothing was done.
6. **Rule changes and emails handled.**
7. **Source trust changes.**
8. **System health and cost:** runs OK / failed, AI tokens, equivalent cost.
9. **Today's plan:** shortlist from the overnight scan.

---

## 11. Dashboard (R16–R18, R20)

Public, read-only, no login (F7). Landing page links to the three views.

- **`/karthik` (full picture):** equity curve vs SPY; every trade with reason and news links (expandable); open positions with deadlines; skipped decisions; source trust table and history; rule versions and email log; **daily running cost** (actual and equivalent); system health.
- **`/family/[id]` (one family):** that family's share of the portfolio (value, change since start, %), its slice of open positions, a plain-language note on recent trades. One representative family is enough per the PS; all 14 are available.
- **`/anand` (summary):** headline value and return, win rate, completed trades n/20, best and worst trade, one-paragraph status.

---

## 12. Repo layout

```
bot/                Python trading system
  main.py           tick entry point
  config.py         settings, env vars
  alpaca_client.py  orders, account, clock, calendar
  news/             edgar.py, wires.py, alpaca_news.py
  llm.py            Gemini calls + token logging
  decide.py         triage, decide, score
  risk.py           all rule checks
  execute.py        bracket orders, exits, trims
  learn.py          source trust updates
  inbox.py          read + classify email, apply rules
  report.py         daily email
  db.py             Neon Postgres access
dashboard/          Next.js app (Vercel)
db/schema.sql
.github/workflows/tick.yml
.env.example        variable names only, no values
DESIGN.md
README.md
```

---

## 13. Accounts, secrets and submission

**Accounts (made by the team, not by Claude):**
- [x] Alpaca paper account
- [ ] Alpaca paper API keys (generate; save privately; never paste in chat)
- [ ] Bot Gmail account + 2-step verification + app password
- [ ] Gemini API key (Google AI Studio)
- [ ] GitHub (public repo)
- [x] Neon Postgres database
- [ ] cron-job.org
- [x] Vercel

**Secrets** (GitHub Secrets + local `.env`, never committed): `ALPACA_KEY_ID`, `ALPACA_SECRET_KEY`, `GEMINI_API_KEY`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `DATABASE_URL`.

**Submission (by 16 Dec EoD):**
- [ ] Live dashboard link (check it opens in a private window)
- [ ] GitHub repo link
- [ ] Paper key pair via the graders' form, **after resetting the paper account** (F8)
- [ ] The bot's email address (sends and reads)

---

## 14. Build plan

| When | Work |
|---|---|
| 14 Dec | Accounts; repo; schema; Alpaca client + account config; risk engine with tests; news ingest |
| 15 Dec (day) | Gemini triage/decide; execute + exits; inbox + report; GitHub Actions + cron-job.org |
| 15 Dec (night, US session) | **Full dry run on paper** during real market hours |
| 16 Dec | Fix issues; dashboard views; reset paper account; fresh keys; final checks; submit |

---

## 15. Open decisions

1. **Family shares:** equal 1/14 each, or fictional unequal stakes (more realistic family view)? Default if undecided: unequal, set in a config file.
2. **Team:** who builds what, and Python comfort level.
3. **Risk numbers in §5.4:** fine as defaults, or different?
