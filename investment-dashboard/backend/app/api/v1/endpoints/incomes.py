from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.income import Income
from app.schemas.income import IncomeCreate, IncomeOut
from app.services.portfolio_service import position_inception_dates

router = APIRouter(prefix="/incomes", tags=["incomes"])


@router.get("", response_model=list[IncomeOut])
def list_incomes(
    account_id: Optional[int] = Query(None),
    asset_id: Optional[int] = Query(None),
    current_cycle_only: bool = Query(True, description=(
        "Quando True (padrão), exclui rendimentos anteriores à última "
        "venda total + recompra do ativo."
    )),
    db: Session = Depends(get_db),
):
    q = select(Income).order_by(Income.date.desc())
    if account_id:
        q = q.where(Income.account_id == account_id)
    if asset_id:
        q = q.where(Income.asset_id == asset_id)

    incomes = db.execute(q).scalars().all()

    if not current_cycle_only:
        return incomes

    # Filtra cada rendimento pela data de reinício da posição
    inception = position_inception_dates(db)
    result = []
    for inc in incomes:
        cutoff = inception.get(inc.asset_id)
        if cutoff is None or inc.date >= cutoff:
            result.append(inc)
    return result


@router.post("", response_model=IncomeOut, status_code=status.HTTP_201_CREATED)
def create_income(payload: IncomeCreate, db: Session = Depends(get_db)):
    if not db.get(Account, payload.account_id):
        raise HTTPException(status_code=404, detail="Conta não encontrada")
    if not db.get(Asset, payload.asset_id):
        raise HTTPException(status_code=404, detail="Ativo não encontrado")

    income = Income(**payload.model_dump())
    db.add(income)
    db.commit()
    db.refresh(income)
    return income


@router.delete("/{income_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_income(income_id: int, db: Session = Depends(get_db)):
    income = db.get(Income, income_id)
    if not income:
        raise HTTPException(status_code=404, detail="Renda não encontrada")
    db.delete(income)
    db.commit()
