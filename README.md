# NutriTrack

A mobile-first nutrition tracking app with an AI coach. Log real food from the USDA nutrition database, track calories and macros against a calculated daily target, and get grounded, safety-conscious guidance from an LLM that only reasons over your actual logged data — never invented numbers.

Built as a hands-on backend/full-stack project to get real experience with authentication, relational database design, external API integration, and LLM-grounded coaching — with every line understood, not generated wholesale.

## What it does

1. Create an account and complete your profile (age, weight, height, activity level, goal).
2. Get a real, calculated daily calorie and macro target (Mifflin-St Jeor BMR/TDEE formula), with a built-in safety floor so no user is ever given an unsafely low target.
3. Search real foods from USDA's FoodData Central database and log what you eat, by weight, per meal.
4. See a live calorie ring and macro breakdown for the day.
5. Ask the AI coach to "explain my day" or ask free-form nutrition questions — answers are grounded entirely in your real logged data and real RDA reference values, with pre-computed averages and percentages (the model is explicitly forbidden from doing its own arithmetic).
6. Install it to your phone's home screen as a PWA — no app store needed.

## Architecture

```
[Phone/Browser: installable PWA]
        │
        ▼
[FastAPI Backend]
        │
   ┌────┴──────────────────────────────┐
   ▼                                    ▼
[Auth]                            [Nutrition Engine]
   │                                    │
   ├─ JWT-based (HTTPBearer)            ├─ USDA FoodData Central (cached in DB)
   ├─ bcrypt password hashing           ├─ Mifflin-St Jeor BMR/TDEE calculator
   └─ Per-user data isolation           ├─ RDA reference table (NIH ODS)
                                        └─ Groq LLM (grounded coaching, pre-computed math only)
        │
        ▼
[PostgreSQL — Neon, persistent, production]
[SQLite — local dev default]
```

### Why this stack

- **FastAPI** — async support, automatic validation via Pydantic, built-in interactive docs.
- **SQLAlchemy + environment-aware database URL** — the same codebase runs against SQLite locally (zero setup) and PostgreSQL in production (via Neon's free tier), switched purely by a `DATABASE_URL` environment variable. This was a deliberate architectural decision: Render's free hosting tier does not guarantee persistent local disk storage, so SQLite alone would risk silently losing all user data on a redeploy. Moving to a separately-hosted database was the correct fix, not a workaround.
- **USDA FoodData Central** — real, free, public nutrition data. Every calorie and nutrient value shown to the user comes from this dataset, never from the LLM.
- **Groq (LLM coaching)** — fast, free-tier hosted inference. Used exclusively for natural-language explanation of data that's already been computed in Python — the model is explicitly instructed never to perform arithmetic itself (a real bug caught during development: early versions let the model average and divide numbers on its own, which is unreliable at scale for a health-adjacent feature).
- **PWA, not native mobile** — a deliberate scope decision. A true native app (React Native/Flutter) is a multi-week undertaking on its own; a PWA gives genuine installability, a home-screen icon, and full-screen mobile use within the project's realistic timeline.

## Project structure

```
NutriTrack/
├── app/
│   ├── main.py                 # FastAPI app, routes, schemas
│   ├── core/
│   │   ├── config.py            # Environment-loaded settings (fails loudly if secrets are missing)
│   │   └── database.py          # SQLAlchemy engine, environment-aware (SQLite/Postgres)
│   ├── models/
│   │   └── models.py            # User, SavedFood, FoodLogEntry (snapshot-safe historical logging)
│   └── services/
│       ├── auth_service.py      # Password hashing, JWT issuance/verification
│       ├── food_service.py      # USDA integration, caching, nutrient extraction
│       ├── nutrition_service.py # BMR/TDEE calculation, safety floor
│       └── llm_service.py       # Grounded prompt construction, Groq calls
├── static/
│   ├── index.html               # Full mobile-first PWA frontend
│   ├── manifest.json            # PWA install manifest
│   └── icon-192.png / icon-512.png
├── .env                         # Secrets (gitignored)
├── .gitignore
└── requirements.txt
```

## Setup

### Prerequisites
- Python 3.10+
- A free [USDA FoodData Central](https://fdc.nal.usda.gov) API key
- A free [Groq](https://console.groq.com) API key
- (For production) A free [Neon](https://neon.tech) PostgreSQL database

### Installation

```bash
git clone <your-repo-url>
cd NutriTrack

python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

### Environment variables

Create a `.env` file in the project root:

```
JWT_SECRET_KEY=a-long-random-string   # generate with: python -c "import secrets; print(secrets.token_hex(32))"
USDA_API_KEY=your_usda_key
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-20b

# Optional — omit to use local SQLite automatically
DATABASE_URL=postgresql://user:password@host/dbname?sslmode=require
```

### Run locally

```bash
uvicorn app.main:app --reload
```

Visit `http://127.0.0.1:8000/` for the app, or `http://127.0.0.1:8000/docs` for interactive API documentation.

## Deployment

Hosted on **Render** (free web service tier) with the database on **Neon** (free PostgreSQL tier) — deliberately separated so app restarts/redeploys never risk user data, since Render's free tier does not persist local disk storage.

Environment variables are set directly in Render's dashboard, never committed to source control.

## API overview

| Method | Path | Description |
|---|---|---|
| `POST` | `/signup` | Create an account |
| `POST` | `/login` | Get a JWT |
| `GET` | `/me` | Current user info |
| `PATCH` | `/me/profile` | Update profile (weight, height, goal, username, etc.) |
| `GET` | `/me/targets` | Calculated BMR/TDEE/calorie target |
| `GET` | `/foods/search?query=` | Search USDA foods, relevance-sorted |
| `GET` | `/foods/{usda_id}` | Full nutrition facts (cached after first fetch) |
| `POST` | `/logs` | Log a food entry (snapshotted values, not live references) |
| `GET` | `/logs/today` | Today's entries and totals |
| `POST` | `/me/explain-today` | AI explanation of today's log |
| `POST` | `/me/ask` | Free-form nutrition question, grounded in last 7 days of logs |

All endpoints except `/signup` and `/login` require a `Bearer` JWT.

## Design decisions worth knowing

- **Food log entries snapshot their nutrition values at the time of logging**, rather than only referencing the cached food record. If a cached USDA entry is later corrected, past logs remain historically accurate instead of silently changing — the same principle as an invoice recording a price at time of purchase.
- **The LLM never performs arithmetic.** Every average, percentage, and comparison to RDA values is pre-computed in Python and handed to the model as a stated fact. This was a real bug found during testing — early prompts let the model sum and divide numbers itself, which produced incorrect results under scrutiny.
- **A hard-coded minimum safe calorie floor** (1500 kcal male / 1200 kcal female) is applied in the calculator itself, not left to the LLM to catch after the fact — the system is safe by construction for the most common real risk (an aggressive deficit producing a dangerously low target).
- **The AI coach has explicit, hard scope and safety boundaries**: no diagnosing, no prescribing supplement dosages, mandatory redirection to a real doctor/dietitian on signs of disordered eating or extreme restriction, and a strict "general education only" framing enforced in the system prompt.
- **Search results are relevance-sorted**, prioritizing generic/home-cooked entries (USDA Survey/FNDDS data) over branded commercial products, since the former better match how most people actually log everyday meals.

## Known limitations

- USDA's dataset is US-centric; regional and home-cooked dishes from other cuisines are inconsistently represented. A curated "common foods" list is a planned addition, not yet built.
- No conversation memory in the AI coach beyond the last 7 days of logs — each question is answered fresh, without a running chat history stored server-side.
- Some USDA food IDs returned by search do not resolve on detail lookup (a gap in USDA's own data); the app handles this gracefully rather than crashing, but the food simply can't be logged.
- No push notifications yet (PWA supports this on Android; iOS support is more limited).

## Roadmap

- [ ] Curated list of common regional foods with better relevance
- [ ] Conversation history for the AI coach
- [ ] Weight-over-time tracking (currently only current weight is stored)
- [ ] Push notification reminders / streaks

## Author

Built by [Your Name] as a hands-on project to gain real experience with authentication, relational database design, external API integration, and safety-conscious LLM application design — every line written and understood, not generated wholesale.