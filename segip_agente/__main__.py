"""Permite ejecutar el paquete directamente con ``python3 -m segip_agente [demo|pruebas|interactivo|web]``."""
from __future__ import annotations

import sys

from segip_agente.agente_bdi import AgenteBDI
from segip_agente.entornos import demo, entorno_interactivo, pruebas
from segip_agente.servidor_web import main as run_web


def main() -> None:
    modo = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if modo == "web":
        run_web()
    elif modo == "interactivo":
        AgenteBDI({"mayor_18"}, entorno_interactivo).ejecutar()
    elif modo == "pruebas":
        pruebas()
    else:
        demo()


if __name__ == "__main__":
    main()
