# Nomad Import Module

Módulo de importação robusta de notas da Nomad com pipeline:

1. Extração (`pdfplumber`) de texto + tabelas
2. Filtragem de linhas relevantes
3. Parsing de operações
4. Normalização de campos
5. Consolidação de frações por `trade_date + symbol + action + price`
6. Exportação em DataFrame, JSON e lista serializável

## Estrutura

- `parser/parser_nomad.py`
- `services/normalizer.py`
- `services/consolidator.py`
- `services/exporter.py`
- `services/pipeline.py`
- `models/trade.py`
- `utils/number_parser.py`
- `utils/logging_utils.py`
