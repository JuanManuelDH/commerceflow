"""Identidad visual persistente de CommerceFlow."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import shutil
import sqlite3


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"
BRANDING_DIR = DATA_DIR / "branding"
ALLOWED_LOGO_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


@dataclass(slots=True, frozen=True)
class BrandingConfig:
    display_name: str = "CommerceFlow"
    subtitle: str = "Inteligencia comercial"
    logo_path: str = ""


def _clean_text(value: object, maximum: int) -> str:
    return " ".join(str(value or "").strip().split())[:maximum]


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS visual_branding (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            display_name TEXT NOT NULL DEFAULT 'CommerceFlow',
            subtitle TEXT NOT NULL DEFAULT 'Inteligencia comercial',
            logo_path TEXT NOT NULL DEFAULT ''
        )
        """
    )
    connection.commit()
    return connection


def load_branding() -> BrandingConfig:
    with closing(_connect()) as connection:
        row = connection.execute(
            """
            SELECT display_name, subtitle, logo_path
            FROM visual_branding
            WHERE id = 1
            """
        ).fetchone()

    if row is None:
        return BrandingConfig()

    logo_path = str(row["logo_path"] or "")
    if logo_path and not Path(logo_path).exists():
        recovered = next(
            (
                candidate
                for candidate in BRANDING_DIR.glob("priceflow_logo.*")
                if candidate.is_file()
            ),
            None,
        )
        logo_path = str(recovered) if recovered is not None else ""

    return BrandingConfig(
        display_name=_clean_text(row["display_name"], 60) or "CommerceFlow",
        subtitle=_clean_text(row["subtitle"], 90) or "Inteligencia comercial",
        logo_path=logo_path,
    )


def save_branding(
    display_name: str,
    subtitle: str,
) -> BrandingConfig:
    current = load_branding()
    name = _clean_text(display_name, 60)
    tagline = _clean_text(subtitle, 90)

    if not name:
        raise ValueError("El nombre visible no puede quedar vacío.")

    if not tagline:
        tagline = "Inteligencia comercial"

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO visual_branding (
                id,
                display_name,
                subtitle,
                logo_path
            )
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                display_name = excluded.display_name,
                subtitle = excluded.subtitle,
                logo_path = excluded.logo_path
            """,
            (name, tagline, current.logo_path),
        )
        connection.commit()

    return BrandingConfig(
        display_name=name,
        subtitle=tagline,
        logo_path=current.logo_path,
    )


def import_brand_logo(source: str | Path) -> BrandingConfig:
    source_path = Path(source)

    if not source_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {source_path}")

    suffix = source_path.suffix.lower()
    if suffix not in ALLOWED_LOGO_SUFFIXES:
        raise ValueError(
            "El logo debe ser PNG, JPG, JPEG, WEBP o BMP."
        )

    BRANDING_DIR.mkdir(parents=True, exist_ok=True)

    for existing in BRANDING_DIR.glob("priceflow_logo.*"):
        try:
            existing.unlink()
        except OSError:
            pass

    destination = BRANDING_DIR / f"priceflow_logo{suffix}"
    shutil.copy2(source_path, destination)
    current = load_branding()

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO visual_branding (
                id,
                display_name,
                subtitle,
                logo_path
            )
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                display_name = excluded.display_name,
                subtitle = excluded.subtitle,
                logo_path = excluded.logo_path
            """,
            (
                current.display_name,
                current.subtitle,
                str(destination),
            ),
        )
        connection.commit()

    return BrandingConfig(
        display_name=current.display_name,
        subtitle=current.subtitle,
        logo_path=str(destination),
    )


def clear_brand_logo() -> BrandingConfig:
    current = load_branding()

    if current.logo_path:
        try:
            Path(current.logo_path).unlink()
        except OSError:
            pass

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO visual_branding (
                id,
                display_name,
                subtitle,
                logo_path
            )
            VALUES (1, ?, ?, '')
            ON CONFLICT(id) DO UPDATE SET
                display_name = excluded.display_name,
                subtitle = excluded.subtitle,
                logo_path = ''
            """,
            (current.display_name, current.subtitle),
        )
        connection.commit()

    return BrandingConfig(
        display_name=current.display_name,
        subtitle=current.subtitle,
        logo_path="",
    )
