"""
Auditoria financeira do banco de dados.

Detecta automaticamente problemas de integridade financeira, dados absurdos
e inconsistências entre tabelas.

Uso:
    python scripts/audit_db.py [--fix]

--fix não faz alterações destrutivas; apenas marca os problemas identificados.
"""
from __future__ import annotations

import sys
import os
from decimal import Decimal
from collections import defaultdict
from datetime import datetime, timezone, date as _date

# Adiciona o diretório pai ao path para importar app.*
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.db.session import SessionLocal
from app.db.models.transaction import Transaction
from app.db.models.asset import Asset
from app.db.models.income import Income
from app.db.models.xp_position import XPPosition


def _sep(label: str) -> None:
    print(f"\n{'─' * 60}")
    print(f"  {label}")
    print('─' * 60)


def _ok(msg: str) -> None:
    print(f"  ✔  {msg}")


def _warn(msg: str) -> None:
    print(f"  ⚠  {msg}")


def _err(msg: str) -> None:
    print(f"  ✘  {msg}")


# ── Auditoria de transações ───────────────────────────────────────────────────

def audit_transactions(db) -> list[str]:
    issues = []
    txs = db.query(Transaction).all()

    _sep(f"TRANSAÇÕES ({len(txs)} registros)")

    # 1. Quantidade ≤ 0 em compras ou vendas
    bad_qty = [t for t in txs if t.type in ("buy", "sell") and (t.quantity is None or float(t.quantity) <= 0)]
    if bad_qty:
        _err(f"{len(bad_qty)} transações buy/sell com quantidade ≤ 0:")
        for t in bad_qty[:5]:
            _err(f"     id={t.id} | type={t.type} | qty={t.quantity} | ext={t.external_id}")
        issues.append(f"{len(bad_qty)} transações com quantidade inválida")
    else:
        _ok("Quantidades de compras/vendas > 0")

    # 2. Preço ≤ 0 em compras ou vendas (splits OK)
    bad_price = [t for t in txs if t.type in ("buy", "sell") and (t.price is None or float(t.price) <= 0)]
    if bad_price:
        _err(f"{len(bad_price)} transações buy/sell com preço ≤ 0:")
        for t in bad_price[:5]:
            _err(f"     id={t.id} | type={t.type} | price={t.price} | ext={t.external_id}")
        issues.append(f"{len(bad_price)} transações com preço inválido")
    else:
        _ok("Preços de compras/vendas > 0")

    # 3. Total incompatível com qty × price (tolerância 5%)
    inconsistente = []
    for t in txs:
        if t.type not in ("buy", "sell"):
            continue
        try:
            expected = float(t.quantity) * float(t.price)
            actual   = float(t.total)
            if expected > 0 and abs(actual - expected) / expected > 0.05:
                inconsistente.append((t, expected, actual))
        except Exception:
            pass
    if inconsistente:
        _warn(f"{len(inconsistente)} transações com total inconsistente vs qty×price (tol. 5%):")
        for t, exp, act in inconsistente[:5]:
            _warn(f"     id={t.id} | qty={t.quantity} × price={t.price} = {exp:.2f} ≠ total={act:.2f}")
        issues.append(f"{len(inconsistente)} totais inconsistentes")
    else:
        _ok("Total ≈ qty × price em todas as transações (tol. 5%)")

    # 4. Datas futuras
    agora = datetime.now(tz=timezone.utc)
    futuras = [t for t in txs if t.date and t.date > agora]
    if futuras:
        _warn(f"{len(futuras)} transações com data futura:")
        for t in futuras[:3]:
            _warn(f"     id={t.id} | date={t.date} | type={t.type}")
        issues.append(f"{len(futuras)} transações com data futura")
    else:
        _ok("Nenhuma transação com data futura")

    # 5. External_id duplicado
    from collections import Counter
    ext_ids = [t.external_id for t in txs]
    dupes = [k for k, v in Counter(ext_ids).items() if v > 1]
    if dupes:
        _err(f"{len(dupes)} external_ids duplicados:")
        for d in dupes[:3]:
            _err(f"     external_id={d}")
        issues.append(f"{len(dupes)} external_ids duplicados")
    else:
        _ok("Sem external_ids duplicados")

    # 6. Venda maior que posição acumulada (oversell)
    _check_oversell(txs, issues)

    return issues


def _check_oversell(txs: list, issues: list) -> None:
    """Detecta vendas que ultrapassam a posição acumulada."""
    # Agrupa por asset_id, ordena por data
    by_asset: dict[int, list] = defaultdict(list)
    for t in txs:
        if str(t.external_id or "").startswith("nomad-"):
            continue
        by_asset[t.asset_id].append(t)

    oversell = []
    for asset_id, asset_txs in by_asset.items():
        asset_txs.sort(key=lambda t: t.date)
        qty = Decimal("0")
        for t in asset_txs:
            q = Decimal(str(t.quantity or 0))
            if t.type == "buy":
                qty += q
            elif t.type == "sell":
                if q > qty + Decimal("0.01"):
                    oversell.append((asset_id, t, float(qty), float(q)))
                qty = max(qty - q, Decimal("0"))
            elif t.type == "split":
                qty += q

    if oversell:
        _warn(f"{len(oversell)} situações de venda acima da posição (oversell):")
        for asset_id, t, pos, sold in oversell[:5]:
            _warn(f"     asset_id={asset_id} | id={t.id} | posição={pos:.2f} | vendeu={sold:.2f} | data={t.date}")
        issues.append(f"{len(oversell)} oversells detectados")
    else:
        _ok("Nenhuma venda acima da posição acumulada")


# ── Auditoria de ativos ───────────────────────────────────────────────────────

def audit_assets(db) -> list[str]:
    issues = []
    assets = db.query(Asset).all()

    _sep(f"ATIVOS ({len(assets)} registros)")

    # 1. Ticker vazio
    empty_ticker = [a for a in assets if not a.ticker or not a.ticker.strip()]
    if empty_ticker:
        _err(f"{len(empty_ticker)} ativos com ticker vazio:")
        for a in empty_ticker[:3]:
            _err(f"     id={a.id} | name={a.name}")
        issues.append(f"{len(empty_ticker)} tickers vazios")
    else:
        _ok("Todos os ativos têm ticker")

    # 2. Moeda inválida
    valid_currencies = {"BRL", "USD", "EUR", "GBP"}
    bad_cur = [a for a in assets if a.currency not in valid_currencies]
    if bad_cur:
        _warn(f"{len(bad_cur)} ativos com moeda fora do padrão ({valid_currencies}):")
        for a in bad_cur[:3]:
            _warn(f"     ticker={a.ticker} | currency={a.currency}")
        issues.append(f"{len(bad_cur)} moedas incomuns")
    else:
        _ok("Moedas dos ativos dentro do padrão")

    # 3. Tipo não reconhecido
    known_types = {"stock", "fii", "etf", "tesouro", "renda_fixa", "fundo_rf"}
    bad_type = [a for a in assets if a.type not in known_types]
    if bad_type:
        _warn(f"{len(bad_type)} ativos com tipo não reconhecido:")
        for a in bad_type[:3]:
            _warn(f"     ticker={a.ticker} | type={a.type}")
        issues.append(f"{len(bad_type)} tipos de ativo desconhecidos")
    else:
        _ok("Tipos de ativo dentro do padrão")

    return issues


# ── Auditoria de proventos ────────────────────────────────────────────────────

def audit_incomes(db) -> list[str]:
    issues = []
    incomes = db.query(Income).all()

    _sep(f"PROVENTOS ({len(incomes)} registros)")

    # 1. Valor ≤ 0
    bad_amount = [i for i in incomes if i.amount is None or float(i.amount) <= 0]
    if bad_amount:
        _err(f"{len(bad_amount)} proventos com valor ≤ 0:")
        for i in bad_amount[:3]:
            _err(f"     id={i.id} | amount={i.amount} | type={i.type}")
        issues.append(f"{len(bad_amount)} proventos com valor inválido")
    else:
        _ok("Todos os proventos têm valor > 0")

    # 2. Data futura
    agora = datetime.now(tz=timezone.utc)
    futuras = [i for i in incomes if i.date and i.date > agora]
    if futuras:
        _warn(f"{len(futuras)} proventos com data futura")
        issues.append(f"{len(futuras)} proventos com data futura")
    else:
        _ok("Nenhum provento com data futura")

    # 3. Proventos duplicados (mesmo asset_id + date + type + amount)
    from collections import Counter
    keys = [(i.asset_id, str(i.date)[:10], i.type, float(i.amount)) for i in incomes]
    dupes = [k for k, v in Counter(keys).items() if v > 1]
    if dupes:
        _warn(f"{len(dupes)} possíveis proventos duplicados (asset+data+tipo+valor):")
        for d in dupes[:3]:
            _warn(f"     asset_id={d[0]} | date={d[1]} | type={d[2]} | amount={d[3]}")
        issues.append(f"{len(dupes)} proventos duplicados")
    else:
        _ok("Sem proventos duplicados por (asset+data+tipo+valor)")

    # 4. Tipo não reconhecido
    valid_types = {"dividend", "jcp", "rendimento"}
    bad_type = [i for i in incomes if i.type not in valid_types]
    if bad_type:
        _warn(f"{len(bad_type)} proventos com tipo não reconhecido:")
        for i in bad_type[:3]:
            _warn(f"     id={i.id} | type={i.type}")
        issues.append(f"{len(bad_type)} tipos de provento desconhecidos")
    else:
        _ok("Tipos de provento dentro do padrão")

    return issues


# ── Auditoria de snapshots XP ─────────────────────────────────────────────────

def audit_xp_snapshots(db) -> list[str]:
    issues = []
    snapshots = db.query(XPPosition).all()

    _sep(f"SNAPSHOTS XP ({len(snapshots)} registros)")

    if not snapshots:
        _warn("Nenhum snapshot XP encontrado")
        return issues

    # 1. market_value < 0
    neg_mv = [s for s in snapshots if s.market_value is not None and float(s.market_value) < 0]
    if neg_mv:
        _err(f"{len(neg_mv)} snapshots com valor de mercado negativo:")
        for s in neg_mv[:3]:
            _err(f"     ticker={s.ticker} | date={s.report_date} | mv={s.market_value}")
        issues.append(f"{len(neg_mv)} valores de mercado negativos")
    else:
        _ok("Nenhum valor de mercado negativo")

    # 2. Quantidade = 0 mas market_value > 0 (posição fantasma)
    ghost = [s for s in snapshots
             if float(s.quantity or 0) <= 0 and s.market_value and float(s.market_value) > 0]
    if ghost:
        _warn(f"{len(ghost)} snapshots com quantidade=0 mas market_value > 0 (posição fantasma):")
        for s in ghost[:3]:
            _warn(f"     ticker={s.ticker} | date={s.report_date} | qty={s.quantity} | mv={s.market_value}")
        issues.append(f"{len(ghost)} posições fantasma (qty=0, mv>0)")
    else:
        _ok("Sem posições fantasma")

    # 3. invested_value > market_value por margem excessiva (> 50% de perda) — alerta
    suspicious = []
    for s in snapshots:
        inv = float(s.invested_value or 0)
        mkt = float(s.market_value  or 0)
        if inv > 0 and mkt > 0 and (mkt / inv) < 0.5:
            suspicious.append(s)
    if suspicious:
        _warn(f"{len(suspicious)} posições com market_value < 50% do invested_value:")
        for s in suspicious[:3]:
            _warn(f"     ticker={s.ticker} | date={s.report_date} | invested={s.invested_value:.2f} | market={s.market_value:.2f}")
        issues.append(f"{len(suspicious)} posições com perda > 50%")
    else:
        _ok("Nenhuma posição com perda > 50% em relação ao investido")

    # 4. Datas de relatório — datas únicas disponíveis
    dates = sorted(set(str(s.report_date) for s in snapshots))
    _ok(f"Datas de relatório disponíveis ({len(dates)}): {', '.join(dates[-5:])}")

    return issues


# ── Auditoria de consistência custo vs snapshot ───────────────────────────────

def audit_cost_consistency(db) -> list[str]:
    """
    Compara o custo calculado pelas transações com o invested_value dos snapshots.
    Divergências > 20% indicam possível inconsistência de dados.
    """
    issues = []
    _sep("CONSISTÊNCIA: Custo (transações) vs Snapshot XP")

    from app.services.portfolio_service import _costs_from_transactions

    # Custo calculado pelas transações
    try:
        cost_tx = _costs_from_transactions(db)
    except Exception as e:
        _warn(f"Não foi possível calcular custo por transações: {e}")
        return issues

    # Custo do snapshot mais recente
    latest_date = db.query(XPPosition.report_date).order_by(XPPosition.report_date.desc()).scalar()
    if not latest_date:
        _warn("Sem snapshot XP para comparar")
        return issues

    snap_positions = db.query(XPPosition).filter(XPPosition.report_date == latest_date).all()

    # Agrega por ticker-base
    snap_cost: dict[str, float] = defaultdict(float)
    for s in snap_positions:
        if s.invested_value and float(s.invested_value) > 0:
            snap_cost[s.ticker.upper().strip()] += float(s.invested_value)

    divergencias = []
    for ticker, custo_tx in cost_tx.items():
        custo_snap = snap_cost.get(ticker, 0.0)
        if custo_snap > 0 and abs(float(custo_tx) - custo_snap) / custo_snap > 0.20:
            divergencias.append((ticker, float(custo_tx), custo_snap))

    if divergencias:
        _warn(f"{len(divergencias)} divergências > 20% entre custo calculado e snapshot XP:")
        for ticker, tx_val, snap_val in divergencias[:8]:
            pct = abs(tx_val - snap_val) / snap_val * 100
            _warn(f"     {ticker}: transações={tx_val:,.2f} | snapshot={snap_val:,.2f} | diff={pct:.1f}%")
        issues.append(f"{len(divergencias)} divergências custo transações vs snapshot")
    else:
        _ok("Custo por transações ≈ invested_value do snapshot (tol. 20%)")

    return issues


# ── Resumo ────────────────────────────────────────────────────────────────────

def main() -> None:
    print("\n" + "═" * 60)
    print("  AUDITORIA FINANCEIRA — dashboard-investimentos")
    print(f"  Data: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("═" * 60)

    db = SessionLocal()
    try:
        all_issues: list[str] = []
        all_issues += audit_assets(db)
        all_issues += audit_transactions(db)
        all_issues += audit_incomes(db)
        all_issues += audit_xp_snapshots(db)
        all_issues += audit_cost_consistency(db)

        _sep("RESUMO")
        if not all_issues:
            _ok("Nenhuma inconsistência crítica detectada.")
        else:
            print(f"\n  Total de problemas encontrados: {len(all_issues)}\n")
            for i, issue in enumerate(all_issues, 1):
                print(f"  {i:02d}. {issue}")

        print("\n" + "═" * 60 + "\n")
    finally:
        db.close()


if __name__ == "__main__":
    main()
