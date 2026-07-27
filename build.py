"""
Gera o estudos.html final embutindo o motor Python e a base do edital.

    python build.py

Por que embutir em vez de carregar por fetch(): assim o arquivo abre direto do
disco (file://), sem servidor e sem esbarrar em CORS, e continua funcionando
publicado no GitHub Pages.
"""

from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
TEMPLATE = RAIZ / "app" / "template.html"
SAIDA = RAIZ / "estudos.html"

FONTES = {
    "/*__PLANNER_PY__*/": RAIZ / "engine" / "planner.py",
    "/*__BRIDGE_PY__*/": RAIZ / "engine" / "bridge.py",
    "/*__BASE_JSON__*/": RAIZ / "data" / "base_dmae.json",
}


def main() -> None:
    html = TEMPLATE.read_text(encoding="utf-8")

    for marcador, caminho in FONTES.items():
        if not caminho.exists():
            raise SystemExit(f"faltando {caminho.relative_to(RAIZ)} — rode engine/parse_edital.py antes")
        conteudo = caminho.read_text(encoding="utf-8")
        if caminho.suffix == ".json":
            # normaliza o JSON para reduzir o tamanho do arquivo final
            conteudo = json.dumps(json.loads(conteudo), ensure_ascii=False, separators=(",", ":"))
        # json.dumps produz um literal de string JS valido e ja escapa
        # </script>, aspas e quebras de linha
        literal = json.dumps(conteudo, ensure_ascii=False).replace("</", "<\\/")
        html = html.replace(f'{marcador}""', literal)

    if "/*__" in html:
        restantes = [m for m in FONTES if m in html]
        raise SystemExit(f"marcadores nao substituidos: {restantes}")

    SAIDA.write_text(html, encoding="utf-8")
    kb = SAIDA.stat().st_size // 1024
    print(f"estudos.html gerado ({kb} KB)")
    for marcador, caminho in FONTES.items():
        print(f"  embutido: {caminho.relative_to(RAIZ)} ({caminho.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
