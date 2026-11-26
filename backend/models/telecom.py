"""Tables reserved for telecom-provider features (SMS inbox, call logs).

They are created now so a provider adapter can write into them later without schema
rewrites. Nothing writes to them until a real provider is connected.
"""
import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.base import TimestampMixin, str_enum


class InboundMessage(TimestampMixin, Base):
    __tablename__ = "inbound_messages"
    __table_args__ = (
        UniqueConstraint("provider", "provider_message_id", name="uq_inbound_messages_provider_ref"),
        Index("ix_inbound_messages_number_received", "phone_number_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    phone_number_id: Mapped[int] = mapped_column(ForeignKey("phone_numbers.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    sender: Mapped[str] = mapped_column(String(64), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_message_id: Mapped[str] = mapped_column(String(120), nullable=False)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)


class CallDirection(str, enum.Enum):
    inbound = "inbound"
    outbound = "outbound"


class CallRecord(TimestampMixin, Base):
    __tablename__ = "call_records"
    __table_args__ = (UniqueConstraint("provider", "provider_call_id", name="uq_call_records_provider_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    phone_number_id: Mapped[int] = mapped_column(ForeignKey("phone_numbers.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    direction: Mapped[CallDirection] = mapped_column(str_enum(CallDirection, "call_direction"), nullable=False)
    counterparty: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_call_id: Mapped[str] = mapped_column(String(120), nullable=False)
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
