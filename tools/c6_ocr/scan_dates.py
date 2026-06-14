"""
scan_dates.py — sinaliza transações cuja PRIMEIRA data não é um DD/MM válido
(erro de OCR na data). A reconciliação por valor (verify_c6.py) não pega isso,
porque data errada não muda a soma.

Uso:
    python scan_dates.py EXTRATO_pesquisavel.pdf
"""
import re
import sys
import pdfplumber

tipo = re.compile(r"(Sa[ií]da|Entrada|Entradas|Pagamento|D[eé]bito|Debito|Outros)", re.I)
val = re.compile(r"R\$\s?[\d\.]+,\d{2}\s*$")


def main(pdf_path):
    lines = []
    with pdfplumber.open(pdf_path) as pdf:
        for p in pdf.pages:
            lines += (p.extract_text() or "").split("\n")

    bad, n_tx = [], 0
    for l in lines:
        ls = l.strip()
        if val.search(ls) and tipo.search(ls) and "Entradas:" not in ls:
            n_tx += 1
            if not re.match(r"^\d{2}/\d{2}\b", ls):
                bad.append(ls)
    print("transacoes candidatas:", n_tx)
    print("com 1a data invalida :", len(bad))
    for b in bad:
        print("   ", repr(b))
    return 0 if not bad else 2


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    sys.exit(main(sys.argv[1]))
