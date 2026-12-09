# AIZABEELA Hospital Management System

The original AIZABEELA frontend design is retained. The same HTML interface is served by FastAPI on Render, with PostgreSQL persistence through the configured database.

## Project components

- Frontend: original `index.html` design and existing dashboard pages.
- Backend: FastAPI in `backend/app/main.py`.
- Database: PostgreSQL; tables include users, doctors, patients, appointments, clinical reports, beds, activity logs, and a shared state snapshot.
- Demo content: 50 fictional extra patients and four operational insight cards. These are sample/demo records, not real patient data or clinical advice.
- Roles: Super Admin, Admin, Doctor, Receptionist. Pharmacist and Lab Technician are not in the agreed scope.

## Deploy full-stack app

1. Open the repository in Render and choose **New + → Blueprint**.
2. Select this GitHub repository. Render reads the root `render.yaml` and proposes one FastAPI web service plus a PostgreSQL database.
3. Review the resources and click **Apply**. Wait for the database and web service to finish provisioning.
4. Open the web service URL. The root page serves the original AIZABEELA frontend; `/health` checks the database connection and `/docs` shows the API.

The frontend automatically uses the same-origin FastAPI service on Render. On GitHub Pages it remains a static preview and stores changes only in that browser.

## Local Windows setup

1. Install Python 3.10+ and PostgreSQL, then create a database named `aizabeela_hms`.
2. In `backend`, install dependencies: `pip install -r requirements.txt`.
3. Set `DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/aizabeela_hms`.
4. Run: `uvicorn app.main:app --reload` from the backend directory.
5. Open `http://127.0.0.1:8000`.

## Important limitations

This is an academic demonstration. The current sample login is not secure authentication and server-side role authorization/password hashing are not implemented. Do not enter real patient information. Before any real clinic/hospital use, add secure authentication, role-based authorization, audit controls, encrypted backups, privacy compliance, and professional security review. Free hosting/database plans can have limits or expiry; check the provider's current terms.
