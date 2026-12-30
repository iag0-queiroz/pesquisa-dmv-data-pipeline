"""M15: falha se o Git rastreia PDF, xlsx, db ou csv fora de examples/."""
import subprocess
import sys

PROIBIDOS = (".pdf", ".xlsx", ".db", ".csv", ".env")


def main() -> int:
    arquivos = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                              check=True).stdout.splitlines()
    ruins = [a for a in arquivos if a.lower().endswith(PROIBIDOS) and not a.startswith("examples/")]
    for a in ruins:
        print("RASTREADO FORA DE examples/:", a)
    print("OK" if not ruins else "FALHOU")
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
