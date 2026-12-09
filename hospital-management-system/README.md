# AizaCare Hospital Management System

A responsive hospital management system demonstration interface with a FastAPI + PostgreSQL persistence backend.

## Frontend
The GitHub Pages-ready frontend is `index.html`. It opens in demo mode using browser local storage until a backend URL is configured. To connect a hosted API, define `window.HMS_API_URL` before the application script in `index.html` with your HTTPS API base URL.

## Backend setup (Windows)
1. Install Python 3.10+ and PostgreSQL.
2. Create a PostgreSQL database named `aizabeela_hms`.
3. Copy `backend/.env.example` to `backend/.env` and set your PostgreSQL password in `DATABASE_URL`.
4. Run `backend/run_backend.bat`.
5. Check `http://127.0.0.1:8000/health` and API docs at `/docs`.

Set the deployed backend URL as `window.HMS_API_URL` in the frontend and restrict CORS to the website domain before public use.

## Important
GitHub Pages hosts static frontend files only. It does not run FastAPI or PostgreSQL. A separate backend and database host must be configured for shared, persistent multi-device data. This is an academic demonstration; do not enter real patient information. Authentication, role-based access control, audit logging, backups, HTTPS backend hosting, and privacy/security review are required before any real clinical use.
