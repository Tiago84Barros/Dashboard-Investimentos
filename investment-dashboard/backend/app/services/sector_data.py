"""
Mapeamento de tickers B3 para setores e segmentos.
Cobre os principais ativos do Ibovespa e FIIs mais negociados.
"""

SECTOR_MAP: dict[str, str] = {
    # ── Financeiro ──────────────────────────────────────────────────────────────
    "ITUB3": "Financeiro", "ITUB4": "Financeiro",
    "BBDC3": "Financeiro", "BBDC4": "Financeiro",
    "BBAS3": "Financeiro", "SANB3": "Financeiro", "SANB4": "Financeiro",
    "SANB11": "Financeiro", "BRSR3": "Financeiro", "BRSR6": "Financeiro",
    "BPAC3": "Financeiro", "BPAC5": "Financeiro", "BPAC11": "Financeiro",
    "IRBR3": "Financeiro", "BBSE3": "Financeiro", "SULA11": "Financeiro",
    "PSSA3": "Financeiro", "WIZC3": "Financeiro", "CXSE3": "Financeiro",
    "BMGB4": "Financeiro", "ABCB4": "Financeiro", "BRBI11": "Financeiro",
    "BIDI3": "Financeiro", "BIDI4": "Financeiro", "BIDI11": "Financeiro",
    "INTER3": "Financeiro", "INBR32": "Financeiro", "CASH3": "Financeiro",
    "XPBR31": "Financeiro", "AESB3": "Financeiro",

    # ── Energia / Petróleo ──────────────────────────────────────────────────────
    "PETR3": "Petróleo & Gás", "PETR4": "Petróleo & Gás",
    "PRIO3": "Petróleo & Gás", "RECV3": "Petróleo & Gás",
    "RRRP3": "Petróleo & Gás", "VBBR3": "Petróleo & Gás",
    "CSAN3": "Petróleo & Gás", "UGPA3": "Petróleo & Gás",
    "TRÊS3": "Petróleo & Gás",

    # ── Elétricas / Saneamento ──────────────────────────────────────────────────
    "EGIE3": "Energia Elétrica", "ENGI3": "Energia Elétrica",
    "ENGI4": "Energia Elétrica", "ENGI11": "Energia Elétrica",
    "ENEV3": "Energia Elétrica", "ENBR3": "Energia Elétrica",
    "CMIG3": "Energia Elétrica", "CMIG4": "Energia Elétrica",
    "CPFE3": "Energia Elétrica", "EQTL3": "Energia Elétrica",
    "TRPL3": "Energia Elétrica", "TRPL4": "Energia Elétrica",
    "TASA3": "Energia Elétrica", "TASA4": "Energia Elétrica",
    "ELET3": "Energia Elétrica", "ELET6": "Energia Elétrica",
    "CESP3": "Energia Elétrica", "CESP5": "Energia Elétrica", "CESP6": "Energia Elétrica",
    "AURE3": "Energia Elétrica", "CPLE3": "Energia Elétrica", "CPLE6": "Energia Elétrica",
    "SBSP3": "Saneamento", "SAPR3": "Saneamento", "SAPR4": "Saneamento",
    "SAPR11": "Saneamento", "CSMG3": "Saneamento",

    # ── Mineração / Siderurgia ──────────────────────────────────────────────────
    "VALE3": "Mineração", "CMIN3": "Mineração",
    "CSNA3": "Siderurgia", "GGBR3": "Siderurgia", "GGBR4": "Siderurgia",
    "GOAU3": "Siderurgia", "GOAU4": "Siderurgia",
    "USIM3": "Siderurgia", "USIM5": "Siderurgia",
    "FESA3": "Siderurgia", "FESA4": "Siderurgia",
    "CBAV3": "Mineração",

    # ── Papel & Celulose ────────────────────────────────────────────────────────
    "KLBN3": "Papel & Celulose", "KLBN4": "Papel & Celulose", "KLBN11": "Papel & Celulose",
    "SUZB3": "Papel & Celulose",

    # ── Agronegócio / Alimentos ─────────────────────────────────────────────────
    "ABEV3": "Bebidas", "BRFS3": "Alimentos", "JBSS3": "Alimentos",
    "MRFG3": "Alimentos", "MBRF3": "Alimentos", "BEEF3": "Alimentos", "CAML3": "Alimentos",
    "MDIA3": "Alimentos", "SMFT3": "Alimentos",
    "SLCE3": "Agronegócio", "AGRO3": "Agronegócio", "TTEN3": "Agronegócio",
    "SMAG3": "Agronegócio", "SOJA3": "Agronegócio", "RNEW3": "Agronegócio",

    # ── Varejo / Consumo ────────────────────────────────────────────────────────
    "MGLU3": "Varejo", "VIIA3": "Varejo", "AMER3": "Varejo",
    "LREN3": "Varejo", "HGTX3": "Varejo", "VIVA3": "Varejo",
    "ALPA3": "Varejo", "ALPA4": "Varejo", "SBFG3": "Varejo",
    "SOMA3": "Varejo", "GRND3": "Varejo", "AMAR3": "Varejo",
    "NTCO3": "Consumo & Higiene", "NATURA": "Consumo & Higiene",
    "PCAR3": "Varejo Alimentar", "ASAI3": "Varejo Alimentar",
    "GMAT3": "Varejo", "LWSA3": "Tecnologia",

    # ── Saúde & Farmacêutico ────────────────────────────────────────────────────
    "RDOR3": "Saúde", "HAPV3": "Saúde", "GNDI3": "Saúde",
    "FLRY3": "Saúde", "DASA3": "Saúde", "QUAL3": "Saúde",
    "ODPV3": "Saúde", "MATD3": "Saúde",
    "HYPE3": "Farmacêutico", "PNVL3": "Farmacêutico",
    "RAIA3": "Farmacêutico", "RADL3": "Farmacêutico", "BLAU3": "Farmacêutico",

    # ── Tecnologia ──────────────────────────────────────────────────────────────
    "TOTVS3": "Tecnologia", "TOTS3": "Tecnologia",
    "INTB3": "Tecnologia", "MOSI3": "Tecnologia",
    "POSI3": "Tecnologia", "BRIT3": "Tecnologia",

    # ── Telecom ─────────────────────────────────────────────────────────────────
    "VIVT3": "Telecom", "TIMS3": "Telecom",
    "OIBR3": "Telecom", "OIBR4": "Telecom",

    # ── Imobiliário (Construtoras) ──────────────────────────────────────────────
    "CYRE3": "Construção Civil", "MRVE3": "Construção Civil",
    "EVEN3": "Construção Civil", "EZTC3": "Construção Civil",
    "JHSF3": "Construção Civil", "TEND3": "Construção Civil",
    "LAVV3": "Construção Civil", "DIRR3": "Construção Civil",
    "PLPL3": "Construção Civil", "CALI3": "Construção Civil", "CALI4": "Construção Civil",

    # ── Saneamento (UNITs e ONs) ────────────────────────────────────────────────
    "SAPR11": "Saneamento", "SAPR3": "Saneamento", "SAPR4": "Saneamento",
    "ISAE3": "Energia Elétrica", "ISAE4": "Energia Elétrica",  # Isa Cteep / Taesa
    "TAEE3": "Energia Elétrica", "TAEE4": "Energia Elétrica", "TAEE11": "Energia Elétrica",

    # ── Participações / Holding ─────────────────────────────────────────────────
    "BRAP3": "Mineração", "BRAP4": "Mineração",  # Bradespar (participação Vale)
    "DEXP3": "Financeiro",   # Dex Holdings

    # ── Logística / Transportes ─────────────────────────────────────────────────
    "RAIL3": "Logística", "CCRO3": "Logística", "ECOR3": "Logística",
    "STBP3": "Logística", "TGMA3": "Logística", "SIMH3": "Logística",
    "VAMO3": "Locação", "RENT3": "Locação", "MOVI3": "Locação", "LOCA3": "Locação",

    # ── Indústria / Aeroespacial ────────────────────────────────────────────────
    "WEGE3": "Indústria", "EMBR3": "Aeroespacial",
    "TUPY3": "Indústria", "KEPL3": "Indústria",
    "RAPT3": "Indústria", "RAPT4": "Indústria", "FRAS3": "Indústria",
    "ROMI3": "Indústria",

    # ── Educação ────────────────────────────────────────────────────────────────
    "YDUQ3": "Educação", "COGN3": "Educação",
    "SEER3": "Educação", "ANIM3": "Educação",
}



# Tickers que terminam em 11 mas NÃO são FII (UNITs de empresas)
_UNITS_NAO_FII = {
    "SAPR11", "SAPR11F", "ENGI11", "TAEE11", "KLBN11", "SANB11",
    "SULA11", "BPAC11", "BRSR6",
}

# Renda fixa e produtos não-ações
_RENDA_FIXA = {"CDB", "LCI", "LCA", "CRI", "CRA", "DEBENTURE", "TESOURO", "CFF"}

# Prefixos de tickers sintéticos para Tesouro Direto (gerados pelo xp_import_service)
_TESOURO_PREFIXES = ("TSELIC", "TIPCA", "TPRE", "TEDUCA", "TRENDA", "TESOUR")


def get_sector(ticker: str, asset_type: str = "stock") -> str:
    """Retorna o setor do ativo."""
    t = ticker.upper().strip()

    # asset_type explícito para Tesouro e Renda Fixa
    if asset_type == "tesouro":
        return "Tesouro Direto"
    if asset_type == "renda_fixa":
        return "Renda Fixa"
    if asset_type == "fundo_rf":
        return "Fundo RF"
    if asset_type == "etf":
        return "ETF"

    # Ticker com sufixo F = mercado fracionário → usa setor do ticker base
    base = t[:-1] if t.endswith("F") and len(t) > 4 else t

    # Verificação explícita no mapa primeiro (pode sobrescrever regras de sufixo)
    if base in SECTOR_MAP:
        return SECTOR_MAP[base]
    if t in SECTOR_MAP:
        return SECTOR_MAP[t]

    # UNITs de empresas que terminam em 11 (não são FIIs)
    if t in _UNITS_NAO_FII or base in _UNITS_NAO_FII:
        return SECTOR_MAP.get(base, SECTOR_MAP.get(t, "Outros"))

    # Tickers sintéticos do Tesouro Direto
    for prefix in _TESOURO_PREFIXES:
        if t.startswith(prefix):
            return "Tesouro Direto"

    # Renda fixa por prefixo de produto
    for rfix in _RENDA_FIXA:
        if t.startswith(rfix):
            return "Renda Fixa"

    # FIIs: sufixo 11, 11B, 11P ou asset_type = fii
    suffix = t[4:].lower() if len(t) > 4 else ""
    if suffix in ("11", "11b", "11p", "15") or asset_type == "fii":
        return "FII"

    return "Outros"
