import os
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/aizabeela_hms")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
app = FastAPI(title="AizaCare Hospital Management System API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

class StatePayload(BaseModel):
    currentUser: dict | None = None
    users: list[dict] = Field(default_factory=list)
    patients: list[dict] = Field(default_factory=list)
    doctors: list[dict] = Field(default_factory=list)
    reports: list[dict] = Field(default_factory=list)
    appointments: list[dict] = Field(default_factory=list)
    beds: list[dict] = Field(default_factory=list)
    activities: list[dict] = Field(default_factory=list)

@app.on_event("startup")
def create_tables():
    try:
        with engine.begin() as conn:
            conn.execute(text("""CREATE TABLE IF NOT EXISTS hms_shared_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                payload JSONB NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )"""))
    except SQLAlchemyError as exc:
        raise RuntimeError("Cannot connect to PostgreSQL. Check DATABASE_URL and database credentials.") from exc

@app.get("/")
def root():
    return {"message": "AizaCare HMS API is running", "docs": "/docs"}

@app.get("/health")
def health():
    try:
        with engine.connect() as conn: conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database connection failed") from exc

@app.get("/api/state")
def get_state():
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT payload, updated_at FROM hms_shared_state WHERE id = 1")).mappings().first()
        return {"state": row["payload"], "updated_at": row["updated_at"]} if row else {"state": None, "updated_at": None}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Could not read shared database") from exc

@app.put("/api/state")
def save_state(payload: StatePayload):
    try:
        with engine.begin() as conn:
            conn.execute(text("""INSERT INTO hms_shared_state (id, payload, updated_at)
                VALUES (1, CAST(:payload AS JSONB), NOW())
                ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW()"""),
                {"payload": payload.model_dump_json()})
        return {"saved": True, "updated_at": datetime.now(timezone.utc).isoformat()}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Could not save to PostgreSQL") from exc
