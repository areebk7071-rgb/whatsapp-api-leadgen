import os

from dotenv import load_dotenv

load_dotenv()

from enum import Enum
from typing import List, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import (
    Column,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    func,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker


app = FastAPI(
    title="WhatsApp Lead Capture & Nurturing API",
    description="API for capturing and managing WhatsApp leads (SQLite persistence).",
    version="0.2.0",
)


# --- Database + WhatsApp config ---

DATABASE_URL = "sqlite:///./leads.db"

WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "change-me")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# --- Models (Pydantic + SQLAlchemy) ---


class LeadStatus(str, Enum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    WON = "won"
    LOST = "lost"


class LeadBase(BaseModel):
    name: Optional[str] = None
    phone: str
    source: Optional[str] = None  # e.g. 'fb_ad', 'landing_page'
    notes: Optional[str] = None


class LeadCreate(LeadBase):
    pass


class LeadUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[LeadStatus] = None
    notes: Optional[str] = None


class Lead(LeadBase):
    id: int
    status: LeadStatus
    class Config:
        from_attributes = True


class MessageDirection(str, Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class Message(BaseModel):
    id: int
    lead_id: int
    direction: MessageDirection
    text: str
    class Config:
        from_attributes = True


class MessageCreate(BaseModel):
    direction: MessageDirection
    text: str


# --- SQLAlchemy ORM models ---


class LeadModel(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    phone = Column(String(64), nullable=False, unique=False, index=True)
    source = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(SAEnum(LeadStatus), nullable=False, default=LeadStatus.NEW)

    messages = relationship("MessageModel", back_populates="lead", cascade="all, delete-orphan")


class MessageModel(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    direction = Column(SAEnum(MessageDirection), nullable=False)
    text = Column(Text, nullable=False)

    lead = relationship("LeadModel", back_populates="messages")


# Create tables on startup (for simple local dev)
Base.metadata.create_all(bind=engine)


# --- Basic health/home endpoint ---

@app.get("/")
def read_root(db: Session = Depends(get_db)):
    total_leads = db.query(LeadModel).count()
    return {
        "message": "WhatsApp Lead Capture & Nurturing API",
        "total_leads": total_leads,
        "whatsapp_webhook_configured": bool(
            WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID
        ),
    }


# --- Analytics endpoints ---


@app.get("/analytics/summary")
def analytics_summary(db: Session = Depends(get_db)):
    """Simple aggregate stats about leads."""
    total_leads = db.query(func.count(LeadModel.id)).scalar() or 0

    # Counts by status
    counts_by_status = {}
    for status in LeadStatus:
        count = (
            db.query(func.count(LeadModel.id))
            .filter(LeadModel.status == status)
            .scalar()
            or 0
        )
        counts_by_status[status.value] = count

    # Counts by source (null -> "unknown")
    rows = (
        db.query(LeadModel.source, func.count(LeadModel.id))
        .group_by(LeadModel.source)
        .all()
    )
    counts_by_source = {
        (source if source is not None else "unknown"): count for source, count in rows
    }

    return {
        "total_leads": total_leads,
        "by_status": counts_by_status,
        "by_source": counts_by_source,
    }


# --- Simple HTML dashboard ---


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    return """
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8" />
  <title>Lead Dashboard</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 20px; }
    h1 { margin-bottom: 0.2rem; }
    .section { margin-top: 1.5rem; }
    table { border-collapse: collapse; width: 100%; max-width: 800px; }
    th, td { border: 1px solid #ddd; padding: 8px; font-size: 14px; }
    th { background: #f4f4f4; text-align: left; }
    code { background: #f5f5f5; padding: 2px 4px; border-radius: 4px; }
  </style>
</head>
<body>
  <h1>WhatsApp Leads Dashboard</h1>
  <p>Simple view of leads and analytics from the API.</p>

  <div class="section">
    <h2>Summary</h2>
    <pre id="summary">Loading...</pre>
  </div>

  <div class="section">
    <h2>Leads</h2>
    <table id="leads-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Name</th>
          <th>Phone</th>
          <th>Source</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody></tbody>
    </table>
  </div>

  <script>
    async function loadSummary() {
      const res = await fetch("/analytics/summary");
      const data = await res.json();
      document.getElementById("summary").textContent = JSON.stringify(data, null, 2);
    }

    async function loadLeads() {
      const res = await fetch("/leads");
      const leads = await res.json();
      const tbody = document.querySelector("#leads-table tbody");
      tbody.innerHTML = "";
      for (const lead of leads) {
        const tr = document.createElement("tr");
        tr.innerHTML = `
          <td>${lead.id}</td>
          <td>${lead.name ?? ""}</td>
          <td>${lead.phone}</td>
          <td>${lead.source ?? ""}</td>
          <td>${lead.status}</td>
        `;
        tbody.appendChild(tr);
      }
    }

    loadSummary();
    loadLeads();
    setInterval(() => { loadSummary(); loadLeads(); }, 10000);
  </script>
</body>
</html>
"""


# --- Lead endpoints ---

@app.post("/leads", response_model=Lead)
def create_lead(payload: LeadCreate, db: Session = Depends(get_db)):
    obj = LeadModel(
        name=payload.name,
        phone=payload.phone,
        source=payload.source,
        notes=payload.notes,
        status=LeadStatus.NEW,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@app.get("/leads", response_model=List[Lead])
def list_leads(status: Optional[LeadStatus] = None, db: Session = Depends(get_db)):
    query = db.query(LeadModel)
    if status:
        query = query.filter(LeadModel.status == status)
    return query.order_by(LeadModel.id.desc()).all()


@app.get("/leads/{lead_id}", response_model=Lead)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(LeadModel).filter(LeadModel.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


@app.patch("/leads/{lead_id}", response_model=Lead)
def update_lead(lead_id: int, payload: LeadUpdate, db: Session = Depends(get_db)):
    lead = db.query(LeadModel).filter(LeadModel.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(lead, field, value)

    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


# --- Message endpoints (simple conversation log) ---

@app.post("/leads/{lead_id}/messages", response_model=Message)
def add_message(lead_id: int, payload: MessageCreate, db: Session = Depends(get_db)):
    lead = db.query(LeadModel).filter(LeadModel.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    obj = MessageModel(
        lead_id=lead_id,
        direction=payload.direction,
        text=payload.text,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@app.get("/leads/{lead_id}/messages", response_model=List[Message])
def list_messages(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(LeadModel).filter(LeadModel.id == lead_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return (
        db.query(MessageModel)
        .filter(MessageModel.lead_id == lead_id)
        .order_by(MessageModel.id.asc())
        .all()
    )


# --- WhatsApp Cloud API webhook ---


@app.get("/webhooks/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
):
    """
    Verification endpoint for WhatsApp Cloud API.
    Meta will call this with hub.mode, hub.verify_token, hub.challenge.
    """
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        return Response(content=hub_challenge or "", media_type="text/plain")
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request, db: Session = Depends(get_db)):
    """
    WhatsApp Cloud API webhook handler.
    Expects the standard 'entry -> changes -> value -> messages' structure.
    """
    body = await request.json()

    entries = body.get("entry", [])
    for entry in entries:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            messages = value.get("messages", [])
            contacts = value.get("contacts", [])

            if not messages:
                continue

            msg = messages[0]
            from_phone = msg.get("from")
            text = msg.get("text", {}).get("body", "")

            if not from_phone or text is None:
                continue

            contact_name = None
            if contacts:
                profile = contacts[0].get("profile", {})
                contact_name = profile.get("name")

            # Find or create lead
            lead = (
                db.query(LeadModel)
                .filter(LeadModel.phone == from_phone)
                .order_by(LeadModel.id.desc())
                .first()
            )

            if lead is None:
                lead = LeadModel(
                    name=contact_name,
                    phone=from_phone,
                    source="whatsapp_inbound",
                    notes=None,
                    status=LeadStatus.NEW,
                )
                db.add(lead)
                db.commit()
                db.refresh(lead)

            # Store inbound message
            msg_obj = MessageModel(
                lead_id=lead.id,
                direction=MessageDirection.INBOUND,
                text=text,
            )
            db.add(msg_obj)
            db.commit()

            # Optional auto-reply if credentials configured
            if WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID:
                try:
                    await send_whatsapp_text(
                        to_phone=from_phone,
                        body=(
                            "Thanks for reaching out! "
                            "We received your message and will reply soon."
                        ),
                    )
                except Exception:
                    # In a real app, log this
                    pass

    return {"status": "received"}


async def send_whatsapp_text(to_phone: str, body: str) -> None:
    """
    Send a simple text message via WhatsApp Cloud API.
    Requires WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID to be set.
    """
    if not (WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID):
        raise RuntimeError("WhatsApp credentials not configured")

    url = f"https://graph.facebook.com/v20.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": body},
    }

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
