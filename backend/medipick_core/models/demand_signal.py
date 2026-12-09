"""
MediPick — Product Demand Signal ORM Model
Maps to `product_demand_signals`: a customer searched for an item no pharmacy
stocks and asked to be told when it is available. Written by the customer
backend's "request this item" endpoint; read by catalog/stock planning.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from medipick_core.database import Base


class ProductDemandSignal(Base):
    __tablename__ = "product_demand_signals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"),
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True,
    )
    search_query: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_info: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str | None] = mapped_column(String(30), nullable=True, server_default=text("'logged'"))
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now(),
    )

    __table_args__ = (Index("ix_product_demand_signals_search", "search_query"),)

    def __repr__(self) -> str:
        return f"<ProductDemandSignal id={self.id} query={self.search_query!r}>"
