# Hyperlocal Service Booking and Smart Worker Recommendation with Real-Time Chat

## Shared demo database

On Vercel, the app defaults to `/tmp/hyperlocal.db` and loads the named sample workers from `database/demo.sqlite3` on startup. Other hosts can enable this with `USE_DEMO_DATABASE=1`. Set `USE_DEMO_DATABASE=0` to disable it. Sample profile changes are overwritten on startup while this setting is enabled.

Vercel temporary storage can disappear or differ between function instances. It is suitable for displaying demo profiles, but bookings, accounts and chat require a persistent database and a deployment architecture that supports it. For persistent SQLite, use a host with a persistent disk and set `DATABASE_PATH` to a file on that disk.

The demo database includes a default local administrator account. Use a separate database and configure your administrator credentials for a public production deployment.

`database/demo.sqlite3` contains the schema and ten sample workers. The local `instance/` folder remains ignored because it may contain private account and booking records. The demo database can be regenerated with `python create_demo_database.py` when the destination does not already exist.

To use the demo in PowerShell, copy it to a new local database before starting Flask. If `instance/hyperlocal.db` already exists, keep it or back it up first.

```powershell
New-Item -ItemType Directory -Force instance
Copy-Item database/demo.sqlite3 instance/hyperlocal.db
python app.py
```

## Login portals

## Homepage languages

To populate the sample worker listings, run `python seed_workers.py` after installing dependencies. This adds Bala, Sarathi, Ram, Mano, Pradeep, Roshan, Abi, Dharan, Dharshine, and Karthi without duplicating existing demo records. Their example data is intended for local demonstrations.

Use the Language menu to choose English, Tamil, Hindi, or Malayalam. Flask-Babel selects the locale from the session or browser preferences. Homepage and navigation translations are in `translations.py`. Other screens retain English text where translations have not been added.

Install the updated dependencies with `python -m pip install -r requirements.txt` and restart Flask with `python app.py`.

The homepage offers customer and worker login portals. Each accepts the registered email or mobile number, checks the account role, and opens the appropriate dashboard. Register a mobile number to enable mobile login. Admins use the Admin link.

Password recovery sends a link valid for 30 minutes. Configure `SMTP_HOST`, `SMTP_PORT` (default 587), `MAIL_FROM`, and optionally `SMTP_USER` and `SMTP_PASSWORD`. The SMTP server must support STARTTLS. Set `PUBLIC_BASE_URL` to the application origin and a persistent random `SECRET_KEY` to keep reset links valid across restarts.

For customer Google sign-in, set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` from a Google OAuth web application. Register the exact callback URL `PUBLIC_BASE_URL/auth/google/callback` with Google. The button becomes active when both credentials are configured. Use HTTPS for a hosted deployment.

A responsive local services marketplace built with HTML, CSS, vanilla JavaScript, Flask, and SQLite. Customers find nearby professionals, estimate costs, request a time slot, coordinate through booking chat, and review completed work. Workers manage profiles, publish availability on a monthly calendar, and verify service completion with a customer code. Admins can inspect users and moderate booking states.

## Run locally

Requirements: Python 3.10 or newer and pip.

1. Open a terminal in this project directory.
2. Create and activate a virtual environment:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   On macOS/Linux use `python3 -m venv .venv` and `source .venv/bin/activate`.

3. Install dependencies and start the server:

   ```powershell
   python -m pip install -r requirements.txt
   python app.py
   ```

4. Visit [http://127.0.0.1:5000](http://127.0.0.1:5000). SQLite creates itself at `instance/hyperlocal.db` on first launch.

The first launch creates an administrator account: `admin@local.test` / `Admin123!`. Set the `ADMIN_PASSWORD` environment variable before first launch to choose a different initial password. Set a long random `SECRET_KEY` before deployment. The local development server is not intended for public production hosting; use a production WSGI server and HTTPS for deployment.

## Try the application

1. Create a worker account, enter one or more comma separated skills, a neighborhood and hourly rate.
2. In the worker dashboard, publish one or more future date/time slots using the monthly calendar. Click the × on a slot to remove it if it has no active bookings. Edit your profile to change your services, location, rate, and booking availability.
3. Create a customer account, then browse or filter workers by service and neighborhood.
4. Book a matching worker. Select a published slot or enter a start time, then set the estimated duration. The dialog calculates the estimated cost from the hourly rate. The saved booking retains the rate at request time.
5. The worker can accept or decline the request and exchange messages. To complete an accepted job, the worker requests a code. The customer refreshes their dashboard and shares the six digit code after the service. The worker enters it to complete the booking. Codes expire after 15 minutes and allow five attempts.
6. The customer can leave a 1–5 star review after completion. Average ratings appear on worker cards and influence recommendations. Declined and cancelled bookings offer alternative workers at the requested time.
7. Sign in with the admin account to review account and booking summaries and update booking status.

## Recommendation behavior

The discovery list filters worker skills by selected category and worker location by the entered neighborhood text. An optional date and time filter finds workers with a free hour. Matches are ordered by booking availability, average review rating, and fewer active jobs. A booking must fit entirely within a published slot and cannot overlap another active booking. Skill and neighborhood matching use text matching. Location search does not calculate geographic distance.

## Files

- `app.py` — Flask application, routes, role checks, SQLite schema, password hashing, booking and review rules, recommendation query, and JSON chat endpoint.
- `templates/base.html` — Shared page shell, navigation, flash notices, and footer.
- `templates/index.html` — Landing page, service filters, worker cards, booking dialog, and local-pro signup callout.
- `templates/auth.html` — Customer and worker registration plus login forms.
- `templates/dashboard.html` — Customer booking list and review form; worker availability calendar, booking actions, and chat dialog.
- `templates/admin.html` — Marketplace counts, account list, and booking status controls.
- `templates/profile.html` — Worker profile editing.
- `templates/worker.html` — Public worker details, published slots, and reviews.
- `templates/error.html` — Friendly 403 and 404 pages.
- `static/style.css` — Responsive design system and page styling.
- `static/app.js` — Registration role toggle, booking dialog, chat polling/sending, and safe text rendering.
- `requirements.txt` — Python package dependencies.
- `.gitignore` — Excludes local database, virtual environment, Python cache, and secrets.

## Data and security notes

Passwords use Werkzeug’s adaptive password hashes. SQL values are parameterized, protected routes check roles, forms use CSRF tokens, and SQLite foreign keys are enabled. Completion codes are derived using the application secret and expire after 15 minutes. The database is excluded from version control. Set a persistent, random `SECRET_KEY` for deployment because the default key is generated at startup. Before internet deployment, configure HTTPS, secure session cookies, rate limiting, and a production server. Set a strong `ADMIN_PASSWORD` before creating the database and remove the demo credential hint for public use.
