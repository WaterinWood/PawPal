# 🐾 PawPal — everything your pet needs, one tap a day

PawPal turns meals, medicines, vaccines and vet visits into a simple daily checklist, then adds the things
pet owners actually wish they had: a transparent **wellness score**, a shareable **pet passport**, a
**sitter link**, a one-tap **lost-pet poster**, and a **Safety Center** that answers
"can my dog eat this?" in two seconds.

**Try it instantly:** start the app and open `/demo` on it, which needs no sign-up. You get a
household with Mochi the Shiba Inu, Luna the senior cat (on thyroid meds and losing weight) and Biscuit the rabbit.

## Signature features

| | Feature | What it does |
|---|---|---|
| ☀️ | **Today** | A per-pet checklist built automatically from the meal plan, medications (once/twice daily, weekly, monthly…), species-specific basics (walks for dogs, litter for cats, hay for rabbits) and due reminders. Tasks are grouped by morning, midday and evening. Progress rings, a **day streak** 🔥 and a little confetti when a pet is done. |
| 🌟 | **Wellness score** | 0–100 from five factors you control: vaccinations, routine consistency, activity vs. a species target, vet check-ups and weight tracking. Each factor is explained, and it suggests the **next best actions** ("Book FVRCP booster: it was due 16 Nov"). |
| 🪪 | **Pet passport** | A public, print-ready page at `/p/<token>` with a QR code. It shows allergies in red, meds, feeding, vaccines, temperament, quirks and one-tap call buttons for the vet and the emergency contact. It never shows your address. The link can be revoked at any time. |
| 🚨 | **Lost mode** | One tap turns the passport into a **LOST poster**: a huge call button, "last seen near…", a note to finders, a QR code, print and WhatsApp share buttons. It also shows a red banner on Today until you tap "home!". |
| 🧳 | **Sitter link** | A private `/s/<token>` page for your sitter, with today's checklist, allergies, quirks and vet details. Their ticks appear on your Today page as "by Sam (sitter)". It's mobile-first and needs no account. |
| 🛟 | **Safety Center** | A live search of 65 foods, plants, medicines and household items, with separate dog and cat verdicts (Safe / Caution / Toxic / Emergency), why, and what to do. There's also a **symptom checker** that triages to "Go to a vet now", "Within 24 h" or "Monitor at home", with species and age rules (e.g. a rabbit not pooping is an emergency). |
| ⚖️ | **Weight trend** | A chart of weigh-ins. It flags changes of ±10% (with a senior-cat note about thyroid and kidney problems). |
| 🎂 | **Human-age & life stage** | Size-aware dog maths, plus cat and rabbit estimates, life-stage chips (Puppy → Senior) and stage-specific tips. Birthdays show up under "Coming up". |

### More features

| | Feature | What it does |
|---|---|---|
| 🩺 | **10-second daily check-in** | Three taps on Today (appetite, energy, poop) build a 4-week heatmap. Alerts appear only for *repeated* patterns ("appetite low 2 of the last 3 days"; a rabbit not eating is urgent straight away). One odd answer never alarms anyone. Answers that swing wildly day to day are treated as unreliable and get a "tap only what you saw" note instead of health alerts. |
| 🧭 | **Each pet's own normal** | After two weeks of check-ins PawPal learns what is normal for *this* pet (a bouncy Shiba's normal is not a senior cat's) and flags a week that is unusual for them, with the numbers behind it ("Normally about 1 day in 6; this week 5 of 6 days"). Weight is compared with the pet's own usual wobble. Each alert asks **What happened?** (vet found a problem, nothing serious, got better, I tapped wrong), so over time you can see which alerts were real. No risk scores, nothing shared between users, and emergency rules always run first. |
| 🏥 | **Find a vet** | Real clinics from OpenStreetMap near you ("Near me") or any area or postcode, with distance, phone, hours, directions and a **Book** button that fills in the appointment form. From the Safety Center it opens in emergency mode, showing clinics listed as open 24 hours. Your own vets are listed first. No API key needed. |
| 🖨️ | **Vet visit report** | A one-page printable summary: 30 days of check-ins, weight chart, meds, allergies, vaccines, history and your **questions for the vet**. |
| 💊 | **Refill tracker** | Enter how many doses you have (one dose = what you give each time) and PawPal works out when they run out, following the real schedule. It warns you on Today, in Coming up and in your calendar. |
| 🥣 | **Nutrition calculator** | Daily calories from the standard formula (RER × life-stage factor) and body-condition score, a treat budget, and grams or cups per meal from your food's calories. |
| 📸 | **Scan a food label or meal plan** | Photograph the bag or a vet's diet sheet. Claude reads it, then plain Python checks the **ingredients against the pet's allergies** and against toxic ingredients, works out the **portion per meal**, compares it with the bag's guide, and adds the meals to Today in one tap. PawPal never saves the photo (the web server may briefly spool a large upload to a temporary file while handling it). |
| ✨ | **Ask PawPal** | An AI chat that knows the pet's records: meds, allergies, weight trend, check-ins and vaccines. It sends emergencies to the vet, never suggests human medicines, respects allergies, and answers in Chinese when the app is set to 中文. Limited to 30 questions per user per day. |
| 📤 | **Social sharing** | Community posts and passports get a share sheet (WhatsApp, Facebook, X, Telegram, LinkedIn, Threads, Email, the phone's own share menu) and a public page with link previews. Posts are only public when the author shares them, and the author can stop sharing at any time. For **Instagram / TikTok stories**, PawPal draws 1080×1920 and 1080×1080 images, including a **LOST pet story** with a call button and QR code. |
| 📆 | **Calendar sync** | A private subscription feed for Google, Apple or Outlook calendars: appointments, boosters (reminded 7 days ahead), medicine run-outs and birthdays. |
| 🏅 | **Achievements** | 12 badges (streaks, check-ins, weigh-ins, passport, sitter…) shown on Today. |
| 📲 | **Installable app (PWA)** | Add PawPal to your phone's home screen. The Safety Center works **offline**. Only the logged-out version of public pages is cached, so nothing personal stays on a shared phone. |
| 🌐 | **中文** | A full Simplified Chinese interface, including the Safety Center, scan results, the sitter page and share cards. To change or add translations, edit the files in `translations/` and run `python translations/build.py`. |

The original modules (health records, appointments, diet log, activity tracking, clinic finder, community feed,
reminders, health monitor, expenses) are all still there and use the new design.

### Switching on the AI features

Ask PawPal and photo scanning use Anthropic's Claude (`claude-opus-5-5`) through the official `anthropic` SDK.
Add `ANTHROPIC_API_KEY=...` to `.env` and restart. Each question or scan sends that pet's records (or the photo) to the
Claude API. If the main model declines a request, a server-side fallback model is tried automatically. Without a key,
these two pages explain how to enable them and everything else works normally.

## Run it

```bash
cd PawPal
python3 -m venv venv && source venv/bin/activate   # first time only
pip install -r requirements.txt
python run.py
```

Then open the address it prints (port 5001 by default; set `PORT` to change it). It also prints a "Phone on Wi-Fi" address so you can try it on your phone.

To refresh the demo data:

```bash
FLASK_APP=run.py flask seed-demo
```

The demo refreshes itself every day anyway, so dates like "booster due in 20 days" stay current.

To see how often alerts fire and what owners said happened afterwards:

```bash
FLASK_APP=run.py flask signals-report
```

### Sharing passports and sitter links

Links and QR codes are built from the address you opened PawPal on. `localhost` only works on your own computer,
so to share them either open PawPal via your network address or set this in `.env`:

```
PUBLIC_BASE_URL=<your https address>
```

## Security

- **CSRF protection** on every form and request (Flask-WTF; the token is added automatically by `_csrf.html`).
- **Secret key**: taken from `SECRET_KEY`. If that's missing or a placeholder, a random key is generated once and kept
  in `instance/secret_key`.
- **Login throttle**: 8 failed attempts per IP/username in 10 minutes, then a short lock-out.
- **Safe redirects** only, plus `nosniff`, `SAMEORIGIN` and referrer-policy headers.
- `python run.py` listens on **localhost only**. `HOST=0.0.0.0 python run.py` exposes it on your Wi-Fi, and then the
  interactive debugger is switched off automatically.

## Deploy

PawPal ships with `wsgi.py`, `gunicorn.conf.py`, a `Dockerfile` and a `Procfile`.

```bash
# any Linux host / VM
pip install -r requirements.txt
gunicorn -c gunicorn.conf.py wsgi:app        # listens on $PORT (default 8000)
```

```bash
# Docker (database, secret key and uploads are kept in volumes)
docker build -t pawpal .
docker run -p 8000:8000 -v pawpal-data:/app/instance -v pawpal-uploads:/app/app/static/uploads \
  -e PUBLIC_BASE_URL=<your https address> -e TRUST_PROXY=1 pawpal
```

Environment variables for production:

| Variable | Why |
|---|---|
| `PUBLIC_BASE_URL` | Your https address, so passport/sitter links, QR codes and calendar feeds work for everyone (also turns on secure cookies) |
| `TRUST_PROXY=1` | When running behind an HTTPS proxy or platform router (Render, Fly.io, Railway, nginx) |
| `SECRET_KEY` | Optional; otherwise one is generated into `instance/` (keep that volume) |
| `ANTHROPIC_API_KEY` | Optional; switches on Ask PawPal and photo scanning |
| `DATABASE_URL` | Defaults to SQLite in `instance/` — fine for a family or a pilot |
| `APP_TIMEZONE` | The household's timezone (e.g. `Asia/Singapore`). Cloud hosts run in UTC; without this, "today" would flip at the wrong hour |
| `CLINIC_SEARCH_COUNTRY`, `PAWPAL_MAP_CENTER`, `OVERPASS_URLS` | Clinic finder: country for place search (default `sg`; empty = anywhere), where the map starts (default central Singapore), and which OpenStreetMap Overpass servers to ask, in order |
| `PAWPAL_DEMO` | `0` turns off the public `/demo` account |
| `PAWPAL_DEMO_AI` | `1` allows AI features in the shared demo (off by default) |
| `PAWPAL_ASSISTANT_DAILY_LIMIT`, `PAWPAL_SCAN_DAILY_LIMIT`, `PAWPAL_GLOBAL_DAILY_LIMIT` | AI budget: questions and scans per user per day, and all AI requests per day (defaults 30 / 10 / 500) |

## Tech

Flask, SQLAlchemy (SQLite), Jinja2 and Bootstrap 5, with a custom design system in `base.html`. QR codes are
rendered server-side with `segno`. All the "smart" parts (routine generation, streaks, wellness score, triage)
are plain, rule-based Python in `app/services/`, with simple statistics for each pet's own normal. They work offline and are easy to read and change.

```
app/
  routes/care.py            Today, Care Hub, passport, sitter link, lost mode, Safety Center, /demo
  services/care_engine.py   routine builder, streaks, wellness score, human age, weight trend, upcoming
  services/safety_data.py   the toxic-items list and symptom-triage rules
  services/demo.py          date-relative demo household
  services/insights.py      check-in patterns, refills, nutrition, achievements, ICS calendar feed
  services/baseline.py      each pet's own normal, unusual-week signals, outcome report
  services/assistant.py     Ask PawPal (Claude) — pet-records context, safety rules, refusal handling
  services/food_scan.py     photo → structured label data (Claude) → allergy/toxin/portion analysis (Python)
  services/share_cards.py   Instagram story / square PNG cards (Pillow)
  routes/share.py           public post pages, share cards
  translations/             zh catalogue (zh_strings.py → build.py → messages.po/.mo)
  models/care.py            care logs, weigh-ins, check-ins, AI usage
  templates/care/           today, hub, passport, sitter, safety, welcome
```

New database columns are added automatically on start-up (`_add_missing_columns` in `app/__init__.py`), so existing
`petcare.db` files keep working.

> The Safety Center gives general guidance compiled from published veterinary sources (ASPCA Animal Poison
> Control, Pet Poison Helpline). It is not a diagnosis. When in doubt, call your vet.
