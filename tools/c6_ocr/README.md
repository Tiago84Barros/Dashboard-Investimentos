# C6 OCR — extrato em PDF só-imagem → PDF pesquisável

Os extratos do C6 baixados via **"Microsoft Print to PDF"** saem rasterizados:
**0 caracteres extraíveis, só imagens** (~50 por página). Qualquer importador que
leia a *camada de texto* falha com algo como *"O PDF não retornou texto extraível"*.

Estas ferramentas convertem esse PDF-imagem num **PDF pesquisável** (visual idêntico
+ camada de texto real), validando os valores contra os totais que o próprio extrato
imprime no cabeçalho de cada mês.

## Instalação

```bash
pip install -r requirements.txt
```

Roda offline (OCR via `rapidocr-onnxruntime`, baixa os modelos ONNX na 1ª execução).
Não precisa do binário do Tesseract.

## Uso

```bash
# 1) gerar o PDF pesquisável
python build_searchable_c6.py extrato.pdf            # -> extrato_pesquisavel.pdf

# 2) validar valores (entradas/saídas por mês vs. totais impressos)
python verify_c6.py extrato_pesquisavel.pdf

# 3) checar datas com erro de OCR (a validação por valor não pega)
python scan_dates.py extrato_pesquisavel.pdf
```

`verify_c6.py` mostra "OK" quando entradas e saídas batem **ao centavo** com o
total que o extrato imprime; "verificar" quando há divergência para revisar.

## Como funciona

- `build_searchable_c6.py`: renderiza cada página com `pypdfium2`, roda OCR,
  agrupa o texto em **linhas** (com no máximo **um valor monetário por linha**,
  para não colar duas transações), normaliza a moeda (`RS`→`R$`, vírgula decimal
  lida como ponto) e sobrepõe texto **invisível** nas coordenadas via `reportlab`.
- `verify_c6.py`: reconciliação por mês contra os totais oficiais do cabeçalho.
- `scan_dates.py`: sinaliza transações cuja 1ª data não é `DD/MM` válido.

## Limites

OCR não é 100%. Sempre rode `verify_c6.py` e `scan_dates.py` e revise as linhas
sinalizadas antes de confiar nos dados. Erros típicos já tratados: `R$2.000.00`
(vírgula virou ponto) e duas transações coladas numa linha. Erros de **data**
pontuais podem exigir correção manual.
