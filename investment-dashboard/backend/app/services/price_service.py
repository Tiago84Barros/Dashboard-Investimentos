"""
Busca cotações em tempo real via Yahoo Finance para ativos da B3.

Ativos negociados em bolsa (stock / fii / etf) têm sufixo .SA no Yahoo.
Tesouro Direto e Renda Fixa não têm cotação disponível — use o valor do snapshot XP.
"""
from __future__ import annotations

import requests

_YF_QUOTE = "https://query1.finance.yahoo.com/v7/finance/quote"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

# Tipos de ativo negociados em bolsa (têm cotação no Yahoo Finance)
TRADEABLE_TYPES = {"stock", "fii", "etf"}


def fetch_b3_prices(tickers: list[str]) -> dict[str, dict]:
    """
    Busca cotações em lote para tickers da B3.

    Retorna:
        {
          "BBAS3": {
              "price":      float,   # preço atual
              "change_pct": float,   # variação do dia em %
              "prev_close": float,   # fechamento anterior
          },
          ...
        }

    Em caso de falha retorna dicionário vazio — nunca lança exceção.
    """
    if not tickers:
        return {}

    symbols = ",".join(f"{t}.SA" for t in tickers)

    try:
        resp = requests.get(
            f"{_YF_QUOTE}?symbols={symbols}&lang=pt-BR&region=BR",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        items = (resp.json().get("quoteResponse") or {}).get("result") or []

        result: dict[str, dict] = {}
        for item in items:
            raw = str(item.get("symbol", ""))
            ticker = raw.removesuffix(".SA")
            price  = item.get("regularMarketPrice")
            if price is None:
                continue
            result[ticker] = {
                "price":      float(price),
                "change_pct": float(item.get("regularMarketChangePercent") or 0.0),
                "prev_close": float(item.get("regularMarketPreviousClose") or price),
            }
        return result

    except Exception:
        return {}
