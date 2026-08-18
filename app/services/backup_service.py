"""Copias de seguridad de la base local de CommerceFlow."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sqlite3
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"
BRANDING_DIR = DATA_DIR / "branding"


def create_backup(
    destination: str | Path,
) -> Path:
    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            "No existe la base local para respaldar."
        )

    path = Path(destination)

    if path.suffix.lower() != ".zip":
        path = path.with_suffix(".zip")

    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_copy = DATA_DIR / "_priceflow_backup.sqlite3"

    try:
        source = sqlite3.connect(DATABASE_PATH)
        target = sqlite3.connect(temporary_copy)
        with target:
            source.backup(target)
        target.close()
        source.close()

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with zipfile.ZipFile(
            path,
            "w",
            zipfile.ZIP_DEFLATED,
        ) as archive:
            archive.write(
                temporary_copy,
                arcname="priceflow.sqlite3",
            )
            if BRANDING_DIR.exists():
                for branding_file in BRANDING_DIR.iterdir():
                    if branding_file.is_file():
                        archive.write(
                            branding_file,
                            arcname=f"branding/{branding_file.name}",
                        )

            archive.writestr(
                "LEEME.txt",
                (
                    "Copia de seguridad de CommerceFlow\n"
                    f"Creada: {timestamp}\n\n"
                    "Contiene catálogo logístico, tarifas, estrategia, "
                    "stock persistente, historial, ventas ML, listas "
                    "mayoristas e identidad visual.\n"
                ),
            )
    finally:
        if temporary_copy.exists():
            temporary_copy.unlink()

    return path
