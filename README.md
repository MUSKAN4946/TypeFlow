# TypeFlow ⌨️

![Tests](https://github.com/MUSKAN4946/TypeFlow/actions/workflows/tests.yml/badge.svg)

A modern typing platform with live WPM tracking, code typing in four languages, multiplayer races, achievements, leaderboards and an installable PWA. Built with Python (FastAPI).

**🔗 Live demo:** https://typeflow-6x1m.onrender.com

![Landing](docs/screenshots/landing.png)

## Features

**Practice**
- **5 modes:** Time (15, 30, 60 or 120 seconds), Goal (word count), Paragraph, Code and a Daily Challenge
- **Code typing in 4 languages:** Python, JavaScript, SQL and HTML, each with its own leaderboard
- **Live analytics:** WPM, raw speed, accuracy, consistency, a result graph and a list of your weakest keys
- **Typing sounds:** four synthesized sound styles (Web Audio API, no audio files), volume control and a separate wrong-key sound
- Dark and light themes, fully responsive, with a bottom tab bar on phones and a Backspace button on touch screens

**Community**
- **Multiplayer race:** create a room, invite up to 3 friends and race on the same text with live progress bars (WebSockets)
- **Leaderboards:** all time, last 30 days and last 7 days, plus a friends-only view
- **Friends:** send and accept friend requests
- **Achievements:** 14 badges (speed, streaks, test counts, daily challenges, code languages) with progress bars
- **Profile:** personal bests, progress chart, GitHub-style activity heatmap and streaks

**Accounts and security**
- Email and password signup with bcrypt hashing and JWT sessions
- **Email verification** and **forgot / reset password** through single-use, expiring tokens
- Account settings: change name, change password, delete account
- Rate limiting on login, signup, password checks and friend requests, plus security headers
- **Admin panel:** user search, block / unblock, reset scores and delete accounts

**Platform**
- Installable **PWA** with offline support
- **Docker** and docker-compose (app + PostgreSQL)
- **GitHub Actions** runs the pytest suite and a Docker health check on every push

## Screenshots

| Practice | Result |
|---|---|
| ![Practice](docs/screenshots/practice.png) | ![Result](docs/screenshots/result.png) |

| Profile | Leaderboard |
|---|---|
| ![Profile](docs/screenshots/profile.png) | ![Leaderboard](docs/screenshots/leaderboard.png) |

| Race | Friends |
|---|---|
| ![Race](docs/screenshots/race.png) | ![Friends](docs/screenshots/friends.png) |

![Achievements](docs/screenshots/badges.png)

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| Database | SQLAlchemy ORM, SQLite (local), PostgreSQL on Neon (production) |
| Auth | bcrypt password hashing, JWT |
| Real-time | WebSockets (multiplayer race rooms) |
| Email | Brevo HTTP API (password reset and verification) |
| Frontend | HTML, CSS, vanilla JavaScript, Chart.js, Web Audio API |
| PWA | Web App Manifest, Service Worker |
| Containers | Docker, Docker Compose |
| CI | GitHub Actions (pytest and a Docker build with a health check) |
| Deploy | Render (app), Neon (database) |

## Run locally

```bash
git clone https://github.com/MUSKAN4946/TypeFlow.git
cd TypeFlow
python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000

Without a mail service configured, verification and reset links are printed in the terminal, so every feature can be tried locally.

### Run with Docker

```bash
docker compose up --build
```

Open http://localhost:8000. This starts the app together with a PostgreSQL database.

### Environment variables

| Name | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | Database connection string | local SQLite file |
| `SECRET_KEY` | JWT signing key (required in production) | dev key |
| `PUBLIC_URL` | Base URL used in email links | `http://127.0.0.1:8000` |
| `BREVO_API_KEY` | Brevo API key for sending email | not set |
| `MAIL_FROM` | Verified sender address in Brevo | not set |
| `ADMIN_EMAILS` | Comma-separated emails of admins (must be verified) | no admins |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite covers auth, results, leaderboards, friends, rate limiting, password reset, email verification, the admin panel and the WebSocket race. It runs automatically on every push through GitHub Actions.

## API overview

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/signup` | Create account and send a verification email |
| POST | `/api/login` | Log in, returns a JWT |
| GET / PATCH | `/api/me` | Current user / update display name (auth) |
| POST | `/api/change-password` | Change password (auth) |
| POST | `/api/delete-account` | Delete account and data (auth) |
| POST | `/api/forgot-password` | Email a reset link (same answer for unknown emails) |
| POST | `/api/reset-password` | Set a new password with a reset token |
| POST | `/api/send-verification` | Send a verification email (auth) |
| POST | `/api/verify-email` | Verify an email with a token |
| POST | `/api/results` | Save a test result (auth) |
| GET | `/api/profile` | Stats, history, activity and badges (auth) |
| GET | `/api/leaderboard` | Top typists by mode, option, period and scope |
| POST | `/api/friends/request` | Send a friend request by email (auth) |
| GET | `/api/friends` | Friends and pending requests (auth) |
| POST | `/api/friends/{id}/accept` | Accept a request (auth) |
| DELETE | `/api/friends/{id}` | Remove a friend or decline a request (auth) |
| WS | `/ws/race` | Multiplayer race rooms |
| GET / POST / DELETE | `/api/admin/...` | Admin-only user management |

Interactive docs are available at `/docs`.

## Design notes

- **Server-authoritative race:** the server owns the room state, picks the text, clamps reported progress to a believable speed and calculates WPM and placings itself.
- **No user enumeration:** the friend-request and forgot-password endpoints give the same response whether or not an email is registered, and both are rate limited.
- **Hashed single-use tokens:** reset and verification tokens are random, stored only as SHA-256 hashes, expire quickly and are delivered in the URL fragment so they stay out of server logs. Links are built from `PUBLIC_URL`, not from the request's Host header.
- **Admin identity:** admins are defined by an environment variable and must have a verified email, so nobody can become admin by registering an address first. Non-admins get a 404 on admin endpoints.
- **Badges are derived data:** achievements are computed from saved results on each request, so there is no extra table to keep in sync.
- **WebSocket auth:** the JWT is sent in the first message instead of the URL, so it never lands in server logs.
- **Sounds without files:** typing sounds are synthesized with the Web Audio API, which keeps the app small and offline-friendly.

## Known limitations

- The rate limiter and race rooms live in memory, so they assume a single server instance. Scaling out would need Redis.
- Old login tokens stay valid until they expire after a password reset.
- Admin actions are logged to the server log only; a database audit table would be the next step.
- Emails sent from a free address can land in the spam folder; a verified domain would fix that.
- Race results are not saved to profiles yet.

## Author

**Muskan Verma**, B.Tech CSE (AI), 4th year