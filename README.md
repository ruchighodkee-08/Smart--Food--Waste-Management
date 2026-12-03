# Smart Food Waste Management System

Flask + SQLite platform connecting restaurants (donors) with NGOs (receivers).

## Local setup
```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env  (then set SECRET_KEY)
flask --app wsgi init-db          # optional: DB is also auto-created on startup
flask --app wsgi run              # open http://127.0.0.1:5000
```
Production-style: `gunicorn -c gunicorn.conf.py wsgi:app`

## Tests
```bash
python -m pytest -q
```
Tests use a temporary SQLite database.

## Deploy (Render)
1. Push to GitHub, create a Blueprint on Render from `render.yaml` (persistent disk needs a paid plan).
2. SECRET_KEY is auto-generated; DATABASE_PATH=/var/data/app.db lives on the persistent disk.
3. SQLite = single instance only (do not scale to multiple instances). gunicorn uses 1 worker + 4 threads.

## Schema changes
Add a new file `app/migrations/002_xxx.sql`; it is applied automatically on next start.

## Notes
- Pickup address/phone are visible only to the NGO that claimed the donation.
- Times are server-local time (no timezone conversion).
- Bootstrap/Icons load from CDN, so internet is needed in the browser.
- Login/register are rate limited (10/min/IP, in-memory).
