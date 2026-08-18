"""Configuración comercial y fiscal persistente para CommerceFlow Desktop."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import sqlite3


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"


@dataclass(slots=True, frozen=True)
class StrategyConfig:
    rentabilidad_neta: float = 10.0
    descuento_visible: float = 15.0
    comision_ml: float = 14.0
    publicidad: float = 5.0

    # Impuestos no recuperables: IIBB, tasas o reservas que sí son costo.
    impuestos: float = 2.0
    otros_variables: float = 0.0

    costo_fijo: float = 0.0
    embalaje: float = 0.0
    umbral_envio: float = 33000.0
    umbral_tarifa_alta: float = 50000.0
    factor_volumetrico: float = 4000.0
    redondeo: str = "TERMINAR_990"

    # Perfil fiscal. SIMPLE conserva exactamente la lógica histórica.
    fiscal_mode: str = "SIMPLE"
    iva_venta: float = 21.0
    iva_compras: float = 21.0
    iva_cargos_ml: float = 21.0
    costos_incluyen_iva: bool = True
    cargos_ml_incluyen_iva: bool = True

    # Pago a cuenta / efecto de caja. No reduce utilidad económica.
    percepciones_pago_cuenta: float = 0.0


ROUNDING_OPTIONS = {
    "TERMINAR_990": "Terminar en 990",
    "MULTIPLO_100": "Múltiplo de 100",
    "MULTIPLO_500": "Múltiplo de 500",
    "NINGUNO": "Sin redondeo",
}

FISCAL_MODE_OPTIONS = {
    "SIMPLE": "Comercial / caja histórica",
    "RESPONSABLE_INSCRIPTO": "Responsable inscripto · neto de IVA",
}


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS strategy_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            rentabilidad_neta REAL NOT NULL,
            descuento_visible REAL NOT NULL,
            comision_ml REAL NOT NULL,
            publicidad REAL NOT NULL,
            impuestos REAL NOT NULL,
            otros_variables REAL NOT NULL,
            costo_fijo REAL NOT NULL,
            embalaje REAL NOT NULL,
            umbral_envio REAL NOT NULL,
            umbral_tarifa_alta REAL NOT NULL,
            factor_volumetrico REAL NOT NULL,
            redondeo TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            fiscal_mode TEXT NOT NULL DEFAULT 'SIMPLE',
            iva_venta REAL NOT NULL DEFAULT 21,
            iva_compras REAL NOT NULL DEFAULT 21,
            iva_cargos_ml REAL NOT NULL DEFAULT 21,
            costos_incluyen_iva INTEGER NOT NULL DEFAULT 1,
            cargos_ml_incluyen_iva INTEGER NOT NULL DEFAULT 1,
            percepciones_pago_cuenta REAL NOT NULL DEFAULT 0
        )
        """
    )

    existing = {
        str(row["name"])
        for row in connection.execute(
            "PRAGMA table_info(strategy_config)"
        ).fetchall()
    }

    migrations = {
        "fiscal_mode": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN fiscal_mode TEXT NOT NULL DEFAULT 'SIMPLE'"
        ),
        "iva_venta": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN iva_venta REAL NOT NULL DEFAULT 21"
        ),
        "iva_compras": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN iva_compras REAL NOT NULL DEFAULT 21"
        ),
        "iva_cargos_ml": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN iva_cargos_ml REAL NOT NULL DEFAULT 21"
        ),
        "costos_incluyen_iva": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN costos_incluyen_iva INTEGER NOT NULL DEFAULT 1"
        ),
        "cargos_ml_incluyen_iva": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN cargos_ml_incluyen_iva INTEGER NOT NULL DEFAULT 1"
        ),
        "percepciones_pago_cuenta": (
            "ALTER TABLE strategy_config "
            "ADD COLUMN percepciones_pago_cuenta REAL NOT NULL DEFAULT 0"
        ),
    }

    for column, sql in migrations.items():
        if column not in existing:
            connection.execute(sql)

    connection.commit()
    return connection


def validate_strategy(config: StrategyConfig) -> None:
    percentage_fields = {
        "Margen de contribución objetivo": config.rentabilidad_neta,
        "Descuento visible": config.descuento_visible,
        "Comisión Mercado Libre": config.comision_ml,
        "Publicidad": config.publicidad,
        "IIBB y otros impuestos no recuperables": config.impuestos,
        "Otros cargos variables": config.otros_variables,
        "IVA de venta": config.iva_venta,
        "IVA de compras": config.iva_compras,
        "IVA de cargos ML": config.iva_cargos_ml,
        "Percepciones / pagos a cuenta": config.percepciones_pago_cuenta,
    }

    for label, value in percentage_fields.items():
        if value < 0 or value >= 100:
            raise ValueError(
                f"{label} debe estar entre 0% y 99,99%."
            )

    if config.fiscal_mode not in FISCAL_MODE_OPTIONS:
        raise ValueError("El modo fiscal no es válido.")

    if config.fiscal_mode == "SIMPLE":
        denominator = 1.0 - (
            config.rentabilidad_neta
            + config.comision_ml
            + config.publicidad
            + config.impuestos
            + config.otros_variables
        ) / 100.0
    else:
        sale_factor = 1.0 + config.iva_venta / 100.0
        charge_factor = (
            1.0 + config.iva_cargos_ml / 100.0
            if config.cargos_ml_incluyen_iva
            else 1.0
        )
        target_margin = config.rentabilidad_neta / 100.0
        ml_rate_net = (
            config.comision_ml + config.publicidad
        ) / 100.0 / charge_factor
        nonrecoverable_rate = (
            config.impuestos + config.otros_variables
        ) / 100.0
        denominator = (
            (1.0 - target_margin) / sale_factor
            - ml_rate_net
            - nonrecoverable_rate
        )

    if denominator <= 0:
        raise ValueError(
            "La combinación de margen, cargos e impuestos "
            "no permite calcular un precio válido."
        )

    if config.costo_fijo < 0 or config.embalaje < 0:
        raise ValueError("Los cargos fijos no pueden ser negativos.")

    if config.umbral_envio <= 0:
        raise ValueError(
            "El umbral inicial de envío debe ser mayor a cero."
        )

    if config.umbral_tarifa_alta <= config.umbral_envio:
        raise ValueError(
            "El umbral de tarifa alta debe ser mayor "
            "al umbral inicial de envío."
        )

    if config.factor_volumetrico <= 0:
        raise ValueError(
            "El factor volumétrico debe ser mayor a cero."
        )

    if config.redondeo not in ROUNDING_OPTIONS:
        raise ValueError("La opción de redondeo no es válida.")


def load_strategy() -> StrategyConfig:
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT *
            FROM strategy_config
            WHERE id = 1
            """
        ).fetchone()

    if row is None:
        return StrategyConfig()

    keys = set(row.keys())

    return StrategyConfig(
        rentabilidad_neta=float(row["rentabilidad_neta"]),
        descuento_visible=float(row["descuento_visible"]),
        comision_ml=float(row["comision_ml"]),
        publicidad=float(row["publicidad"]),
        impuestos=float(row["impuestos"]),
        otros_variables=float(row["otros_variables"]),
        costo_fijo=float(row["costo_fijo"]),
        embalaje=float(row["embalaje"]),
        umbral_envio=float(row["umbral_envio"]),
        umbral_tarifa_alta=float(row["umbral_tarifa_alta"]),
        factor_volumetrico=float(row["factor_volumetrico"]),
        redondeo=str(row["redondeo"]),
        fiscal_mode=(
            str(row["fiscal_mode"])
            if "fiscal_mode" in keys
            else "SIMPLE"
        ),
        iva_venta=(
            float(row["iva_venta"])
            if "iva_venta" in keys
            else 21.0
        ),
        iva_compras=(
            float(row["iva_compras"])
            if "iva_compras" in keys
            else 21.0
        ),
        iva_cargos_ml=(
            float(row["iva_cargos_ml"])
            if "iva_cargos_ml" in keys
            else 21.0
        ),
        costos_incluyen_iva=(
            bool(row["costos_incluyen_iva"])
            if "costos_incluyen_iva" in keys
            else True
        ),
        cargos_ml_incluyen_iva=(
            bool(row["cargos_ml_incluyen_iva"])
            if "cargos_ml_incluyen_iva" in keys
            else True
        ),
        percepciones_pago_cuenta=(
            float(row["percepciones_pago_cuenta"])
            if "percepciones_pago_cuenta" in keys
            else 0.0
        ),
    )


def save_strategy(config: StrategyConfig) -> StrategyConfig:
    validate_strategy(config)
    updated_at = datetime.now(timezone.utc).isoformat()

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO strategy_config (
                id,
                rentabilidad_neta,
                descuento_visible,
                comision_ml,
                publicidad,
                impuestos,
                otros_variables,
                costo_fijo,
                embalaje,
                umbral_envio,
                umbral_tarifa_alta,
                factor_volumetrico,
                redondeo,
                updated_at,
                fiscal_mode,
                iva_venta,
                iva_compras,
                iva_cargos_ml,
                costos_incluyen_iva,
                cargos_ml_incluyen_iva,
                percepciones_pago_cuenta
            )
            VALUES (
                1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(id) DO UPDATE SET
                rentabilidad_neta = excluded.rentabilidad_neta,
                descuento_visible = excluded.descuento_visible,
                comision_ml = excluded.comision_ml,
                publicidad = excluded.publicidad,
                impuestos = excluded.impuestos,
                otros_variables = excluded.otros_variables,
                costo_fijo = excluded.costo_fijo,
                embalaje = excluded.embalaje,
                umbral_envio = excluded.umbral_envio,
                umbral_tarifa_alta = excluded.umbral_tarifa_alta,
                factor_volumetrico = excluded.factor_volumetrico,
                redondeo = excluded.redondeo,
                updated_at = excluded.updated_at,
                fiscal_mode = excluded.fiscal_mode,
                iva_venta = excluded.iva_venta,
                iva_compras = excluded.iva_compras,
                iva_cargos_ml = excluded.iva_cargos_ml,
                costos_incluyen_iva = excluded.costos_incluyen_iva,
                cargos_ml_incluyen_iva = excluded.cargos_ml_incluyen_iva,
                percepciones_pago_cuenta =
                    excluded.percepciones_pago_cuenta
            """,
            (
                config.rentabilidad_neta,
                config.descuento_visible,
                config.comision_ml,
                config.publicidad,
                config.impuestos,
                config.otros_variables,
                config.costo_fijo,
                config.embalaje,
                config.umbral_envio,
                config.umbral_tarifa_alta,
                config.factor_volumetrico,
                config.redondeo,
                updated_at,
                config.fiscal_mode,
                config.iva_venta,
                config.iva_compras,
                config.iva_cargos_ml,
                int(config.costos_incluyen_iva),
                int(config.cargos_ml_incluyen_iva),
                config.percepciones_pago_cuenta,
            ),
        )
        connection.commit()

    return config
