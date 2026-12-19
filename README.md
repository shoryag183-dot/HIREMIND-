# HIREMIND AI — Intelligent Recruitment Platform

A React + Vite frontend, Firebase Authentication/Firestore/Storage, and FastAPI backend. Includes job management, candidate records, PDF/DOCX/TXT resume text extraction, job-description matching, interview-question generation, and job-ad generation.

## Requirements
- Node.js 20+
- Python 3.10+
- A Firebase project with Email/Password Authentication, Firestore Database, and Storage enabled
- Optional: an OpenAI-compatible API key for AI-powered screening and generation. Without a key, screening uses a basic keyword-matching fallback and Job Studio returns editable templates.

## 1. Frontend setup
1. Extract this ZIP.
2. Copy `.env.example` to `.env` in the project root (same folder as `package.json`).
3. Fill the `VITE_FIREBASE_*` values from Firebase Console → Project settings → Your apps → Web app.
4. Keep `VITE_API_BASE_URL=http://127.0.0.1:8000` for local backend use.
5. Run:
   ```bash
   npm install
   npm run dev
   ```

## 2. Firebase setup
- Authentication → Sign-in method → enable Email/Password.
- Firestore Database → create database.
- Storage → get started.
- Firestore Rules → publish the included `firestore.rules`.
- Storage Rules (Firebase Console → Storage → Rules):
  ```
  rules_version = '2';
  service firebase.storage {
    match /b/{bucket}/o {
      match /users/{userId}/{allPaths=**} {
        allow read, write: if request.auth != null && request.auth.uid == userId;
      }
    }
  }
  ```

## 3. Backend setup
Open a second terminal:
```bash
cd backend
python -m venv .venv
```
Windows PowerShell:
```powershell
.venv\Scripts\Activate.ps1
```
Windows CMD:
```cmd
.venv\Scripts\activate
```
Then:
```bash
pip install -r requirements.txt
```
Copy `backend/.env.example` to `backend/.env`. Set `AI_API_KEY`, `AI_PROVIDER`, `AI_BASE_URL`, and `AI_MODEL` if using an OpenAI-compatible provider. Keep the key only in `backend/.env`, never in frontend `.env` or any `VITE_` variable. Start:
```bash
uvicorn main:app --reload --port 8000
```

## 4. Build check
In the project root:
```bash
npm run build
```

## Notes
- The Firebase browser API key is part of normal Firebase web-app configuration; protect the project with Authentication, Firestore/Storage rules, and API-key HTTP-referrer/API restrictions.
- AI matching is advisory. Do not score protected traits (age, gender, caste, religion, disability, photo, etc.). Missing information should be treated as unknown, not an automatic negative. HR must verify results and make all final decisions.
- The backend currently uses an OpenAI-compatible `/chat/completions` endpoint. Other providers must expose a compatible API or require a small adapter change.
- Local fallback mode is intentionally basic and is not a substitute for a proper AI assessment.
