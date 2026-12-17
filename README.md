# GRIDGUARD AI — Intelligent Electricity Theft & Abnormal Usage Monitor

**GRIDGUARD AI** is a full-stack utility monitoring and revenue-assurance platform built with **React, Tailwind CSS, FastAPI, Scikit-learn / NumPy ML, Firebase (Auth + Cloud Firestore + Hosting), and ESP32 + PZEM-004T IoT architecture**.

> **Important Investigation Policy:** AI anomaly scores are statistical/machine-learning investigation indicators only. Unsupervised models never prove electricity theft; all flagged cases require field inspection before enforcement action.

---

## Architecture Overview

- **Frontend (`frontend/`)**: React 18, Vite, Tailwind CSS (Pearl `#FAFCFB` & Emerald `#059669`), React Router, Recharts, Leaflet (OpenStreetMap), React Hook Form, Zod, Axios, and official `firebase` Web SDK (Auth + Firestore real-time listeners).
- **Backend (`backend/`)**: FastAPI, Pydantic v2, SQLAlchemy Async (`aiosqlite` locally / optional PostgreSQL), PyJWT RS256 verification against Firebase Auth Google JWKS (`securetoken@system.gserviceaccount.com`), optional Cloud Firestore & Identity Toolkit custom-claim REST sync, structured JSON logging, and sliding-window rate limiting.
- **Machine Learning (`backend/app/ml/`)**: `IsolationForest` + optional supervised `RandomForestClassifier` with `joblib` model persistence, version tracking, missing-data validation, and transparent statistical baseline fallback when historical data is insufficient (plus a pure-NumPy Isolation Forest fallback if compiled `scikit-learn` extensions are blocked by OS policy).
- **Simulation Engine (`backend/app/simulation/`)**: Generates realistic residential, commercial, industrial, and agricultural load curves, upstream feeder totals, occasional communication dropouts, and manual anomaly injection (`sudden_spike`, `unexplained_drop`, `night_anomaly`, `feeder_mismatch`, `comm_failure`) strictly tagged `data_source='simulation'`.
- **IoT Hardware (`iot/`)**: ESP32 + PZEM-004T client firmware authenticating via `X-Device-ID` and `X-Device-Key` (HMAC-SHA256 verified) against `POST /api/v1/iot/readings`, strictly tagged `data_source='iot'` and `measurement_type='measured'`.
- **Firebase Rules & Indexes (`firebase/`)**: Role-based Cloud Firestore security rules (`firebase/firestore.rules`), composite indexes (`firebase/firestore.indexes.json`), Realtime Database rules (`firebase/database.rules.json`), and Hosting config (`firebase.json`).

---

## Project Structure

```text
├── .env.example
├── firebase.json
├── vercel.json
├── render.yaml
├── docker-compose.yml
├── firebase/
│   ├── firestore.rules
│   ├── firestore.indexes.json
│   └── database.rules.json
├── backend/
│   ├── requirements.txt
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py
│   │   ├── core/          # Config, Firebase RS256 JWKS auth, RBAC, rate limiter, structured logger
│   │   ├── db/            # SQLAlchemy models, async session, seed bootstrap
│   │   ├── ml/            # Feature extraction, IsolationForest/RF detector, NumPy fallback, trainer
│   │   ├── simulation/    # Simulation engine
│   │   ├── services/      # Ingestion pipeline, Firestore REST sync, audit logs, CSV/PDF generator
│   │   └── api/v1/        # All 13 FastAPI route modules
│   └── tests/             # Pytest suite (Auth/Firebase/RBAC, ML, Simulation, IoT, Modes, Reports)
├── iot/
│   └── esp32_pzem004t_client.ino
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/               # Pages, reusable components, AuthContext, ModeContext, tests
```

---

## Firebase Requirements & Setup

1. **Firebase Project** (free Spark or Blaze plan at https://console.firebase.google.com).
2. **Firebase Authentication**: Enable **Email/Password** sign-in provider in **Build → Authentication → Sign-in method**.
3. **Cloud Firestore**: Create a Firestore database in **Build → Firestore Database**, then deploy rules and indexes:
   ```bash
   npm install -g firebase-tools
   firebase login
   firebase use <your-firebase-project-id>
   firebase deploy --only firestore:rules,firestore:indexes
   ```
4. **Firebase Web App SDK Config** (Project Settings → General → Your Apps → Web App) for `frontend/.env.local`:
   - `VITE_FIREBASE_API_KEY`
   - `VITE_FIREBASE_AUTH_DOMAIN`
   - `VITE_FIREBASE_PROJECT_ID`
   - `VITE_FIREBASE_STORAGE_BUCKET`
   - `VITE_FIREBASE_MESSAGING_SENDER_ID`
   - `VITE_FIREBASE_APP_ID`
5. **Firebase Service Account Key** (Project Settings → Service Accounts → Generate New Private Key) for backend `.env`:
   - `FIREBASE_PROJECT_ID=<your-firebase-project-id>`
   - `FIREBASE_SERVICE_ACCOUNT_JSON=/path/to/serviceAccountKey.json` (server-side ONLY; never commit or expose to frontend)
   - `FIREBASE_FIRESTORE_SYNC_ENABLED=true`
6. **Role Assignment**: First-time Firebase sign-ups default to `Viewer`. Promote Admins/Operators/Inspectors via the backend Admin Settings UI (which syncs Firebase Auth Custom Claims `{ role }` when the service account is configured) or via `profiles` in the database.

---

## Environment Variables

Copy `.env.example` to `.env` (for backend) and `frontend/.env.example` to `frontend/.env.local` (for frontend).

| Variable | Side | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Backend | Local SQLite (`sqlite+aiosqlite:///./gridguard_local.db`) or external Postgres URI |
| `FIREBASE_PROJECT_ID` | Backend | Enables Firebase RS256 ID token verification against Google JWKS |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Backend | Server-only Service Account JSON path/string for Firestore sync & custom claims |
| `FIREBASE_FIRESTORE_SYNC_ENABLED` | Backend | `true` to mirror live telemetry, alerts, anomalies, and role updates to Firestore |
| `LOCAL_JWT_SECRET` | Backend | Signing key for local demo accounts when `ALLOW_LOCAL_DEMO_AUTH=true` |
| `ALLOW_LOCAL_DEMO_AUTH` | Backend | `true` for local dev evaluation; set `false` in production |
| `IOT_DEVICE_HMAC_PEPPER` | Backend | Server secret pepper used when hashing ESP32 `X-Device-Key` tokens |
| `VITE_API_BASE_URL` | Frontend | FastAPI base URL (e.g., `http://127.0.0.1:8000/api/v1`) |
| `VITE_FIREBASE_*` | Frontend | Public Firebase Web SDK config keys (`API_KEY`, `AUTH_DOMAIN`, `PROJECT_ID`, etc.) |

---

## Local Development Commands

### 1. Start the Backend (FastAPI)

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs are available at `http://127.0.0.1:8000/docs`.

### 2. Start the Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### Demo Roles (when `ALLOW_LOCAL_DEMO_AUTH=true` and `FIREBASE_PROJECT_ID` is empty)
- **Admin:** `admin@gridguard.ai` / `GridGuardAdmin!2026`
- **Operator:** `operator@gridguard.ai` / `GridGuardOper!2026`
- **Inspector:** `inspector@gridguard.ai` / `GridGuardInsp!2026`
- **Viewer:** `viewer@gridguard.ai` / `GridGuardView!2026`

---

## Running Tests

### Backend Tests (`pytest`)
```bash
cd backend
pytest -v
```

### Frontend Tests (`vitest`) & Production Build
```bash
cd frontend
npm test
npm run build
```

---

## Deployment

- **Frontend (Firebase Hosting or Vercel):** `firebase deploy --only hosting` using `firebase.json` (or `vercel.json`).
- **Backend (Render / Docker / Cloud Run):** Uses `render.yaml` or `backend/Dockerfile`. Set `APP_ENV=production`, `ALLOW_LOCAL_DEMO_AUTH=false`, `CORS_ORIGINS`, `DATABASE_URL`, `FIREBASE_PROJECT_ID`, `FIREBASE_SERVICE_ACCOUNT_JSON`, and `IOT_DEVICE_HMAC_PEPPER`.
