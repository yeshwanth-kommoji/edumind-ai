# EduMind AI – Smart Learning Gap Identification Platform

EduMind AI identifies students' learning gaps from assessment CSVs using deterministic Python analytics, detects recurring incorrect answers, generates misconception explanations and targeted quizzes with the Gemini API, and tracks student improvement over time.

## Tech Stack
- **Frontend:** HTML, CSS, JavaScript (hosted with FastAPI)
- **Backend:** Python + FastAPI
- **Auth, Database & Storage:** Firebase Authentication, Cloud Firestore, Firebase Storage
- **AI Engine:** Google Gemini API (`google-genai`)
- **Deployment:** Google Cloud Run (single container)

## Quick Local Run
1. Copy `.env.example` to `.env`.
2. For local demo without Firebase credentials, set `EDUMIND_DEV_AUTH=true` in `.env`.
3. Add your `GEMINI_API_KEY` from Google AI Studio in `.env` to enable Gemini AI insights, explanations, and practice quiz generation.
4. Start the server:
   ```bash
   uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
5. Open `http://127.0.0.1:8000`.
6. Use `sample_data/dbms_assessment.csv` (25 synthetic students, 6 DBMS concepts) on the Faculty Upload page.

## Run Tests
```bash
pytest -v
```

## Cloud Run Deployment
```bash
gcloud run deploy edumind-ai \
  --source . \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated
```
Configure `FIREBASE_PROJECT_ID`, `FIREBASE_STORAGE_BUCKET`, `FIREBASE_WEB_*`, and `GEMINI_API_KEY` as Cloud Run environment variables/secrets (never set `EDUMIND_DEV_AUTH=true` in production).
