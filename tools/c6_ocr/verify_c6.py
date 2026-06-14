"""
verify_c6.py — valida um PDF C6 pesquisável somando entradas/saídas de cada mês
e comparando com os totais que o próprio extrato imprime no cabeçalho do mês.
Status "OK" = bateu ao centavo; "verificar" = revisar manualmente.

Uso:
    python verify_c6.py EXTRATO_pesquisavel.pdf
"""
import re
import sys
import pdfplumber

NOME_MES = {f"{i:02d}": m for i, m in enumerate(
    "_ Janeiro Fevereiro Marco Abril Maio Junho Julho Agosto "
    "Setembro Outubro Novembro Dezembro".split())}

re_tx = re.compile(r"^(\d{2}/\d{2})\b.*?R\$\s?([\d\.]+,\d{2})\s*$")
# cabeçalho identificado pelo intervalo de datas (imune a erro de OCR no nome do mês)
re_head = re.compile(
    r"(?<!\d)(\d{2})/(\d{2})/(\d{4})\s*-\s*\d{2}/\d{2}/\d{4}"
    r".*?Entradas[:.]?\s*R\$\s?([\d\.]+,\d{2})"
    r".*?Sa[ií]das[:.]?\s*R\$\s?([\d\.]+,\d{2})", re.I)


def brl(s):
    s = s.strip().replace(".", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def main(pdf_path):
    lines = []
    with pdfplumber.open(pdf_path) as pdf:
        for p in pdf.pages:
            lines += (p.extract_text() or "").split("\n")

    months = []  # [nome, ano, ent_print, sai_print, ent_lido, sai_lido, n]
    for l in lines:
        m = re_head.search(l)
        if m:
            nome = NOME_MES.get(m.group(2), m.group(2))
            months.append([nome, m.group(3), brl(m.group(4)), brl(m.group(5)),
                           0.0, 0.0, 0])

    cur, mi = None, -1
    for l in lines:
        if re_head.search(l):
            mi += 1
            cur = months[mi] if mi < len(months) else None
            continue
        if cur is None:
            continue
        mt = re_tx.match(l.strip())
        if not mt:
            continue
        v = brl(mt.group(2))
        if v is None:
            continue
        if re.search(r"-\s*R\$", l):
            cur[5] += v   # saída
        else:
            cur[4] += v   # entrada
        cur[6] += 1

    def fmt(x):
        return f"{x:,.2f}" if x is not None else "—"

    print(f"{'Mês':<16}{'Ent.lido':>13}{'Ent.extrato':>14}"
          f"{'Saí.lido':>13}{'Saí.extrato':>14}  {'n':>3}  status")
    print("-" * 92)
    all_ok = True
    for nome, ano, ep, sp, el, sl, n in months:
        ok = (ep is not None and abs(el - ep) < 0.05
              and sp is not None and abs(sl - sp) < 0.05)
        all_ok = all_ok and ok
        status = "OK" if ok else "verificar"
        print(f"{nome+' '+ano:<16}{fmt(el):>13}{fmt(ep):>14}"
              f"{fmt(sl):>13}{fmt(sp):>14}  {n:>3}  {status}")
    return 0 if all_ok else 2


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    sys.exit(main(sys.argv[1]))
