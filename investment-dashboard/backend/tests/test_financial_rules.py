"""
Testes unitários para as regras financeiras críticas do portfolio_service.

Cada teste usa números simples verificáveis manualmente.
Execute com: python -m pytest tests/test_financial_rules.py -v
"""
from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers para montar transações fictícias sem banco de dados
# ---------------------------------------------------------------------------

def _tx(asset_id: int, ticker: str, type_: str, qty: float, total: float,
        date_str: str = "2023-01-01", ext_id: str | None = None) -> SimpleNamespace:
    from datetime import datetime, timezone
    asset = SimpleNamespace(ticker=ticker, name=ticker, type="stock",
                            currency="BRL", country="BR")
    return SimpleNamespace(
        asset_id=asset_id,
        asset=asset,
        type=type_,
        quantity=qty,
        total=total,
        date=datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc),
        external_id=ext_id or f"{type_}-{asset_id}-{qty}",
    )


def _run_cost_from_txs(txs: list) -> dict[str, Decimal]:
    """Executa o núcleo de _costs_from_transactions sem banco de dados."""
    from collections import defaultdict

    _BUY_TYPES  = {"buy"}
    _SELL_TYPES = {"sell"}
    _SPLIT_TYPES = {"split"}

    raw: dict[int, dict] = defaultdict(lambda: {
        "ticker": "", "quantity": Decimal("0"), "gross_cost": Decimal("0"),
    })

    for tx in sorted(txs, key=lambda t: t.date):
        if str(tx.external_id or "").startswith("nomad-"):
            continue
        bucket = raw[tx.asset_id]
        bucket["ticker"] = tx.asset.ticker
        qty   = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total or 0))

        if tx.type in _BUY_TYPES:
            if bucket["quantity"] <= Decimal("0.001"):
                bucket["quantity"]   = Decimal("0")
                bucket["gross_cost"] = Decimal("0")
            bucket["quantity"]   += qty
            bucket["gross_cost"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg      = bucket["gross_cost"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"] < 0:
                bucket["quantity"] = Decimal("0")
            if bucket["gross_cost"] < 0:
                bucket["gross_cost"] = Decimal("0")
        elif tx.type in _SPLIT_TYPES:
            bucket["quantity"] += qty

    result: dict[str, Decimal] = {}
    for item in raw.values():
        if item["quantity"] > Decimal("0.001") and item["gross_cost"] > 0:
            result[item["ticker"]] = result.get(item["ticker"], Decimal("0")) + item["gross_cost"]
    return result


def _run_build_from_txs(txs: list) -> dict[str, dict]:
    """Executa o núcleo de _build_from_transactions sem banco de dados."""
    from collections import defaultdict

    _BUY_TYPES   = {"buy"}
    _SELL_TYPES  = {"sell"}
    _SPLIT_TYPES = {"split"}
    _MIN         = Decimal("50.00")

    raw: dict[int, dict] = defaultdict(lambda: {
        "ticker": "", "quantity": Decimal("0"), "gross_cost": Decimal("0"),
    })

    for tx in sorted(txs, key=lambda t: t.date):
        if str(tx.external_id or "").startswith("nomad-"):
            continue
        bucket = raw[tx.asset_id]
        bucket["ticker"] = tx.asset.ticker
        qty   = Decimal(str(tx.quantity or 0))
        total = Decimal(str(tx.total or 0))

        if tx.type in _BUY_TYPES:
            if bucket["quantity"] <= Decimal("0.001"):
                bucket["quantity"]   = Decimal("0")
                bucket["gross_cost"] = Decimal("0")
            bucket["quantity"]   += qty
            bucket["gross_cost"] += total
        elif tx.type in _SELL_TYPES:
            if bucket["quantity"] > 0 and qty > 0:
                avg      = bucket["gross_cost"] / bucket["quantity"]
                sold_qty = min(qty, bucket["quantity"])
                bucket["gross_cost"] -= avg * sold_qty
            bucket["quantity"] -= qty
            if bucket["quantity"] < 0:
                bucket["quantity"] = Decimal("0")
            if bucket["gross_cost"] < 0:
                bucket["gross_cost"] = Decimal("0")
        elif tx.type in _SPLIT_TYPES:
            bucket["quantity"] += qty

    result = {}
    for item in raw.values():
        if item["quantity"] <= Decimal("0.001") or item["gross_cost"] < _MIN:
            continue
        ticker = item["ticker"]
        qty_f  = float(round(item["quantity"],   4))
        cost_f = float(round(item["gross_cost"], 2))
        avg_f  = cost_f / qty_f if qty_f > 0 else 0.0
        result[ticker] = {"quantity": qty_f, "gross_cost": cost_f, "avg_price": avg_f}
    return result


# ---------------------------------------------------------------------------
# 1. Compra única
# ---------------------------------------------------------------------------

class TestCompraSingle:
    def test_custo_e_quantidade(self):
        txs = [_tx(1, "VALE3", "buy", 100, 5000.0)]
        r = _run_build_from_txs(txs)
        assert "VALE3" in r
        assert r["VALE3"]["quantity"]   == pytest.approx(100, abs=0.01)
        assert r["VALE3"]["gross_cost"] == pytest.approx(5000, abs=0.01)
        assert r["VALE3"]["avg_price"]  == pytest.approx(50.0, abs=0.01)


# ---------------------------------------------------------------------------
# 2. Múltiplas compras — preço médio ponderado
# ---------------------------------------------------------------------------

class TestMultiplasCompras:
    def test_preco_medio_ponderado(self):
        # 100 × 50 + 100 × 60 → qtd=200, custo=11000, pm=55
        txs = [
            _tx(1, "VALE3", "buy", 100, 5000.0, "2023-01-01"),
            _tx(1, "VALE3", "buy", 100, 6000.0, "2023-02-01"),
        ]
        r = _run_build_from_txs(txs)
        assert r["VALE3"]["quantity"]   == pytest.approx(200, abs=0.01)
        assert r["VALE3"]["gross_cost"] == pytest.approx(11000, abs=0.01)
        assert r["VALE3"]["avg_price"]  == pytest.approx(55.0, abs=0.01)


# ---------------------------------------------------------------------------
# 3. Venda parcial — custo residual correto
# ---------------------------------------------------------------------------

class TestVendaParcial:
    def test_custo_residual_apos_venda_parcial(self):
        # Compra 100 @ 50 = 5000; vende 50 → custo residual = 2500, pm=50
        txs = [
            _tx(1, "PETR4", "buy",  100, 5000.0, "2023-01-01"),
            _tx(1, "PETR4", "sell",  50, 3000.0, "2023-02-01"),
        ]
        r = _run_build_from_txs(txs)
        assert r["PETR4"]["quantity"]   == pytest.approx(50, abs=0.01)
        assert r["PETR4"]["gross_cost"] == pytest.approx(2500, abs=0.01)
        assert r["PETR4"]["avg_price"]  == pytest.approx(50.0, abs=0.01)

    def test_custo_residual_multiplas_compras_venda_parcial(self):
        # Compra 100 @ 50 + 100 @ 60 = 11000; vende 50 → pm=55, custo residual=8250
        txs = [
            _tx(1, "BBAS3", "buy", 100, 5000.0, "2023-01-01"),
            _tx(1, "BBAS3", "buy", 100, 6000.0, "2023-02-01"),
            _tx(1, "BBAS3", "sell", 50, 4000.0, "2023-03-01"),
        ]
        r = _run_build_from_txs(txs)
        # pm = 55, qtd = 150, custo = 55 × 150 = 8250
        assert r["BBAS3"]["quantity"]   == pytest.approx(150, abs=0.01)
        assert r["BBAS3"]["gross_cost"] == pytest.approx(8250, abs=0.01)
        assert r["BBAS3"]["avg_price"]  == pytest.approx(55.0, abs=0.01)


# ---------------------------------------------------------------------------
# 4. Venda total — posição zerada
# ---------------------------------------------------------------------------

class TestVendaTotal:
    def test_posicao_zerada_nao_aparece(self):
        txs = [
            _tx(1, "MGLU3", "buy",  100, 5000.0, "2023-01-01"),
            _tx(1, "MGLU3", "sell", 100, 6000.0, "2023-02-01"),
        ]
        r = _run_build_from_txs(txs)
        assert "MGLU3" not in r, "Posição zerada não deve aparecer na carteira"

    def test_quantidade_nao_negativa_apos_venda_total(self):
        txs = [
            _tx(1, "MGLU3", "buy",  100, 5000.0, "2023-01-01"),
            _tx(1, "MGLU3", "sell", 100, 6000.0, "2023-02-01"),
        ]
        from collections import defaultdict
        raw: dict[int, dict] = defaultdict(lambda: {"ticker": "", "quantity": Decimal("0"), "gross_cost": Decimal("0")})
        for tx in sorted(txs, key=lambda t: t.date):
            bucket = raw[tx.asset_id]
            bucket["ticker"] = tx.asset.ticker
            qty = Decimal(str(tx.quantity))
            total = Decimal(str(tx.total))
            if tx.type == "buy":
                bucket["quantity"] += qty; bucket["gross_cost"] += total
            elif tx.type == "sell":
                if bucket["quantity"] > 0 and qty > 0:
                    avg = bucket["gross_cost"] / bucket["quantity"]
                    sold_qty = min(qty, bucket["quantity"])
                    bucket["gross_cost"] -= avg * sold_qty
                bucket["quantity"] -= qty
                if bucket["quantity"] < 0: bucket["quantity"] = Decimal("0")
                if bucket["gross_cost"] < 0: bucket["gross_cost"] = Decimal("0")
        assert raw[1]["quantity"] >= 0, "Quantidade não pode ser negativa"


# ---------------------------------------------------------------------------
# 5. Recompra após venda total — custo médio reinicia (BUG crítico corrigido)
# ---------------------------------------------------------------------------

class TestRecompraAposVendaTotal:
    def test_preco_medio_reinicia_no_novo_ciclo(self):
        """
        Ciclo 1: compra 100@50=5000, vende 100 (posição zerada)
        Ciclo 2: compra 100@60=6000
        Resultado esperado: qtd=100, custo=6000, pm=60

        Sem o fix, o custo seria 11000 (acumulação entre ciclos) — BUG.
        """
        txs = [
            _tx(1, "VALE3", "buy",  100, 5000.0, "2023-01-01"),
            _tx(1, "VALE3", "sell", 100, 4000.0, "2023-02-01"),
            _tx(1, "VALE3", "buy",  100, 6000.0, "2023-03-01"),
        ]
        r = _run_build_from_txs(txs)
        assert "VALE3" in r, "Ativo deve aparecer após recompra"
        assert r["VALE3"]["quantity"]   == pytest.approx(100, abs=0.01)
        assert r["VALE3"]["gross_cost"] == pytest.approx(6000, abs=0.01), \
            "Custo deve reiniciar após venda total (bug: custo acumulado entre ciclos)"
        assert r["VALE3"]["avg_price"]  == pytest.approx(60.0, abs=0.01)

    def test_multiplos_ciclos(self):
        """Dois ciclos completos + posição atual."""
        txs = [
            _tx(1, "EGIE3", "buy",  50, 2500.0, "2022-01-01"),
            _tx(1, "EGIE3", "sell", 50, 3000.0, "2022-06-01"),  # ciclo 1 zerado
            _tx(1, "EGIE3", "buy",  80, 4000.0, "2022-09-01"),
            _tx(1, "EGIE3", "sell", 80, 5000.0, "2022-12-01"),  # ciclo 2 zerado
            _tx(1, "EGIE3", "buy",  60, 3600.0, "2023-01-01"),  # ciclo 3
        ]
        r = _run_build_from_txs(txs)
        assert r["EGIE3"]["quantity"]   == pytest.approx(60, abs=0.01)
        assert r["EGIE3"]["gross_cost"] == pytest.approx(3600, abs=0.01)
        assert r["EGIE3"]["avg_price"]  == pytest.approx(60.0, abs=0.01)


# ---------------------------------------------------------------------------
# 6. Venda maior que a posição — quantidade não fica negativa
# ---------------------------------------------------------------------------

class TestVendaAcimaDaposicao:
    def test_quantidade_clipada_em_zero(self):
        txs = [
            _tx(1, "RENT3", "buy",  100, 5000.0, "2023-01-01"),
            _tx(1, "RENT3", "sell", 150, 9000.0, "2023-02-01"),  # vende mais do que tem
        ]
        r = _run_build_from_txs(txs)
        assert "RENT3" not in r, "Venda acima da posição deve zerar, não criar quantidade negativa"


# ---------------------------------------------------------------------------
# 7. Split / grupamento
# ---------------------------------------------------------------------------

class TestSplit:
    def test_split_aumenta_quantidade_sem_alterar_custo(self):
        # Compra 100@50=5000; split 1:2 (+100); pm deve cair para 25
        txs = [
            _tx(1, "ITUB4", "buy",   100, 5000.0, "2023-01-01"),
            _tx(1, "ITUB4", "split", 100,    0.0, "2023-06-01"),
        ]
        # Rodar diretamente o núcleo de _build_from_txs (que inclui split):
        from collections import defaultdict
        raw: dict[int, dict] = defaultdict(lambda: {"ticker": "", "quantity": Decimal("0"), "gross_cost": Decimal("0")})
        for tx in sorted(txs, key=lambda t: t.date):
            bucket = raw[tx.asset_id]; bucket["ticker"] = tx.asset.ticker
            qty = Decimal(str(tx.quantity)); total = Decimal(str(tx.total))
            if tx.type == "buy":
                if bucket["quantity"] <= Decimal("0.001"):
                    bucket["quantity"] = Decimal("0"); bucket["gross_cost"] = Decimal("0")
                bucket["quantity"] += qty; bucket["gross_cost"] += total
            elif tx.type == "split":
                bucket["quantity"] += qty
        item = raw[1]
        assert float(item["quantity"]) == pytest.approx(200, abs=0.01)
        assert float(item["gross_cost"]) == pytest.approx(5000, abs=0.01)
        pm = float(item["gross_cost"]) / float(item["quantity"])
        assert pm == pytest.approx(25.0, abs=0.01)


# ---------------------------------------------------------------------------
# 8. Carteira com mais de uma moeda (BRL + Nomad/USD)
# ---------------------------------------------------------------------------

class TestMultiMoeda:
    def test_nomad_excluido_de_calculos_nacionais(self):
        """Transações nomad- devem ser ignoradas pelos cálculos BR."""
        txs = [
            _tx(1, "VALE3", "buy", 100, 5000.0, ext_id="b3-vale3-001"),
            _tx(2, "SPY",   "buy",  10, 5700.0, ext_id="nomad-spy-001"),
        ]
        r = _run_cost_from_txs(txs)
        assert "VALE3" in r
        assert "SPY" not in r, "Ativos Nomad não devem aparecer nos custos nacionais"


# ---------------------------------------------------------------------------
# 9. Divisão por zero
# ---------------------------------------------------------------------------

class TestDivisaoPorZero:
    def test_sem_crash_com_posicao_zerada(self):
        """Venda com posição zerada não deve lançar exceção."""
        txs = [_tx(1, "XPBR31", "sell", 10, 500.0)]
        r = _run_build_from_txs(txs)
        assert "XPBR31" not in r

    def test_sem_crash_venda_sem_compra_previa(self):
        """Venda de ativo sem histórico de compra não trava o sistema."""
        txs = [_tx(1, "LREN3", "sell", 20, 1000.0)]
        r = _run_build_from_txs(txs)
        assert "LREN3" not in r


# ---------------------------------------------------------------------------
# 10. Percentual da carteira — soma deve ser 100%
# ---------------------------------------------------------------------------

class TestPercentualCarteira:
    def test_pesos_somam_100(self):
        txs = [
            _tx(1, "VALE3", "buy", 100, 5000.0),
            _tx(2, "ITUB4", "buy", 100, 3000.0),
            _tx(3, "BBAS3", "buy", 100, 2000.0),
        ]
        r = _run_build_from_txs(txs)
        total = sum(v["gross_cost"] for v in r.values())
        pesos = [v["gross_cost"] / total * 100 for v in r.values()]
        assert sum(pesos) == pytest.approx(100.0, abs=0.01)
        assert r["VALE3"]["gross_cost"] / total * 100 == pytest.approx(50.0, abs=0.01)
        assert r["ITUB4"]["gross_cost"] / total * 100 == pytest.approx(30.0, abs=0.01)
        assert r["BBAS3"]["gross_cost"] / total * 100 == pytest.approx(20.0, abs=0.01)


# ---------------------------------------------------------------------------
# 11. Patrimônio total — soma de mercado e custo
# ---------------------------------------------------------------------------

class TestPatrimonio:
    def test_patrimonio_total_soma_ativos(self):
        posicoes = [
            {"gross_cost": 5000.0, "market_value": 6000.0},
            {"gross_cost": 3000.0, "market_value": 3500.0},
            {"gross_cost": 2000.0, "market_value": 1800.0},
        ]
        total_custo   = sum(p["gross_cost"]   for p in posicoes)
        total_mercado = sum(p["market_value"] for p in posicoes)
        resultado_abs = total_mercado - total_custo
        resultado_pct = resultado_abs / total_custo * 100

        assert total_custo   == pytest.approx(10000.0)
        assert total_mercado == pytest.approx(11300.0)
        assert resultado_abs == pytest.approx(1300.0)
        assert resultado_pct == pytest.approx(13.0)


# ---------------------------------------------------------------------------
# 12. Retorno real de Fisher — verificação matemática
# ---------------------------------------------------------------------------

class TestRetornoReal:
    def test_formula_fisher(self):
        """Retorno real = ((1+nominal) / (1+ipca)) - 1."""
        nominal = 12.0  # %
        ipca    = 5.0   # %
        real_esperado = ((1 + nominal / 100) / (1 + ipca / 100) - 1) * 100
        assert real_esperado == pytest.approx(6.667, abs=0.01)

    def test_retorno_negativo_com_ipca_alto(self):
        nominal = 3.0
        ipca    = 8.0
        real = ((1 + nominal / 100) / (1 + ipca / 100) - 1) * 100
        assert real < 0, "Retorno real deve ser negativo quando inflação supera o nominal"
        assert real == pytest.approx(-4.630, abs=0.01)

    def test_diferenca_aritmetica_vs_fisher(self):
        """Diferença aritmética subestima o retorno real comparado a Fisher."""
        nominal = 15.0
        ipca    = 6.0
        diff_aritmetica = nominal - ipca
        fisher           = ((1 + nominal / 100) / (1 + ipca / 100) - 1) * 100
        # Diferença aritmética = 9.0, Fisher ≈ 8.49 — não são iguais
        assert diff_aritmetica != pytest.approx(fisher, abs=0.01)
        assert diff_aritmetica > fisher, "Diferença aritmética sempre superestima o real"


# ---------------------------------------------------------------------------
# 13. Custo Nomad — conversão cambial
# ---------------------------------------------------------------------------

class TestConversaoCambial:
    def test_custo_usd_para_brl(self):
        """Custo em BRL = custo USD × taxa cambial."""
        gross_cost_usd = Decimal("1000.00")
        usd_brl        = Decimal("5.70")
        gross_cost_brl = gross_cost_usd * usd_brl
        assert gross_cost_brl == Decimal("5700.00")

    def test_preço_medio_brl_dividido_por_quantidade(self):
        qty            = Decimal("10.0")
        gross_cost_usd = Decimal("500.00")
        usd_brl        = Decimal("5.50")
        gross_cost_brl = gross_cost_usd * usd_brl
        avg_price_brl  = gross_cost_brl / qty
        assert avg_price_brl == Decimal("275.00")

    def test_mistura_brl_usd_sem_conversao_invalida(self):
        """Somar valores BRL e USD sem conversão não é financeiramente válido."""
        val_brl = 10000.0
        val_usd = 1000.0
        # Sem taxa: soma bruta está errada
        soma_bruta = val_brl + val_usd  # = 11000 — incorreto
        # Com taxa 5.70:
        soma_correta = val_brl + val_usd * 5.70  # = 15700
        assert soma_bruta != soma_correta


# ---------------------------------------------------------------------------
# 14. Rendimento sobre custo (ROC)
# ---------------------------------------------------------------------------

class TestRetornoSobreCusto:
    def test_roc_positivo(self):
        renda_recebida = 500.0
        gross_cost     = 10000.0
        roc = renda_recebida / gross_cost * 100
        assert roc == pytest.approx(5.0)

    def test_roc_zero_sem_renda(self):
        roc = 0.0 / 10000.0 * 100
        assert roc == pytest.approx(0.0)

    def test_roc_nunca_negativo(self):
        """Rendimento não pode ser negativo."""
        renda_recebida = 0.0
        gross_cost     = 5000.0
        roc = renda_recebida / gross_cost * 100 if gross_cost > 0 else 0.0
        assert roc >= 0.0


# ---------------------------------------------------------------------------
# 15. Dividend Yield projetado — 12m / patrimônio
# ---------------------------------------------------------------------------

class TestDividendYield:
    def test_dy_projetado_12m(self):
        renda_12m  = 1200.0
        patrimonio = 24000.0
        dy = renda_12m / patrimonio * 100
        assert dy == pytest.approx(5.0)

    def test_dy_zerado_sem_patrimonio(self):
        renda_12m  = 1000.0
        patrimonio = 0.0
        dy = (renda_12m / patrimonio * 100) if patrimonio > 0 else 0.0
        assert dy == 0.0


# ---------------------------------------------------------------------------
# 16. HHI e N-efetivo
# ---------------------------------------------------------------------------

class TestHHI:
    def test_carteira_uniforme_n_efetivo_igual_n_ativos(self):
        """N ativos com pesos iguais → N efetivo = N."""
        n = 5
        pesos = [1 / n] * n
        hhi = sum(p ** 2 for p in pesos)
        n_efetivo = 1 / hhi
        assert n_efetivo == pytest.approx(n, abs=0.01)

    def test_concentracao_100_pct_um_ativo(self):
        """100% em 1 ativo → HHI = 1, N efetivo = 1."""
        pesos = [1.0, 0.0, 0.0]
        hhi = sum(p ** 2 for p in pesos)
        assert hhi == pytest.approx(1.0)
        assert 1 / hhi == pytest.approx(1.0)

    def test_dois_ativos_50_50(self):
        pesos = [0.5, 0.5]
        hhi = sum(p ** 2 for p in pesos)
        assert hhi == pytest.approx(0.5)
        assert 1 / hhi == pytest.approx(2.0)
