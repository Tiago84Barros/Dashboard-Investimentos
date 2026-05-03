import datetime as dt

from datetime import datetime

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class PositionSnapshot(Base):
    __tablename__ = "positions_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "asset_id",
            "reference_date",
            name="uq_positions_snapshots_account_asset_reference_date",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    asset_id: Mapped[int] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    avg_price: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    market_price: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    total_value: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    reference_date: Mapped[dt.date] = mapped_column(Date, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    account = relationship("Account", back_populates="position_snapshots")
    asset = relationship("Asset", back_populates="position_snapshots")