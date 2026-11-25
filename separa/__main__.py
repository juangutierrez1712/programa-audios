"""Punto de entrada único.

    python -m separa                 → interfaz
    python -m separa proyecto.separa → interfaz abriendo un proyecto
    python -m separa --engine ...    → motor de separación (proceso hijo)
"""
import multiprocessing
import sys


def main() -> int:
    multiprocessing.freeze_support()
    argv = sys.argv[1:]
    if argv[:1] == ["--engine"]:
        from separa.engine.worker import main as engine_main
        return engine_main(argv[1:])
    from separa.ui.app import run_app
    return run_app(argv)


if __name__ == "__main__":
    sys.exit(main())
