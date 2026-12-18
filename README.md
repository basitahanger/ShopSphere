# ShopSphere

A minimal, responsive online shop built with **Flask**. Browse products, fill a cart, register and log in, and pay through **Stripe Checkout**. It is a course project, written to be easy to read and extend.

> **Payment status, honestly:** the app integrates Stripe Checkout and runs in **Stripe test mode** when you supply test keys. No real money moves in test mode. It cannot take real payments until *you* add live Stripe credentials, HTTPS and a live webhook endpoint (see [Going live](#going-live)). It has not been run against a real Stripe account by its author: only the automated, mocked tests were run.

## Features

- Product catalogue with search, category filter, sorting and pagination; product detail pages
- Cart for guests (session) and users (database); add, change quantity, remove, totals; guest cart is merged after login
- Registration, login, logout; hashed passwords; protected account and order pages
- Checkout with Stripe-hosted payment page; orders, order items and order history
- Webhook-confirmed payments (signature verified, idempotent, amount/currency/session checked)
- Sample data created automatically on first run; local SVG product images (no external image service)
- Custom 400/403/404/500 pages, CSRF protection, security headers

**Cart behaviour (chosen option):** anyone can browse and add to a session cart. Login is required at checkout. On login or registration the session cart is merged into the user's saved cart.

## Technology

| Part | Purpose |
|---|---|
| Python 3.11+ (tested on 3.12.3) | Language |
| Flask | Web framework, Blueprints, application factory |
| Flask-SQLAlchemy / SQLAlchemy | Database models (SQLite) |
| Flask-Login | Sessions and login protection |
| Flask-WTF / WTForms | Forms and CSRF protection |
| Werkzeug | Password hashing |
| Stripe Python SDK | Checkout Sessions and webhook signature verification |
| python-dotenv | Loads `.env` |
| pytest | Automated tests |
| Jinja2 + custom CSS + vanilla JS | Templates and UI (no frameworks, no build step) |

## Folder structure

```
ShopSphere/
├── app/
│   ├── __init__.py          # create_app(): factory, blueprints, error pages, headers
│   ├── extensions.py        # db, login manager, CSRF
│   ├── models.py            # User, Category, Product, CartItem, Order, OrderItem, StripeEvent
│   ├── forms.py             # Register / Login forms
│   ├── utils.py             # money formatting, safe redirects
│   ├── seed_data.py         # sample catalogue (idempotent)
│   ├── services/
│   │   ├── cart_service.py    # cart rules (guest + user)
│   │   ├── order_service.py   # order creation, webhook event handling
│   │   └── stripe_service.py  # all Stripe API calls
│   ├── routes/              # main, products, cart, auth, account, checkout (+ webhook)
│   ├── templates/           # base.html, partials/, main/, products/, cart/, auth/, checkout/, account/, errors/
│   └── static/              # css/style.css, js/main.js, images/ (SVG)
├── tests/                   # conftest.py, test_auth/products/cart/checkout.py
├── config.py                # settings read from environment variables
├── run.py                   # python run.py
├── seed.py                  # python seed.py (optional manual seeding)
├── requirements.txt
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

`instance/` (holding the SQLite database) is created automatically on first run and is git-ignored.

## Prerequisites

- Python 3.11 or newer ([python.org](https://www.python.org/downloads/); on Windows tick "Add Python to PATH")
- Git (optional, for GitHub)
- A free Stripe account (only needed to test payments)
- Stripe CLI (only needed to test payment confirmation locally)

## Setup on Windows

Open a terminal in the folder that contains `ShopSphere/`, then:

**PowerShell**
```powershell
cd ShopSphere
python -m venv .venv
# If activation is blocked, run once:  Set-ExecutionPolicy -Scope Process Bypass
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

**Git Bash**
```bash
cd ShopSphere
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
```

(macOS/Linux: `source .venv/bin/activate`.)

Now edit `.env`:

1. Set `SECRET_KEY` to a long random value. Generate one with:
   `python -c "import secrets; print(secrets.token_hex(32))"`
2. Add your Stripe keys later (see below). The shop works without them; only checkout needs them.

## Database and sample data

You do not create tables by hand. On first start the app creates `instance/shopsphere.db` and adds 12 sample products in 4 categories. Seeding is safe to repeat:

```bash
python seed.py            # optional, adds anything missing, never duplicates
flask --app run seed      # same thing as a Flask command
```

To start fresh, stop the app and delete the `instance/` folder.

## Run the app

```bash
python run.py
```

Open <http://127.0.0.1:5000>. Run the tests with `python -m pytest`.

## Stripe setup (test mode)

1. Create an account at <https://dashboard.stripe.com/register>. Stay in **Test mode** (toggle in the dashboard).
2. Open <https://dashboard.stripe.com/test/apikeys> and copy the **Secret key** (`sk_test_...`) into `STRIPE_SECRET_KEY`. The publishable key (`pk_test_...`) can go in `STRIPE_PUBLISHABLE_KEY`; this app uses hosted Checkout, so it does not need it, but it is accepted.
3. Currency: `STRIPE_CURRENCY` defaults to `inr`. **Your Stripe account must support the currency you choose** (availability depends on your account's country and enabled payment methods; check your dashboard). If INR is not available, use e.g. `usd`.
   - Sample prices are stored as plain numbers in whichever currency is set when the database is first seeded. If you change the currency afterwards, delete `instance/` so products are re-created with the new currency, otherwise checkout will refuse mismatched products.
4. Restart the app after editing `.env`.

### Webhook secret and local testing with Stripe CLI

Stripe tells the app a payment succeeded by calling a **webhook**. The app marks an order paid **only** when a correctly signed webhook arrives. Visiting the success page does nothing but display the current order state.

1. Install the Stripe CLI: <https://docs.stripe.com/stripe-cli>
2. Log in: `stripe login`
3. Forward events to your local app (leave this running in a second terminal):
   ```bash
   stripe listen --forward-to 127.0.0.1:5000/webhooks/stripe
   ```
4. It prints a signing secret starting with `whsec_`. Put it in `STRIPE_WEBHOOK_SECRET` in `.env` and restart the app.

**If webhook forwarding is not running, payments will complete on Stripe's side but the order will stay "Awaiting payment" in this app**, because nothing confirms it. This is by design.

### Make a test payment

1. Register or log in, add items, go to **Cart → Checkout → Pay securely with Stripe**.
2. On Stripe's page use a test card from Stripe's official list: <https://docs.stripe.com/testing> (always check that page for current numbers; use any future expiry date and any CVC).
3. After paying you return to the success page. Within a few seconds the webhook arrives and the order becomes **Paid**, stock is reduced and your cart is cleared.

`stripe trigger checkout.session.completed` sends a generic event that does not belong to any ShopSphere order, so it is acknowledged but changes nothing. Use a real test checkout instead.

## Going live

Only do this when you are ready to accept real money.

1. Complete Stripe account activation/verification and confirm your account can charge in your chosen currency.
2. Deploy the app somewhere with **HTTPS** (GitHub hosts source code only; it does not run this app). Use a production server such as gunicorn/waitress rather than `python run.py`, and a database suited to production.
3. Set environment variables on the server: `FLASK_ENV=production`, a strong `SECRET_KEY`, `BASE_URL=https://your-domain`, `STRIPE_SECRET_KEY=sk_live_...`.
4. In the Stripe dashboard (live mode) add a webhook endpoint `https://your-domain/webhooks/stripe` listening for `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed` and `checkout.session.expired`. Copy its signing secret into `STRIPE_WEBHOOK_SECRET`.
5. Run a small real payment end to end and confirm the order turns Paid before announcing anything.

## Architecture

```
Browser → route (app/routes) → service (app/services) → model/database (app/models) → Jinja template → response
```

Routes stay short: they read the request, call a service, and render or redirect. Services hold the rules.

**Checkout and webhook flow**

1. `POST /checkout/create-session`: the server re-reads the cart from the database, re-checks active status and stock, and computes totals from database prices in integer minor units (paise/cents). Browser-sent amounts are ignored.
2. A **pending** Order plus OrderItem snapshots (name, unit price, quantity) are saved.
3. A Stripe Checkout Session is created with those snapshot line items, `client_reference_id` and metadata pointing at the order; its ID is stored on the order. The shopper is redirected (HTTP 303) to Stripe.
4. Stripe sends a signed webhook to `POST /webhooks/stripe` (exempt from CSRF; protected by signature verification instead).
5. The signature is verified with the SDK. Each event ID is stored in a unique table, so a repeated event is ignored. The order is marked paid only if the session ID, currency, amount and `payment_status == "paid"` all match the order.
6. Inside the same transaction, stock is reduced once and the bought items are removed from the user's cart.

Webhook response codes: `200` handled or ignored, `400` bad payload or signature, `503` webhook secret not configured, `500` unexpected failure (Stripe retries).

## Security notes and limitations

- Passwords hashed with Werkzeug; CSRF on all forms and state-changing routes; POST for mutations; safe `next` redirects; Jinja auto-escaping; SQLAlchemy ORM; security headers including a Content-Security-Policy. No card data is ever received or stored.
- **No rate limiting or account lockout** on login. **No email verification, password reset, or social login.** There is no admin dashboard: manage products via `app/seed_data.py` or the database.
- **Stock:** stock is checked at checkout and deducted once when payment is confirmed (no reservation). If two people buy the last item at the same time, the second payment can arrive when stock is gone. The order is still marked paid, stock is clamped at zero and `Order.review_note` records the shortfall so you can refund in the Stripe dashboard. There is no automatic refund.
- Abandoned checkouts leave "Awaiting payment" orders until Stripe's `checkout.session.expired` event (about 24 hours) marks them expired.
- No shipping or tax calculation. One currency per shop.
- SQLite is fine for coursework, not for heavy production traffic.
- Order and payment amounts shown in test mode are not real charges; the checkout page and footer say so.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Payments are not set up yet" | `STRIPE_SECRET_KEY` is missing or empty in `.env`; restart after editing. |
| Order stays "Awaiting payment" | Webhook not reaching the app: run `stripe listen ...`, set `STRIPE_WEBHOOK_SECRET`, restart. |
| Webhook returns 400 | Wrong `whsec_` secret (the CLI secret differs from the dashboard endpoint secret) or the body was modified. |
| Webhook returns 503 | `STRIPE_WEBHOOK_SECRET` is empty. |
| Stripe says currency not supported | Choose a currency your account supports; reset `instance/` and re-seed. |
| Logged out on every restart | `SECRET_KEY` is not set; set it in `.env`. |
| `Address already in use` (port 5000) | Close the other program, or change the port in `run.py`. |
| Database errors after code changes | Stop the app, delete `instance/`, start again (this deletes local data). |
| `pip install` fails | Upgrade pip (`python -m pip install --upgrade pip`) and confirm Python is 3.11+. |
| PowerShell blocks activation | `Set-ExecutionPolicy -Scope Process Bypass`, then activate again. |

## GitHub

```bash
git init
git add .
git commit -m "Initial commit: ShopSphere"
git branch -M main
git remote add origin <YOUR-REPOSITORY-URL>
git push -u origin main
```

Create the empty repository on GitHub first and paste its URL. `.env`, the virtual environment and the local database are git-ignored. Publishing the source on GitHub is not the same as deploying the site.

## Verification status

Automated tests (`python -m pytest`) cover registration/login, protected routes, catalogue, cart rules, server-side totals, order isolation between users, and webhook signature, idempotency and validation. All Stripe API calls are mocked and no test touches the network. A live Stripe account was **not** used, so real Stripe Checkout and Stripe CLI forwarding are untested here.
