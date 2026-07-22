"""
ORM models: Prospect (input + aggregated research) and EmailDraft (generated
outbound email tied 1:1 to a prospect).
"""

import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    JSON,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Prospect(Base):
    __tablename__ = "prospects"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    title = Column(String(255))
    company = Column(String(255), nullable=False)
    company_website = Column(String(512))
    linkedin_url = Column(String(512))
    contact_email = Column(String(255))

    # Aggregated research output (structured JSON produced by the Research Agent)
    research_summary = Column(Text)
    pain_points = Column(JSON, default=list)
    talking_points = Column(JSON, default=list)
    sources = Column(JSON, default=list)

    status = Column(String(50), default="pending")  # pending|researching|researched|emailed|failed
    error_message = Column(Text)

    batch_job_id = Column(String(64), index=True, nullable=True)

    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(
        DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )

    email_draft = relationship(
        "EmailDraft", back_populates="prospect", uselist=False, cascade="all, delete-orphan"
    )

    def to_dict(self, include_email=True):
        d = {
            "id": self.id,
            "name": self.name,
            "title": self.title,
            "company": self.company,
            "company_website": self.company_website,
            "linkedin_url": self.linkedin_url,
            "contact_email": self.contact_email,
            "research_summary": self.research_summary,
            "pain_points": self.pain_points or [],
            "talking_points": self.talking_points or [],
            "sources": self.sources or [],
            "status": self.status,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_email and self.email_draft:
            d["email_subject"] = self.email_draft.subject
            d["email_body"] = self.email_draft.body
        return d


class EmailDraft(Base):
    __tablename__ = "email_drafts"

    id = Column(Integer, primary_key=True)
    prospect_id = Column(Integer, ForeignKey("prospects.id"), nullable=False, unique=True)
    subject = Column(String(500))
    body = Column(Text)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    prospect = relationship("Prospect", back_populates="email_draft")
