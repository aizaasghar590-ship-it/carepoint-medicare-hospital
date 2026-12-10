import os
import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timezone, timedelta
from typing import Any
from pathlib import Path

from fastapi.responses import FileResponse

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Integer, String, create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be configured in the hosting provider's private environment settings")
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

class RecordPayload(BaseModel):
    record: dict[str, Any]


app = FastAPI(title="AizaCare Hospital Management System API", version="3.0.0")

# Authentication foundation: passwords are scrypt-hashed and API access uses signed,
# expiring bearer tokens. Set JWT_SECRET_KEY and bootstrap credentials as deployment
# environment variables; never place secrets in source control.
TOKEN_SECRET = os.getenv("JWT_SECRET_KEY", "")
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "8"))
bearer_scheme = HTTPBearer(auto_error=False)
VALID_ROLES = {"Super Admin", "Admin", "Doctor", "Nurse", "Receptionist", "Pharmacist", "Lab Technician"}

class LoginInput(BaseModel):
    username: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=256)

class UserCreateInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    username: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=256)
    role: str
    info: str = ""
    specialty: str | None = None
    experience: str | None = None
    room: str | None = None
    status: str = "Available"

def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

def _b64d(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return "scrypt$" + _b64e(salt) + "$" + _b64e(derived)

def _password_verify(password: str, stored: str) -> bool:
    try:
        scheme, salt_text, hash_text = stored.split("$", 2)
        if scheme != "scrypt":
            return False
        candidate = _password_hash(password, _b64d(salt_text)).split("$", 2)[2]
        return hmac.compare_digest(candidate, hash_text)
    except (ValueError, TypeError):
        return False

def _issue_token(user: dict) -> str:
    if len(TOKEN_SECRET) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured on this server")
    now = datetime.now(timezone.utc)
    header = _b64e(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64e(json.dumps({
        "sub": user["id"], "username": user["username"], "role": user["role"],
        "iat": int(now.timestamp()), "exp": int((now + timedelta(hours=TOKEN_TTL_HOURS)).timestamp())
    }, separators=(",", ":")).encode())
    message = f"{header}.{payload}"
    signature = _b64e(hmac.new(TOKEN_SECRET.encode(), message.encode(), hashlib.sha256).digest())
    return f"{message}.{signature}"

def _current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> dict:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Sign in required", headers={"WWW-Authenticate": "Bearer"})
    if len(TOKEN_SECRET) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    try:
        header, payload, signature = credentials.credentials.split(".")
        message = f"{header}.{payload}"
        expected = _b64e(hmac.new(TOKEN_SECRET.encode(), message.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        claims = json.loads(_b64d(payload))
        if int(claims["exp"]) <= int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("expired")
        with SessionLocal() as db:
            row = db.get(HospitalUser, str(claims["sub"]))
            if not row:
                raise ValueError("user")
            return {"id": row.id, "username": row.username, "role": row.role, **{
                k: v for k, v in row.data.items() if k in {"name", "info"}
            }}
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session", headers={"WWW-Authenticate": "Bearer"}) from exc

def _require_roles(*roles: str):
    def checker(user: dict = Depends(_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Your account role cannot perform this action")
        return user
    return checker

@app.post("/api/auth/login")
def login(credentials: LoginInput):
    username = credentials.username.strip().lower()
    with SessionLocal() as db:
        row = db.scalar(select(HospitalUser).where(HospitalUser.username == username))
        if not row or not _password_verify(credentials.password, str(row.data.get("password_hash", ""))):
            raise HTTPException(status_code=401, detail="Incorrect username or password")
        user = {"id": row.id, "name": row.data.get("name", ""), "username": row.username,
                "role": row.role, "info": row.data.get("info", "")}
        return {"access_token": _issue_token(user), "token_type": "bearer", "user": user}

@app.get("/api/auth/me")
def auth_me(user: dict = Depends(_current_user)):
    return {"user": user}

@app.post("/api/users")
def create_user(payload: UserCreateInput, actor: dict = Depends(_require_roles("Super Admin", "Admin"))):
    role = payload.role.strip()
    if role not in VALID_ROLES or (actor["role"] == "Admin" and role in {"Super Admin", "Admin"}):
        raise HTTPException(status_code=403, detail="This role cannot be assigned by your account")
    username = payload.username.strip().lower()
    with SessionLocal() as db:
        if db.scalar(select(HospitalUser).where(HospitalUser.username == username)):
            raise HTTPException(status_code=409, detail="Username already exists")
        user_id = "USR-" + secrets.token_hex(8).upper()
        data = {"name": payload.name.strip(), "username": username, "role": role,
                "info": payload.info, "password_hash": _password_hash(payload.password)}
        db.add(HospitalUser(id=user_id, username=username, role=role, data=data))
        if role == "Doctor":
            doctor_data = {
                "id": "DOC-" + secrets.token_hex(6).upper(),
                "name": data["name"] if data["name"].startswith("Dr.") else "Dr. " + data["name"],
                "specialty": payload.specialty or "General",
                "exp": payload.experience or "Not specified",
                "rating": "New",
                "status": payload.status,
                "room": payload.room or "Not assigned",
                "username": username,
            }
            db.add(Doctor(id=doctor_data["id"], name=doctor_data["name"],
                          specialty=doctor_data["specialty"], data=doctor_data))
            snapshot = db.get(SharedState, 1)
            if snapshot:
                updated = dict(snapshot.payload)
                updated["doctors"] = [*updated.get("doctors", []), doctor_data]
                snapshot.payload = updated
                snapshot.updated_at = datetime.now(timezone.utc)
            else:
                db.add(SharedState(id=1, payload={
                    "patients": [], "doctors": [doctor_data], "reports": [],
                    "appointments": [], "beds": [], "activities": []
                }, updated_at=datetime.now(timezone.utc)))
        db.commit()
        return {"created": True, "user": {"id": user_id, "name": data["name"],
                "username": username, "role": role, "info": payload.info}}

allowed_origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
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
        # Bootstrap the first administrator only from private deployment variables.
        bootstrap_user = os.getenv("BOOTSTRAP_ADMIN_USERNAME", "").strip().lower()
        bootstrap_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
        if bootstrap_user and bootstrap_password:
            if len(bootstrap_password) < 12:
                raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters")
            with SessionLocal() as db:
                existing = db.scalar(select(HospitalUser).where(HospitalUser.username == bootstrap_user))
                if not existing:
                    data = {
                        "name": os.getenv("BOOTSTRAP_ADMIN_NAME", "Hospital Super Admin"),
                        "username": bootstrap_user,
                        "role": "Super Admin",
                        "info": "Initial system administrator",
                        "password_hash": _password_hash(bootstrap_password),
                    }
                    db.add(HospitalUser(
                        id="USR-" + secrets.token_hex(8).upper(),
                        username=bootstrap_user,
                        role="Super Admin",
                        data=data,
                    ))
                    db.commit()
    except SQLAlchemyError as exc:
        raise RuntimeError("PostgreSQL connection failed. Check DATABASE_URL and database credentials.") from exc


SITE_FILE = Path(__file__).resolve().parents[2] / "index.html"


@app.get("/", include_in_schema=False)
def serve_frontend():
    # Serve the unchanged AIZABEELA UI and API from one origin on Render.
    return FileResponse(SITE_FILE)


@app.get("/api")
def root():
    return {"message": "AizaCare HMS API", "version": "3.0.0", "docs": "/docs"}


@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return {"status": "ok", "database": "connected"}
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database connection failed") from exc


@app.get("/api/state")
def get_state(user: dict = Depends(_current_user)):
    with SessionLocal() as db:
        row = db.get(SharedState, 1)
        # Never seed a live database from browser-side sample records.
        state = dict(row.payload) if row else {
            "patients": [], "doctors": [], "reports": [],
            "appointments": [], "beds": [], "activities": []
        }
        state["currentUser"] = user
        if user["role"] in {"Super Admin", "Admin"}:
            state["users"] = [
                {"id": item.id, "name": item.data.get("name", ""), "username": item.username,
                 "role": item.role, "info": item.data.get("info", "")}
                for item in db.scalars(select(HospitalUser).order_by(HospitalUser.username)).all()
            ]
        else:
            state["users"] = []
        if user["role"] in {"Receptionist", "Nurse"}:
            state["reports"] = []
        if user["role"] == "Doctor":
            doctor = next((d for d in db.scalars(select(Doctor)).all()
                           if d.data.get("username") == user["username"]), None)
            if doctor:
                state["patients"] = [p for p in state.get("patients", []) if p.get("doctor") == doctor.name]
                state["reports"] = [r for r in state.get("reports", []) if r.get("doctor") == doctor.name]
                state["appointments"] = [a for a in state.get("appointments", []) if a.get("doctor") == doctor.name]
            else:
                state["patients"], state["reports"], state["appointments"] = [], [], []
        if user["role"] in {"Pharmacist", "Lab Technician"}:
            for key in ("patients", "doctors", "reports", "appointments", "beds"):
                state[key] = []
        return {"state": state, "updated_at": row.updated_at if row else None}


def _doctor_id_for_name(db, name: str | None):
    if not name:
        return None
    doctor = db.scalar(select(Doctor).where(Doctor.name == name))
    return doctor.id if doctor else None


@app.put("/api/state")
def save_state(payload: StatePayload, user: dict = Depends(_require_roles("Super Admin", "Admin"))):
    """Merge submitted records by ID. Never clear whole tables from a browser snapshot."""
    state = payload.model_dump()
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        try:
            doctors_by_name = {}
            for item in state["doctors"]:
                did = str(item.get("id") or ("DOC-" + secrets.token_hex(6).upper()))
                name = str(item.get("name") or "Unnamed doctor")
                row = db.get(Doctor, did)
                if row:
                    row.name = name
                    row.specialty = item.get("specialty") or item.get("department")
                    row.data = item
                else:
                    db.add(Doctor(id=did, name=name,
                                  specialty=item.get("specialty") or item.get("department"), data=item))
                doctors_by_name[name] = did
            db.flush()

            for item in state["patients"]:
                pid = str(item.get("id") or ("PAT-" + secrets.token_hex(6).upper()))
                row = db.get(Patient, pid)
                data = item
                values = {"name": str(item.get("name") or "Unnamed patient"),
                          "doctor_id": doctors_by_name.get(item.get("doctor")) or _doctor_id_for_name(db, item.get("doctor")),
                          "status": item.get("status"), "data": data}
                if row:
                    for key, value in values.items():
                        setattr(row, key, value)
                else:
                    db.add(Patient(id=pid, **values))
            db.flush()

            for item in state["appointments"]:
                aid = str(item.get("id") or ("APT-" + secrets.token_hex(6).upper()))
                row = db.get(Appointment, aid)
                values = {"patient_id": item.get("patientId") or item.get("patient_id"),
                          "doctor_id": doctors_by_name.get(item.get("doctor")) or _doctor_id_for_name(db, item.get("doctor")),
                          "appointment_date": str(item.get("date") or item.get("appointmentDate") or ""),
                          "status": item.get("status"), "data": item}
                if row:
                    for key, value in values.items():
                        setattr(row, key, value)
                else:
                    db.add(Appointment(id=aid, **values))

            for item in state["reports"]:
                rid = str(item.get("id") or ("RPT-" + secrets.token_hex(6).upper()))
                row = db.get(ClinicalReport, rid)
                values = {"patient_id": item.get("patientId") or item.get("patient_id"),
                          "doctor_id": doctors_by_name.get(item.get("doctor")) or _doctor_id_for_name(db, item.get("doctor")),
                          "data": item}
                if row:
                    for key, value in values.items():
                        setattr(row, key, value)
                else:
                    db.add(ClinicalReport(id=rid, **values))

            for item in state["beds"]:
                bid = str(item.get("id") or ("BED-" + secrets.token_hex(6).upper()))
                row = db.get(Bed, bid)
                values = {"ward": item.get("ward"), "status": item.get("status"), "data": item}
                if row:
                    for key, value in values.items():
                        setattr(row, key, value)
                else:
                    db.add(Bed(id=bid, **values))

            for item in state["activities"]:
                aid = str(item.get("id") or ("LOG-" + secrets.token_hex(6).upper()))
                row = db.get(ActivityLog, aid)
                values = {"created_at": str(item.get("created_at") or item.get("time") or ""), "data": item}
                if row:
                    for key, value in values.items():
                        setattr(row, key, value)
                else:
                    db.add(ActivityLog(id=aid, **values))

            snapshot = {key: state[key] for key in ("patients", "doctors", "reports", "appointments", "beds", "activities")}
            snapshot["currentUser"] = {"id": user["id"], "role": user["role"]}
            row = db.get(SharedState, 1)
            if row:
                row.payload = snapshot
                row.updated_at = now
            else:
                db.add(SharedState(id=1, payload=snapshot, updated_at=now))
            db.commit()
            return {"saved": True, "mode": "merge", "updated_at": now.isoformat()}
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="Could not save records to PostgreSQL") from exc

@app.get("/api/patients")
def list_patients(user: dict = Depends(_current_user)):
    allowed = {"Super Admin", "Admin", "Doctor", "Nurse", "Receptionist"}
    if user["role"] not in allowed:
        raise HTTPException(status_code=403, detail="Your role cannot view patient records")
    with SessionLocal() as db:
        records = [p.data for p in db.scalars(select(Patient).order_by(Patient.name)).all()]
        if user["role"] == "Receptionist":
            safe_fields = {"id", "name", "age", "gender", "doctor", "ward", "status", "demo"}
            return [{key: value for key, value in record.items() if key in safe_fields} for record in records]
        if user["role"] == "Doctor":
            doctor = next((d for d in db.scalars(select(Doctor)).all()
                           if d.data.get("username") == user["username"]), None)
            return [record for record in records if doctor and record.get("doctor") == doctor.name]
        return records


@app.post("/api/patients")
def create_patient(patient: PatientInput, user: dict = Depends(_require_roles("Super Admin", "Admin", "Receptionist"))):
    with SessionLocal() as db:
        if db.get(Patient, patient.id):
            raise HTTPException(status_code=409, detail="Patient ID already exists")
        data = patient.model_dump()
        doctor_id = _doctor_id_for_name(db, patient.doctor)
        if patient.doctor and not doctor_id:
            raise HTTPException(status_code=422, detail="Selected doctor does not exist in the hospital directory")
        db.add(Patient(id=patient.id, name=patient.name, doctor_id=doctor_id, status=patient.status, data=data))
        snapshot = db.get(SharedState, 1)
        if snapshot:
            updated = dict(snapshot.payload)
            updated["patients"] = [data, *updated.get("patients", [])]
            snapshot.payload = updated
            snapshot.updated_at = datetime.now(timezone.utc)
        else:
            db.add(SharedState(id=1, payload={
                "patients": [data], "doctors": [], "reports": [],
                "appointments": [], "beds": [], "activities": []
            }, updated_at=datetime.now(timezone.utc)))
        db.commit()
        return {"created": True, "patient": data}


@app.post("/api/appointments")
def create_appointment(payload: RecordPayload, user: dict = Depends(_require_roles("Super Admin", "Admin", "Receptionist"))):
    record = dict(payload.record)
    record_id = str(record.get("id") or ("APT-" + secrets.token_hex(6).upper()))
    record["id"] = record_id
    with SessionLocal() as db:
        patient_name = str(record.get("patient") or "")
        patient = db.scalar(select(Patient).where(Patient.name == patient_name))
        db.add(Appointment(
            id=record_id,
            patient_id=patient.id if patient else None,
            doctor_id=_doctor_id_for_name(db, record.get("doctor")),
            appointment_date=str(record.get("date") or ""),
            status=str(record.get("status") or "Confirmed"),
            data=record,
        ))
        snapshot = db.get(SharedState, 1)
        if snapshot:
            updated = dict(snapshot.payload)
            updated["appointments"] = [record, *updated.get("appointments", [])]
            snapshot.payload = updated
            snapshot.updated_at = datetime.now(timezone.utc)
        else:
            db.add(SharedState(id=1, payload={
                "patients": [], "doctors": [], "reports": [], "appointments": [record],
                "beds": [], "activities": []
            }, updated_at=datetime.now(timezone.utc)))
        db.commit()
    return {"created": True, "appointment": record}


@app.post("/api/reports")
def create_report(payload: RecordPayload, user: dict = Depends(_require_roles("Super Admin", "Admin", "Doctor"))):
    record = dict(payload.record)
    with SessionLocal() as db:
        if user["role"] == "Doctor":
            doctor = next((d for d in db.scalars(select(Doctor)).all()
                           if d.data.get("username") == user["username"]), None)
            if not doctor:
                raise HTTPException(status_code=403, detail="Your account is not linked to a doctor profile")
            record["doctor"] = doctor.name
        patient_name = str(record.get("patient") or "")
        patient_id = record.get("patientId")
        patient = db.get(Patient, str(patient_id)) if patient_id else db.scalar(
            select(Patient).where(Patient.name == patient_name)
        )
        if not patient:
            raise HTTPException(status_code=404, detail="Patient record not found")
        if user["role"] == "Doctor":
            doctor = next((d for d in db.scalars(select(Doctor)).all()
                           if d.data.get("username") == user["username"]), None)
            if not doctor or patient.doctor_id != doctor.id:
                raise HTTPException(status_code=403, detail="You can only create reports for your assigned patients")
        record["patient"] = patient.name
        record["patientId"] = patient.id
        record_id = str(record.get("id") or ("RPT-" + secrets.token_hex(6).upper()))
        record["id"] = record_id
        db.add(ClinicalReport(
            id=record_id, patient_id=patient.id,
            doctor_id=_doctor_id_for_name(db, record.get("doctor")), data=record
        ))
        snapshot = db.get(SharedState, 1)
        if snapshot:
            updated = dict(snapshot.payload)
            updated["reports"] = [record, *updated.get("reports", [])]
            snapshot.payload = updated
            snapshot.updated_at = datetime.now(timezone.utc)
        else:
            db.add(SharedState(id=1, payload={
                "patients": [], "doctors": [], "reports": [record], "appointments": [],
                "beds": [], "activities": []
            }, updated_at=datetime.now(timezone.utc)))
        db.commit()
    return {"created": True, "report": record}


@app.get("/api/doctors")
def list_doctors(user: dict = Depends(_current_user)):
    if user["role"] in {"Pharmacist", "Lab Technician"}:
        raise HTTPException(status_code=403, detail="Your role cannot view the doctor directory")
    with SessionLocal() as db:
        return [d.data for d in db.scalars(select(Doctor).order_by(Doctor.name)).all()]


@app.get("/api/appointments")
def list_appointments(user: dict = Depends(_current_user)):
    if user["role"] in {"Pharmacist", "Lab Technician"}:
        raise HTTPException(status_code=403, detail="Your role cannot view appointments")
    with SessionLocal() as db:
        records = [a.data for a in db.scalars(select(Appointment).order_by(Appointment.appointment_date)).all()]
        if user["role"] == "Doctor":
            doctor = next((d for d in db.scalars(select(Doctor)).all()
                           if d.data.get("username") == user["username"]), None)
            return [record for record in records if doctor and record.get("doctor") == doctor.name]
        return records
