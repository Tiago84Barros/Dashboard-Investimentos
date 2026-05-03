from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.deps import get_db
from app.db.models.account import Account
from app.db.models.asset import Asset
from app.db.models.transaction import Transaction
from app.schemas.transaction import TransactionCreate, TransactionOut

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    account_id: Optional[int] = Query(None),
    asset_id: Optional[int] = Query(None),
    limit: int = Query(200, le=1000),
    db: Session = Depends(get_db),
):
    q = select(Transaction).order_by(Transaction.date.desc()).limit(limit)
    if account_id:
        q = q.where(Transaction.account_id == account_id)
    if asset_id:
        q = q.where(Transaction.asset_id == asset_id)
    return db.execute(q).scalars().all()


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(payload: TransactionCreate, db: Session = Depends(get_db)):
    if not db.get(Account, payload.account_id):
        raise HTTPException(status_code=404, detail="Conta não encontrada")
    if not db.get(Asset, payload.asset_id):
        raise HTTPException(status_code=404, detail="Ativo não encontrado")

    existing = db.execute(
        select(Transaction).where(Transaction.external_id == payload.external_id)
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Transação já importada (external_id duplicado)")

    tx = Transaction(**payload.model_dump())
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(tx_id: int, db: Session = Depends(get_db)):
    tx = db.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transação não encontrada")
    db.delete(tx)
    db.commit()
