# TypeFlow ⌨️
![Tests](https://github.com/MUSKAN4946/TypeFlow/actions/workflows/tests.yml/badge.svg)


A fast, modern typing speed test with live WPM tracking, Python code practice, daily challenges, leaderboards and an installable PWA. Built with Python (FastAPI).

**🔗 Live demo:** https://typeflow-6x1m.onrender.com

![Landing](docs/screenshots/landing.png)

## Features

- **4 practice modes:** Sprint (timed), Goal (word count), Paragraph and Code typing
- **Daily Challenge:** one shared paragraph per day with its own leaderboard
- **Live analytics:** WPM, raw speed, accuracy, consistency, and a result graph
- **Weak key insights:** shows which keys you miss most
- **Accounts:** email + password signup/login with bcrypt hashing and JWT sessions
- **Profile:** personal bests, progress chart, GitHub-style activity heatmap and streaks
- **Leaderboard:** top typists per mode with a podium view
- **Dark / Light theme** and fully responsive UI
- **Account settings:** change display name, change password and permanently delete your account
- **Typing sounds:** four synthesized sound styles (Web Audio API, no audio files), volume control and a separate wrong-key sound
- **Security:** rate limiting on login, signup and password checks, security headers, and a production secret-key check
- **Achievements:** 14 badges (speed, streaks, test counts, daily challenges, code languages) with progress bars
- **Weekly and monthly leaderboards** in addition to all-time rankings
- **Code typing in 4 languages:** Python, JavaScript, SQL and HTML, each with its own leaderboard
- **Installable PWA** with offline support
- **Friends:** send and accept friend requests, plus a friends-only leaderboard
- **Multiplayer race:** create a room, invite up to 3 friends and race on the same text with live progress bars (WebSockets)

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
| Frontend | HTML, CSS, vanilla JavaScript, Chart.js |
| PWA | Web App Manifest, Service Worker |
| CI | GitHub Actions (pytest and a Docker build with a health check on every push) |
| Containers | Docker, Docker Compose (app + PostgreSQL) |
| Deploy | Render (app), Neon (database) |
| Real-time | WebSockets (multiplayer race rooms) |

## Run locally


### Run with Docker

```bash
docker compose up --build
```

Open http://localhost:8000. This starts the app together with a PostgreSQL database.



```bash
git clone https://github.com/MUSKAN4946/TypeFlow.git
cd TypeFlow
python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000

### Environment variables

| Name | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | Database connection string | local SQLite file |
| `SECRET_KEY` | JWT signing key | dev key (change in production) |

## API overview

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/signup` | Create account |
| POST | `/api/login` | Log in, returns JWT |
| GET | `/api/me` | Current user |
| POST | `/api/results` | Save a test result (auth) |
| GET | `/api/profile` | Stats, history, activity (auth) |
| GET | `/api/leaderboard` | Top typists by mode, option, period (`all`, `month`, `week`) and scope (`global`, `friends`) |
| PATCH | `/api/me` | Update display name (auth) |
| POST | `/api/change-password` | Change password (auth) |
| POST | `/api/delete-account` | Delete account and results (auth) |
| POST | `/api/friends/request` | Send a friend request by email (auth) |
| GET | `/api/friends` | Friends, incoming and outgoing requests (auth) |
| POST | `/api/friends/{id}/accept` | Accept a request (auth) |
| DELETE | `/api/friends/{id}` | Remove a friend or decline a request (auth) |
| WS | `/ws/race` | Multiplayer race rooms |

Interactive docs are available at `/docs`.

## Tests

Tests run automatically on every push through GitHub Actions.

```bash
pip install -r requirements-dev.txt
pytest
```

## Design notes

- **Server-authoritative race:** the server owns the room state, picks the text, clamps reported progress to a believable speed and calculates WPM and placings itself.
- **No user enumeration:** the friend-request endpoint gives the same response whether or not an email is registered, and it is rate limited.
- **Badges are derived data:** achievements are computed from saved results on each request, so there is no extra table to keep in sync.
- **WebSocket auth:** the JWT is sent in the first message instead of the URL, so it never lands in server logs.
- **Known limits:** rate limiter and race rooms live in memory (single instance). Scaling out would need Redis.


## Author

**Muskan Verma**, B.Tech CSE (AI), 4th year