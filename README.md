# ZETX

ZETX is a professional Flask + SQLite investment-growth **simulation**. It uses fictional ETB balances and a deterministic 20% growth event every three days. It does not process real money, accept deposits, connect to banks, or integrate with Telebirr, Chapa, Stripe, crypto wallets, or any payment provider.

> **Simulation only — no real funds are accepted.** Simulated returns are not guaranteed in real life.

## Windows setup

From the project folder in PowerShell:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in a browser.

Set `SECRET_KEY` and optionally `DATABASE_URL` in a `.env` file for non-demo environments. The default database is a local SQLite file created automatically on first run.

## Architecture

- `app.py` creates the Flask application, configures sessions, initializes SQLite, and owns HTML/API routes.
- `models.py` defines `User`, `Simulation`, and `Transaction` SQLAlchemy models.
- `services/simulation.py` is the server-side simulation engine. It stores the next event timestamp, applies due events in a loop exactly once, records each event, and marks a simulation at `TARGET_REACHED` when it reaches 2×.
- `templates/` contains the responsive landing page, auth views, dashboard, admin view, profile, and help page.
- `static/css/style.css` and `static/js/app.js` provide the visual system, countdown, calculator, chart, and API interactions.

## Database schema

`User` stores a unique username/email and a Werkzeug password hash. `Simulation` stores the user, starting/current/target balances, growth settings, next event timestamp, status, and timestamps. `Transaction` records `SIMULATION_START`, `SIMULATED_GROWTH`, and `DEMO_WITHDRAWAL` events with amount, resulting balance, timestamp, and description.

## Prototype flow

1. Register an account and log in.
2. Start a fictional simulation of at least 100 ETB.
3. The dashboard counts down to the next event. The server only changes balances when `next_growth_at` is due.
4. For a local time-passage test, update a simulation's `next_growth_at` in SQLite or use a test client with a patched clock; refreshing alone never adds growth.
5. Once the balance reaches 2×, use **Demo cash out**. This adds a fictional withdrawal record, closes the simulation, and sends no funds.
6. Log out and back in to verify the user-specific history persists.

The `/admin` page is available only to a user whose local database record has `is_admin=True`, and reports simulation-only aggregates. On startup, the app performs an idempotent SQLite schema upgrade for new referral, ad-progress, and notification columns.

## New prototype claim flow

When a simulation reaches 2×, the dashboard unlocks three ordered simulated advertisements. Each unique ad slot gives a fixed reward of 5% of the original fictional investment, for a maximum of 15%. The server stores each slot with a unique constraint and rejects replayed or out-of-order requests. After all three are complete, **Claim Demo Balance** records one `SIMULATED_WITHDRAWAL` and closes the simulation. No balance is sent anywhere.

Additional demo endpoints include `/api/simulations/<id>/ads/<1-3>`, `/api/transactions?type=AD_REWARD`, `/api/referrals`, and `/api/notifications/<id>/read`. The activity page exposes server-filtered transaction history, while profile settings support password changes, notification preferences, referral code display, and demo-account deletion.

## Prototype wallet

The dashboard includes a lightweight CSS 3D wallet with fictional `Prototype Bank`, `Prototype Mobile Money`, and `Prototype Wallet` methods. These methods only update the local SQLite demo ledger. Wallet endpoints are `GET /api/wallet`, `GET /api/wallet/transactions`, `POST /api/wallet/deposit`, and `POST /api/wallet/withdraw`. The existing 2× simulation claim remains separate and still requires the three simulated advertisements before recording `SIMULATED_WITHDRAWAL`.

## Watch & Earn prototype

`/watch-earn` provides three seeded simulated advertisements. A user starts one through `POST /api/watch-earn/<advertisement_id>/start`; the server stores `started_at` and refuses early completion. After the duration has elapsed, `POST /api/watch-earn/<watch_id>/complete` changes the watch to `COMPLETED`. Only then can `POST /api/watch-earn/<watch_id>/claim` calculate 5% of the original fictional simulation, credit the local prototype wallet, write an `AD_REWARD` transaction, and mark the watch `CLAIMED`.

The default server-side daily prototype limit is 3 ads. An authenticated admin can update it through `POST /api/admin/ad-limit` with a value from 1 to 20. Rewards are explicitly simulated and never connect to an advertising network or real payment provider.
