import os
from datetime import datetime, timezone
from typing import Any
from pathlib import Path

from fastapi.responses import FileResponse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Integer, String, create_engine, select, delete
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/aizabeela_hms",
)
# Render provides postgres:// or postgresql://; SQLAlchemy uses the psycopg 3 driver.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class HospitalUser(Base):
    __tablename__ = "hms_users"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    username: Mapped[str | None] = mapped_column(String(120), unique=True)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)


class Doctor(Base):
    __tablename__ = "hms_doctors"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(120))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    patients: Mapped[list["Patient"]] = relationship(back_populates="doctor")


class Patient(Base):
    __tablename__ = "hms_patients"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    doctor_id: Mapped[str | None] = mapped_column(ForeignKey("hms_doctors.id", ondelete="SET NULL"))
    status: Mapped[str | None] = mapped_column(String(40))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    doctor: Mapped[Doctor | None] = relationship(back_populates="patients")


class Appointment(Base):
    __tablename__ = "hms_appointments"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("hms_patients.id", ondelete="SET NULL"))
    doctor_id: Mapped[str | None] = mapped_column(ForeignKey("hms_doctors.id", ondelete="SET NULL"))
    appointment_date: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str | None] = mapped_column(String(40))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)


class ClinicalReport(Base):
    __tablename__ = "hms_clinical_reports"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("hms_patients.id", ondelete="SET NULL"))
    doctor_id: Mapped[str | None] = mapped_column(ForeignKey("hms_doctors.id", ondelete="SET NULL"))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)


class Bed(Base):
    __tablename__ = "hms_beds"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    ward: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str | None] = mapped_column(String(40))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)


class ActivityLog(Base):
    __tablename__ = "hms_activity_logs"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    created_at: Mapped[str | None] = mapped_column(String(80))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)


class SharedState(Base):
    __tablename__ = "hms_shared_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class StatePayload(BaseModel):
    currentUser: dict | None = None
    users: list[dict[str, Any]] = Field(default_factory=list)
    patients: list[dict[str, Any]] = Field(default_factory=list)
    doctors: list[dict[str, Any]] = Field(default_factory=list)
    reports: list[dict[str, Any]] = Field(default_factory=list)
    appointments: list[dict[str, Any]] = Field(default_factory=list)
    beds: list[dict[str, Any]] = Field(default_factory=list)
    activities: list[dict[str, Any]] = Field(default_factory=list)


class PatientInput(BaseModel):
    id: str
    name: str
    age: int | None = None
    gender: str | None = None
    blood: str | None = None
    doctor: str | None = None
    ward: str | None = None
    status: str | None = None
    demo: bool = False


app = FastAPI(title="AizaCare Hospital Management System API", version="2.0.0")
allowed_origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.on_event("startup")
def create_tables():
    try:
        Base.metadata.create_all(bind=engine)
    except SQLAlchemyError as exc:
        raise RuntimeError("PostgreSQL connection failed. Check DATABASE_URL and database credentials.") from exc


SITE_FILE = Path(__file__).resolve().parents[2] / "index.html"


@app.get("/", include_in_schema=False)
def serve_frontend():
    # Serve the unchanged AIZABEELA UI and API from one origin on Render.
    return FileResponse(SITE_FILE)


@app.get("/api")
def root():
    return {"message": "AizaCare HMS API", "version": "2.0.0", "docs": "/docs"}


@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database connection failed") from exc


@app.get("/api/state")
def get_state():
    with SessionLocal() as db:
        row = db.get(SharedState, 1)
        return {"state": row.payload if row else None, "updated_at": row.updated_at if row else None}


def _doctor_id_for_name(db, name: str | None):
    if not name:
        return None
    doctor = db.scalar(select(Doctor).where(Doctor.name == name))
    return doctor.id if doctor else None


def _sync_table(db, model, records, make_row):
    db.execute(delete(model))
    for index, item in enumerate(records):
        row = make_row(item, index)
        db.add(row)


@app.put("/api/state")
def save_state(payload: StatePayload):
    state = payload.model_dump()
    with SessionLocal() as db:
        try:
            # Replace the demo snapshot in one transaction; child tables are cleared before parents.
            for model in (Appointment, ClinicalReport, Patient, Doctor, HospitalUser, Bed, ActivityLog):
                db.execute(delete(model))

            doctors_by_name = {}
            for i, item in enumerate(state["doctors"]):
                did = str(item.get("id") or f"doctor-{i+1}")
                doctor = Doctor(id=did, name=str(item.get("name") or "Unnamed doctor"),
                                specialty=item.get("specialty") or item.get("department"), data=item)
                db.add(doctor)
                doctors_by_name[doctor.name] = did
            db.flush()

            patient_ids = set()
            for i, item in enumerate(state["patients"]):
                pid = str(item.get("id") or f"patient-{i+1}")
                patient_ids.add(pid)
                db.add(Patient(id=pid, name=str(item.get("name") or "Unnamed patient"),
                               doctor_id=doctors_by_name.get(item.get("doctor")),
                               status=item.get("status"), data=item))
            db.flush()

            for i, item in enumerate(state["users"]):
                db.add(HospitalUser(id=str(item.get("id") or f"user-{i+1}"),
                                    username=item.get("username"), role=str(item.get("role") or "Staff"), data=item))
            for i, item in enumerate(state["appointments"]):
                patient_id = item.get("patientId") or item.get("patient_id")
                if patient_id not in patient_ids:
                    patient_id = None
                db.add(Appointment(id=str(item.get("id") or f"appointment-{i+1}"),
                                   patient_id=patient_id,
                                   doctor_id=doctors_by_name.get(item.get("doctor")),
                                   appointment_date=str(item.get("date") or item.get("appointmentDate") or ""),
                                   status=item.get("status"), data=item))
            for i, item in enumerate(state["reports"]):
                patient_id = item.get("patientId") or item.get("patient_id")
                if patient_id not in patient_ids:
                    patient_id = None
                db.add(ClinicalReport(id=str(item.get("id") or f"report-{i+1}"),
                                      patient_id=patient_id,
                                      doctor_id=doctors_by_name.get(item.get("doctor")), data=item))
            for i, item in enumerate(state["beds"]):
                db.add(Bed(id=str(item.get("id") or f"bed-{i+1}"), ward=item.get("ward"),
                           status=item.get("status"), data=item))
            for i, item in enumerate(state["activities"]):
                db.add(ActivityLog(id=str(item.get("id") or f"activity-{i+1}"),
                                   created_at=str(item.get("created_at") or item.get("time") or ""), data=item))

            row = db.get(SharedState, 1)
            if row:
                row.payload = state
                row.updated_at = datetime.now(timezone.utc)
            else:
                db.add(SharedState(id=1, payload=state, updated_at=datetime.now(timezone.utc)))
            db.commit()
            return {"saved": True, "tables_synced": 7, "updated_at": datetime.now(timezone.utc).isoformat()}
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="Could not save to PostgreSQL") from exc


@app.get("/api/patients")
def list_patients():
    with SessionLocal() as db:
        return [p.data for p in db.scalars(select(Patient).order_by(Patient.name)).all()]


@app.post("/api/patients")
def create_patient(patient: PatientInput):
    with SessionLocal() as db:
        if db.get(Patient, patient.id):
            raise HTTPException(status_code=409, detail="Patient ID already exists")
        data = patient.model_dump()
        doctor_id = _doctor_id_for_name(db, patient.doctor)
        db.add(Patient(id=patient.id, name=patient.name, doctor_id=doctor_id, status=patient.status, data=data))
        db.commit()
        return {"created": True, "patient": data}


@app.get("/api/doctors")
def list_doctors():
    with SessionLocal() as db:
        return [d.data for d in db.scalars(select(Doctor).order_by(Doctor.name)).all()]


@app.get("/api/appointments")
def list_appointments():
    with SessionLocal() as db:
        return [a.data for a in db.scalars(select(Appointment).order_by(Appointment.appointment_date)).all()]
