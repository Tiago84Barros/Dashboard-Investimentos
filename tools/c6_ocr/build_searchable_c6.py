"""
build_searchable_c6.py — converte um extrato C6 em PDF só-imagem
(gerado por 'Microsoft Print to PDF') num PDF PESQUISÁVEL.

Mantém a imagem original de cada página e sobrepõe uma camada de TEXTO REAL
invisível, agrupada em linhas, com a moeda normalizada e no máximo um valor
monetário por linha (para duas transações nunca colarem). Resultado: visual
idêntico ao original + texto extraível por pdfplumber/PyPDF, que é o que o
importador de extrato precisa.

Uso:
    python build_searchable_c6.py ENTRADA.pdf [SAIDA.pdf]

Depois, confira os valores com:
    python verify_c6.py SAIDA.pdf
"""
from __future__ import annotations

import io
import os
import re
import sys
import statistics

import pypdfium2 as pdfium
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from rapidocr_onnxruntime import RapidOCR

SCALE = 3.0  # multiplicador de DPI usado na renderização para o OCR


def normalize(text: str) -> str:
    # R$ com erros de OCR (RS, Rs, R5) -> R$
    text = re.sub(r"\bR[\$S5s]", "R$", text)
    # vírgula decimal lida como ponto: R$2.000.00 -> R$2.000,00
    # (troca o ponto que antecede exatamente os 2 dígitos finais do valor)
    text = re.sub(r"(R\$\s?[\d.]*\d)\.(\d{2})(?!\d)", r"\1,\2", text)
    return text


def group_lines(result):
    """Agrupa as caixas do OCR em linhas (por y). Se uma linha acabar com mais
    de um valor monetário (duas transações coladas), re-separa em sub-linhas."""
    items = []
    for box, text, _conf in result or []:
        if not text or not text.strip():
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({
            "x0": min(xs), "x1": max(xs),
            "y0": min(ys), "y1": max(ys),
            "cy": (min(ys) + max(ys)) / 2,
            "h": max(ys) - min(ys),
            "t": text.strip(),
        })
    if not items:
        return []
    items.sort(key=lambda d: d["cy"])
    med_h = statistics.median(d["h"] for d in items)
    thr = med_h * 0.6

    lines, cur = [], [items[0]]
    for it in items[1:]:
        if abs(it["cy"] - cur[-1]["cy"]) <= thr:
            cur.append(it)
        else:
            lines.append(cur); cur = [it]
    lines.append(cur)

    money = re.compile(r"R[\$S5s]\s?\d")

    def emit(ln):
        ln.sort(key=lambda d: d["x0"])
        return {
            "x0": min(d["x0"] for d in ln),
            "y0": min(d["y0"] for d in ln),
            "y1": max(d["y1"] for d in ln),
            "h": statistics.median(d["h"] for d in ln),
            "t": normalize(" ".join(d["t"] for d in ln)),
        }

    out = []
    for ln in lines:
        if sum(1 for d in ln if money.search(d["t"])) <= 1:
            out.append(emit(ln))
            continue
        # duas transações coladas: re-separa por gaps de y mais finos
        sub = sorted(ln, key=lambda d: d["cy"])
        groups, cluster = [], [sub[0]]
        sthr = med_h * 0.35
        for it in sub[1:]:
            if abs(it["cy"] - cluster[-1]["cy"]) <= sthr:
                cluster.append(it)
            else:
                groups.append(cluster); cluster = [it]
        groups.append(cluster)
        out.extend(emit(g) for g in groups)
    return out


def build(src_path: str, out_path: str) -> None:
    ocr = RapidOCR()
    src = pdfium.PdfDocument(src_path)
    c = None
    for i in range(len(src)):
        page = src[i]
        pw_pt, ph_pt = page.get_size()
        img = page.render(scale=SCALE).to_pil().convert("RGB")

        if c is None:
            c = canvas.Canvas(out_path, pagesize=(pw_pt, ph_pt))
        else:
            c.setPageSize((pw_pt, ph_pt))

        buf = io.BytesIO(); img.save(buf, format="PNG"); buf.seek(0)
        c.drawImage(ImageReader(buf), 0, 0, width=pw_pt, height=ph_pt)

        result, _ = ocr(img)
        for ln in group_lines(result):
            x_pt = ln["x0"] / SCALE
            h_pt = ln["h"] / SCALE
            ry = ph_pt - (ln["y1"] / SCALE) + h_pt * 0.15
            t = c.beginText(x_pt, ry)
            t.setFont("Helvetica", max(4.0, h_pt * 0.85))
            t.setTextRenderMode(3)  # invisível
            t.textLine(ln["t"])
            c.drawText(t)
        c.showPage()
        print(f"pag {i+1}/{len(src)} ok")
    c.save()
    print("salvo:", out_path)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else (
        os.path.splitext(src_path)[0] + "_pesquisavel.pdf")
    build(src_path, out_path)
