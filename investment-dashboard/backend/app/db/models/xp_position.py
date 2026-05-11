"""
Modelo para posições importadas via Relatório Consolidado da XP Investimentos.
Armazena snapshots de posição sem dependência de FK (assets/accounts),
tornando a importação simples e robusta.
"""
import datetime as dt
from datetime import datetime

from sqlalchemy import Boolean, Date, DateTime, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class XPPosition(Base):
    __tablename__ = "xp_positions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    # Data de referência do relatório (ex: 2025-12-31 para o anual de 2025)
    report_date: Mapped[dt.date] = mapped_column(Date, nullable=False, index=True)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    # Identificação do ativo
    ticker: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    asset_name: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    # stock | fii | fundo_rf | etf | renda_fixa | tesouro
    asset_type: Mapped[str] = mapped_column(String(30), nullable=False, default="stock")

    # Posição
    quantity: Mapped[float] = mapped_column(Numeric(20, 6), nullable=False, default=0)
    market_price: Mapped[float] = mapped_column(Numeric(20, 6), nullable=True)
    market_value: Mapped[float] = mapped_column(Numeric(20, 2), nullable=True)
    # Valor aplicado (Tesouro) ou valor pela curva (Renda Fixa) — proxy de custo
    invested_value: Mapped[float] = mapped_column(Numeric(20, 2), nullable=True)

    # True quando o ativo está emprestado (aba Empréstimos) — o dono AINDA é o investidor
    is_loaned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    institution: Mapped[str] = mapped_column(String(150), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="BRL")
    country: Mapped[str] = mapped_column(String(10), nullable=False, default="BR")
