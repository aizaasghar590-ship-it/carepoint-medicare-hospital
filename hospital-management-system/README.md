# AizaCare Hospital Management System

This project keeps the original AIZABEELA dashboard design and adds a configurable FastAPI + PostgreSQL backend.

## What is included

- Frontend: `index.html` (GitHub Pages static site).
- Backend: FastAPI in `backend/app/main.py`.
- Database: PostgreSQL with related tables: `hms_users`, `hms_doctors`, `hms_patients`, `hms_appointments`, `hms_clinical_reports`, `hms_beds`, `hms_activity_logs`, and `hms_shared_state`.
- Demo dashboard: 50 synthetic patient records and four clearly labelled operational insight cards. Demo records are fictional and are not clinical advice.
- Roles remain within the agreed project scope; Pharmacist and Lab Technician are not included.

## Run the backend locally (Windows)

1. Install Python 3.10+ and PostgreSQL.
2. Create a PostgreSQL database named `aizabeela_hms`.
3. Copy `backend/.env.example` to `backend/.env`.
4. Replace the example database password in `DATABASE_URL`. Never commit your real password.
5. Open a terminal in this folder and run `backend\\run_backend.bat`.
6. Check `http://127.0.0.1:8000/health`. API documentation is at `http://127.0.0.1:8000/docs`.

## Connect the frontend to the API

The frontend preserves local browser storage as a fallback. To enable shared PostgreSQL-backed state, set `window.HMS_API_URL` to the HTTPS base URL of your deployed FastAPI service before the main application script in `index.html`. For local testing, use `http://127.0.0.1:8000`. Set `CORS_ORIGINS` in the backend environment to the exact GitHub Pages origin (for this repository: `https://aizaasghar590-ship-it.github.io`).

The frontend automatically loads `GET /api/state` at startup and sends state updates to `PUT /api/state`. Additional read/create endpoints are available for patients, doctors, and appointments.

## Important deployment and safety notes

GitHub Pages hosts only the frontend. It does not run FastAPI or PostgreSQL. A separate backend host and managed PostgreSQL database still need to be provisioned, configured, and tested before the frontend can use shared data. A successful GitHub Pages deployment therefore does not mean the backend is publicly running.

This is an academic demonstration, not a production clinical system. Do not enter real patient information. The current sample login is not secure authentication. Before any real-world clinical use, implement password hashing, secure authentication and role-based authorization on the server, input validation, audit controls, encrypted backups, HTTPS, privacy compliance, and a professional security review.
