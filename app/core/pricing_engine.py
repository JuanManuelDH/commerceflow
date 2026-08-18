"""Motor de precios Mercado Libre de CommerceFlow Desktop.

Porta la lógica validada de la versión Google Sheets:
- margen de contribución estimado sobre la venta final;
- descuento visible;
- comisión, publicidad, impuestos y otros variables;
- costo por unidad para ventas menores al umbral de envío;
- envío para ventas iguales o superiores al umbral;
- mayor entre peso físico y volumétrico;
- resolución iterativa de la banda logística;
- redondeo comercial hacia arriba.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import math
import sqlite3

import pandas as pd

from app.services.strategy_service import StrategyConfig, validate_strategy
from app.core.fiscal_engine import (
    calculate_fiscal_breakdown,
    required_gross_sale_price,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "priceflow.sqlite3"

ITERATIONS = 12
UNIT_BAND_2 = 16000.0
UNIT_BAND_3 = 24000.0


@dataclass(slots=True, frozen=True)
class LogisticsData:
    physical_weight_kg: float
    height_cm: float
    width_cm: float
    length_cm: float
    volumetric_weight_kg: float
    billable_weight_kg: float


@dataclass(slots=True, frozen=True)
class ShippingRate:
    min_weight_kg: float
    max_weight_kg: float
    medium_price: float
    high_price: float


@dataclass(slots=True, frozen=True)
class UnitRate:
    min_weight_kg: float
    max_weight_kg: float | None
    price_until_15999: float
    price_16000_23999: float
    price_24000_32999: float
    label: str


@dataclass(slots=True, frozen=True)
class PricingItem:
    pn: str
    pn_base: str
    item_type: str
    description: str
    available: float
    replacement_cost: float
    physical_weight_kg: float
    volumetric_weight_kg: float
    billable_weight_kg: float
    logistics_charge_type: str
    logistics_band: str
    unit_cost_ml: float
    shipping_ml: float
    final_customer_price: float
    publication_price: float
    visible_discount: float
    commission: float
    advertising: float
    taxes: float
    other_variables: float
    fixed_costs: float
    total_charges: float
    net_profit: float
    net_margin: float
    logistics_status: str
    status: str
    observation: str

    fiscal_mode: str = "SIMPLE"
    sale_net_of_vat: float = 0.0
    replacement_cost_net: float = 0.0
    marketplace_charges_net: float = 0.0
    vat_debit: float = 0.0
    vat_credit_product: float = 0.0
    vat_credit_marketplace: float = 0.0
    vat_credit_total: float = 0.0
    vat_balance: float = 0.0
    tax_advances: float = 0.0
    cash_profit_after_advances: float = 0.0
    cash_margin_after_advances: float = 0.0

    def as_row(self) -> dict[str, object]:
        return {
            "PN": self.pn,
            "PN BASE": self.pn_base,
            "TIPO": self.item_type,
            "DESCRIPCIÓN": self.description,
            "DISPONIBLE": self.available,
            "COSTO REPOSICIÓN": self.replacement_cost,
            "PESO FÍSICO KG": self.physical_weight_kg,
            "PESO VOLUMÉTRICO KG": self.volumetric_weight_kg,
            "PESO FACTURABLE KG": self.billable_weight_kg,
            "TIPO CARGO LOGÍSTICO": self.logistics_charge_type,
            "BANDA LOGÍSTICA": self.logistics_band,
            "COSTO POR UNIDAD ML": self.unit_cost_ml,
            "ENVÍO ML": self.shipping_ml,
            "PRECIO FINAL CLIENTE": self.final_customer_price,
            "PRECIO PUBLICACIÓN ML": self.publication_price,
            "DESCUENTO VISIBLE": self.visible_discount,
            "COMISIÓN EST.": self.commission,
            "PUBLICIDAD EST.": self.advertising,
            "IMPUESTOS EST.": self.taxes,
            "OTROS VARIABLES": self.other_variables,
            "OTROS COSTOS FIJOS": self.fixed_costs,
            "CARGOS TOTALES": self.total_charges,
            "CONTRIBUCIÓN UNITARIA EST.": self.net_profit,
            "MARGEN CONTRIBUCIÓN EST.": self.net_margin,
            "MODO FISCAL": self.fiscal_mode,
            "VENTA NETA SIN IVA": self.sale_net_of_vat,
            "COSTO REPOSICIÓN NETO": self.replacement_cost_net,
            "CARGOS NETOS ML Y FIJOS": self.marketplace_charges_net,
            "IVA DÉBITO EST.": self.vat_debit,
            "IVA CRÉDITO PRODUCTO": self.vat_credit_product,
            "IVA CRÉDITO CARGOS ML": self.vat_credit_marketplace,
            "IVA CRÉDITO TOTAL": self.vat_credit_total,
            "SALDO IVA EST.": self.vat_balance,
            "PERCEPCIONES / PAGOS A CUENTA": self.tax_advances,
            "UTILIDAD DE CAJA TRAS PAGOS A CUENTA":
                self.cash_profit_after_advances,
            "MARGEN DE CAJA TRAS PAGOS A CUENTA":
                self.cash_margin_after_advances,
            "ESTADO LOGÍSTICA": self.logistics_status,
            "ESTADO": self.status,
            "OBSERVACIÓN": self.observation,
            "PUBLICAR": "SI" if self.status == "APLICAR" else "REVISAR",
        }


@dataclass(slots=True, frozen=True)
class PricingSummary:
    source_products: int
    calculated_products: int
    applicable_products: int
    review_products: int
    without_cost: int
    with_unit_cost: int
    with_shipping: int
    without_logistics: int
    weight_outside_table: int
    low_margin: int
    net_profit_stock: float
    publishable_stock_value: float
    average_publication_price: float
    average_net_margin: float


@dataclass(slots=True)
class PricingRun:
    dataframe: pd.DataFrame
    items: list[PricingItem]
    summary: PricingSummary
    strategy: StrategyConfig
    run_id: int | None = None
    source_file: str = ""
    source_sheet: str = ""
    created_at: str = ""


def _connect() -> sqlite3.Connection:
    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            "No existe la base local de CommerceFlow. Importá logística y tarifas."
        )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def _round_money(value: float) -> float:
    return round(float(value) + 1e-12, 2)


def _apply_rounding(value: float, mode: str) -> float:
    if not math.isfinite(value) or value <= 0:
        return 0.0

    normalized = str(mode or "").upper()

    if normalized == "MULTIPLO_100":
        return float(math.ceil(value / 100.0) * 100)

    if normalized == "MULTIPLO_500":
        return float(math.ceil(value / 500.0) * 500)

    if normalized == "TERMINAR_990":
        price = math.floor(value / 1000.0) * 1000.0 + 990.0
        if price < value:
            price += 1000.0
        return price

    return float(math.ceil(value))


def _load_logistics(
    connection: sqlite3.Connection,
    pns: list[str],
    factor: float,
) -> dict[str, LogisticsData]:
    if not pns:
        return {}

    result: dict[str, LogisticsData] = {}

    # SQLite tiene un límite de variables; consultar en lotes.
    batch_size = 800

    for start in range(0, len(pns), batch_size):
        batch = pns[start:start + batch_size]
        placeholders = ",".join("?" for _ in batch)
        rows = connection.execute(
            f"""
            SELECT
                pn,
                height_cm,
                width_cm,
                length_cm,
                physical_weight_kg
            FROM logistics_catalog
            WHERE pn IN ({placeholders})
            """,
            batch,
        ).fetchall()

        for row in rows:
            height = float(row["height_cm"] or 0)
            width = float(row["width_cm"] or 0)
            length = float(row["length_cm"] or 0)
            physical = float(row["physical_weight_kg"] or 0)

            volumetric = (
                height * width * length / factor
                if height > 0 and width > 0 and length > 0
                else 0.0
            )
            billable = max(physical, volumetric)

            result[str(row["pn"])] = LogisticsData(
                physical_weight_kg=_round_money(physical),
                height_cm=height,
                width_cm=width,
                length_cm=length,
                volumetric_weight_kg=_round_money(volumetric),
                billable_weight_kg=_round_money(billable),
            )

    return result


def _load_rates(
    connection: sqlite3.Connection,
) -> tuple[list[ShippingRate], list[UnitRate]]:
    shipping_rows = connection.execute(
        """
        SELECT
            min_weight_kg,
            max_weight_kg,
            medium_price,
            high_price
        FROM shipping_rates
        ORDER BY min_weight_kg, max_weight_kg
        """
    ).fetchall()

    unit_rows = connection.execute(
        """
        SELECT
            min_weight_kg,
            max_weight_kg,
            price_until_15999,
            price_16000_23999,
            price_24000_32999,
            label
        FROM unit_cost_rates
        ORDER BY min_weight_kg,
                 CASE WHEN max_weight_kg IS NULL THEN 999999 ELSE max_weight_kg END
        """
    ).fetchall()

    shipping = [
        ShippingRate(
            min_weight_kg=float(row["min_weight_kg"]),
            max_weight_kg=float(row["max_weight_kg"]),
            medium_price=float(row["medium_price"]),
            high_price=float(row["high_price"]),
        )
        for row in shipping_rows
    ]

    unit = [
        UnitRate(
            min_weight_kg=float(row["min_weight_kg"]),
            max_weight_kg=(
                float(row["max_weight_kg"])
                if row["max_weight_kg"] is not None
                else None
            ),
            price_until_15999=float(row["price_until_15999"]),
            price_16000_23999=float(row["price_16000_23999"]),
            price_24000_32999=float(row["price_24000_32999"]),
            label=str(row["label"] or ""),
        )
        for row in unit_rows
    ]

    if not shipping or not unit:
        raise ValueError(
            "Las tarifas de Mercado Libre están incompletas."
        )

    return shipping, unit


def _resolve_unit_cost(
    final_price: float,
    weight: float,
    rates: list[UnitRate],
) -> tuple[float, str] | None:
    selected: UnitRate | None = None

    for rate in rates:
        max_weight = rate.max_weight_kg
        if max_weight is None or weight <= max_weight:
            selected = rate
            break

    if selected is None:
        return None

    if final_price < UNIT_BAND_2:
        return selected.price_until_15999, (
            f"HASTA $15.999 · {selected.label}"
        )

    if final_price < UNIT_BAND_3:
        return selected.price_16000_23999, (
            f"$16.000–$23.999 · {selected.label}"
        )

    return selected.price_24000_32999, (
        f"$24.000–$32.999 · {selected.label}"
    )


def _resolve_shipping(
    final_price: float,
    weight: float,
    rates: list[ShippingRate],
    strategy: StrategyConfig,
) -> tuple[float, str] | None:
    selected: ShippingRate | None = None

    for rate in rates:
        if rate.min_weight_kg <= weight <= rate.max_weight_kg:
            selected = rate
            break

    if selected is None:
        return None

    if final_price >= strategy.umbral_tarifa_alta:
        return selected.high_price, (
            f"DESDE ${strategy.umbral_tarifa_alta:,.0f}"
            .replace(",", ".")
        )

    upper = strategy.umbral_tarifa_alta - 1
    return selected.medium_price, (
        f"${strategy.umbral_envio:,.0f}–${upper:,.0f}"
        .replace(",", ".")
    )


def _resolve_logistics_charge(
    final_price: float,
    logistics: LogisticsData | None,
    shipping_rates: list[ShippingRate],
    unit_rates: list[UnitRate],
    strategy: StrategyConfig,
) -> dict[str, object]:
    if logistics is None or logistics.billable_weight_kg <= 0:
        return {
            "shipping": 0.0,
            "unit_cost": 0.0,
            "type": "SIN DATOS",
            "band": "SIN PESO UTILIZABLE",
            "status": "SIN DATOS LOGÍSTICOS",
        }

    weight = logistics.billable_weight_kg

    if final_price < strategy.umbral_envio:
        unit = _resolve_unit_cost(final_price, weight, unit_rates)

        if unit is None:
            return {
                "shipping": 0.0,
                "unit_cost": 0.0,
                "type": "COSTO POR UNIDAD",
                "band": "FUERA DE TABLA",
                "status": "PESO FUERA DE TABLA",
            }

        cost, band = unit
        return {
            "shipping": 0.0,
            "unit_cost": cost,
            "type": "COSTO POR UNIDAD",
            "band": band,
            "status": "OK",
        }

    shipping = _resolve_shipping(
        final_price,
        weight,
        shipping_rates,
        strategy,
    )

    if shipping is None:
        return {
            "shipping": 0.0,
            "unit_cost": 0.0,
            "type": "ENVÍO",
            "band": "FUERA DE TABLA",
            "status": "PESO FUERA DE TABLA",
        }

    cost, band = shipping
    return {
        "shipping": cost,
        "unit_cost": 0.0,
        "type": "ENVÍO",
        "band": band,
        "status": "OK",
    }


def _calculate_with_charges(
    replacement_cost: float,
    manual_fixed_costs: float,
    shipping: float,
    unit_cost: float,
    strategy: StrategyConfig,
) -> dict[str, float]:
    required_final = required_gross_sale_price(
        replacement_gross=replacement_cost,
        fixed_gross=manual_fixed_costs,
        logistics_gross=shipping + unit_cost,
        strategy=strategy,
    )

    visible_discount = strategy.descuento_visible / 100.0

    if visible_discount >= 1.0:
        raise ValueError(
            "El descuento visible debe ser menor al 100%."
        )

    list_theoretical = required_final / (1.0 - visible_discount)
    publication_price = _apply_rounding(
        list_theoretical,
        strategy.redondeo,
    )
    final_customer_price = (
        publication_price * (1.0 - visible_discount)
    )

    fiscal = calculate_fiscal_breakdown(
        sale_gross=final_customer_price,
        replacement_gross=replacement_cost,
        fixed_gross=manual_fixed_costs,
        logistics_gross=shipping + unit_cost,
        strategy=strategy,
    )

    return {
        "final_customer_price": _round_money(final_customer_price),
        "publication_price": _round_money(publication_price),
        "commission": _round_money(fiscal.commission_gross),
        "advertising": _round_money(fiscal.advertising_gross),
        "taxes": _round_money(fiscal.nonrecoverable_taxes),
        "other_variables": _round_money(fiscal.other_variables),
        "fixed_costs": _round_money(manual_fixed_costs),
        "net_profit": _round_money(fiscal.economic_profit),
        "net_margin": fiscal.economic_margin,
        "sale_net_of_vat": _round_money(fiscal.sale_net),
        "replacement_cost_net": _round_money(
            fiscal.replacement_net
        ),
        "marketplace_charges_net": _round_money(
            fiscal.marketplace_charges_net
        ),
        "vat_debit": _round_money(fiscal.vat_debit),
        "vat_credit_product": _round_money(
            fiscal.vat_credit_product
        ),
        "vat_credit_marketplace": _round_money(
            fiscal.vat_credit_marketplace
        ),
        "vat_credit_total": _round_money(
            fiscal.vat_credit_total
        ),
        "vat_balance": _round_money(fiscal.vat_balance),
        "tax_advances": _round_money(fiscal.tax_advances),
        "cash_profit_after_advances": _round_money(
            fiscal.cash_profit_after_advances
        ),
        "cash_margin_after_advances":
            fiscal.cash_margin_after_advances,
    }


def calculate_single_price(
    replacement_cost: float,
    logistics: LogisticsData | None,
    shipping_rates: list[ShippingRate],
    unit_rates: list[UnitRate],
    strategy: StrategyConfig,
) -> dict[str, object]:
    validate_strategy(strategy)

    manual_fixed = strategy.costo_fijo + strategy.embalaje
    shipping = 0.0
    unit_cost = 0.0
    logistics_status = "SIN CALCULAR"
    logistics_type = ""
    logistics_band = ""
    calculation: dict[str, float] | None = None

    # La banda logística debe corresponder al precio final ya redondeado.
    # Repetimos cálculo -> redondeo -> banda hasta alcanzar estabilidad.
    for _ in range(ITERATIONS * 2):
        calculation = _calculate_with_charges(
            replacement_cost,
            manual_fixed,
            shipping,
            unit_cost,
            strategy,
        )

        charge = _resolve_logistics_charge(
            float(calculation["final_customer_price"]),
            logistics,
            shipping_rates,
            unit_rates,
            strategy,
        )

        logistics_status = str(charge["status"])
        logistics_type = str(charge["type"])
        logistics_band = str(charge["band"])

        if logistics_status != "OK":
            shipping = 0.0
            unit_cost = 0.0
            break

        new_shipping = float(charge["shipping"])
        new_unit = float(charge["unit_cost"])
        stable = (
            abs(new_shipping - shipping) < 0.01
            and abs(new_unit - unit_cost) < 0.01
        )

        shipping = new_shipping
        unit_cost = new_unit

        if stable:
            break

    calculation = _calculate_with_charges(
        replacement_cost,
        manual_fixed,
        shipping,
        unit_cost,
        strategy,
    )

    # Verificación final defensiva. Si el redondeo cruzó una banda en la
    # última iteración, recalculamos hasta que el cargo aplicado coincida con
    # el cargo que corresponde al precio publicado.
    for _ in range(ITERATIONS):
        final_charge = _resolve_logistics_charge(
            float(calculation["final_customer_price"]),
            logistics,
            shipping_rates,
            unit_rates,
            strategy,
        )
        logistics_status = str(final_charge["status"])
        logistics_type = str(final_charge["type"])
        logistics_band = str(final_charge["band"])

        if logistics_status != "OK":
            shipping = 0.0
            unit_cost = 0.0
            break

        new_shipping = float(final_charge["shipping"])
        new_unit = float(final_charge["unit_cost"])
        if (
            abs(new_shipping - shipping) < 0.01
            and abs(new_unit - unit_cost) < 0.01
        ):
            break

        shipping = new_shipping
        unit_cost = new_unit
        calculation = _calculate_with_charges(
            replacement_cost,
            manual_fixed,
            shipping,
            unit_cost,
            strategy,
        )

    calculation["shipping"] = _round_money(shipping)
    calculation["unit_cost"] = _round_money(unit_cost)
    calculation["logistics_status"] = logistics_status
    calculation["logistics_type"] = logistics_type
    calculation["logistics_band"] = logistics_band
    calculation["total_charges"] = _round_money(
        shipping
        + unit_cost
        + calculation["commission"]
        + calculation["advertising"]
        + calculation["taxes"]
        + calculation["other_variables"]
        + calculation["fixed_costs"]
    )
    return calculation

def _determine_status(
    calculation: dict[str, object],
    strategy: StrategyConfig,
) -> str:
    logistics_status = str(calculation["logistics_status"])

    if logistics_status in {
        "SIN DATOS LOGÍSTICOS",
        "PESO FUERA DE TABLA",
    }:
        return logistics_status

    if float(calculation["net_profit"]) <= 0:
        return "NO PUBLICAR"

    if (
        float(calculation["net_margin"]) + 0.0001
        < strategy.rentabilidad_neta / 100.0
    ):
        return "RENTABILIDAD BAJA"

    return "APLICAR"


def _observation(status: str, strategy: StrategyConfig) -> str:
    if status == "SIN DATOS LOGÍSTICOS":
        return (
            "El PN no tiene peso utilizable. No se puede calcular correctamente "
            "el costo por unidad ni el envío."
        )

    if status == "PESO FUERA DE TABLA":
        return (
            "El peso facturable supera los tramos disponibles "
            "en la tabla de Mercado Libre."
        )

    if status == "NO PUBLICAR":
        return "El precio calculado no cubre todos los costos."

    if status == "RENTABILIDAD BAJA":
        return (
            "El margen de contribución estimado queda por debajo del objetivo "
            f"de {strategy.rentabilidad_neta:.2f}%."
        )

    basis = (
        "sobre la venta neta sin IVA"
        if strategy.fiscal_mode == "RESPONSABLE_INSCRIPTO"
        else "sobre la venta final"
    )

    return (
        "Recupera el costo, traslada el cargo logístico de Mercado Libre "
        f"y conserva al menos {strategy.rentabilidad_neta:.2f}% "
        f"de margen de contribución estimado {basis}."
    )


def _variants(record: pd.Series) -> list[tuple[str, str, float]]:
    item_type = str(record.get("TIPO", "") or "").upper()
    pn = str(record.get("NRO. DE PIEZA", "") or "").strip()
    base = pd.to_numeric(
        pd.Series([record.get("COSTO BASE")]),
        errors="coerce",
    ).fillna(0).iloc[0]
    equalized = pd.to_numeric(
        pd.Series([record.get("COSTO EQUALIZADO")]),
        errors="coerce",
    ).fillna(0).iloc[0]

    variants: list[tuple[str, str, float]] = []

    if item_type == "X":
        if base > 0:
            variants.append(("X", f"X/{pn}", float(base)))
        return variants

    if item_type == "E":
        cost = float(equalized if equalized > 0 else base)
        if cost > 0:
            variants.append(("E", f"E/{pn}", cost))
        return variants

    if base > 0:
        variants.append(("NORMAL", pn, float(base)))

    if equalized > 0:
        variants.append(("E", f"E/{pn}", float(equalized)))

    return variants


def calculate_prices(
    normalized: pd.DataFrame,
    strategy: StrategyConfig,
) -> PricingRun:
    validate_strategy(strategy)

    if normalized is None or normalized.empty:
        raise ValueError("No hay stock normalizado para calcular.")

    required = {
        "TIPO",
        "NRO. DE PIEZA",
        "DESCRIPCIÓN",
        "COSTO BASE",
        "COSTO EQUALIZADO",
        "DISPONIBLE",
    }

    missing = required - set(normalized.columns)
    if missing:
        raise ValueError(
            "Al stock normalizado le faltan columnas: "
            + ", ".join(sorted(missing))
        )

    base_pns = [
        str(value).strip()
        for value in normalized["NRO. DE PIEZA"].tolist()
        if str(value).strip()
    ]

    with _connect() as connection:
        logistics_map = _load_logistics(
            connection,
            sorted(set(base_pns)),
            strategy.factor_volumetrico,
        )
        shipping_rates, unit_rates = _load_rates(connection)

    items: list[PricingItem] = []
    without_cost = 0

    applicable = 0
    review = 0
    with_unit = 0
    with_shipping = 0
    without_logistics = 0
    outside_table = 0
    low_margin = 0

    net_profit_stock = 0.0
    stock_value = 0.0
    publication_total = 0.0
    margin_total = 0.0

    for _, record in normalized.iterrows():
        pn_base = str(record.get("NRO. DE PIEZA", "") or "").strip()
        description = str(record.get("DESCRIPCIÓN", "") or "").strip()
        available = float(
            pd.to_numeric(
                pd.Series([record.get("DISPONIBLE")]),
                errors="coerce",
            ).fillna(0).iloc[0]
        )

        variants = _variants(record)

        if not variants:
            without_cost += 1
            continue

        logistics = logistics_map.get(pn_base)

        for item_type, display_pn, replacement_cost in variants:
            calculation = calculate_single_price(
                replacement_cost,
                logistics,
                shipping_rates,
                unit_rates,
                strategy,
            )
            status = _determine_status(calculation, strategy)

            if status == "APLICAR":
                applicable += 1
            else:
                review += 1

            if float(calculation["unit_cost"]) > 0:
                with_unit += 1

            if float(calculation["shipping"]) > 0:
                with_shipping += 1

            if calculation["logistics_status"] == "SIN DATOS LOGÍSTICOS":
                without_logistics += 1

            if calculation["logistics_status"] == "PESO FUERA DE TABLA":
                outside_table += 1

            if status == "RENTABILIDAD BAJA":
                low_margin += 1

            physical = logistics.physical_weight_kg if logistics else 0.0
            volumetric = logistics.volumetric_weight_kg if logistics else 0.0
            billable = logistics.billable_weight_kg if logistics else 0.0

            item = PricingItem(
                pn=display_pn,
                pn_base=pn_base,
                item_type=item_type,
                description=description,
                available=available,
                replacement_cost=_round_money(replacement_cost),
                physical_weight_kg=physical,
                volumetric_weight_kg=volumetric,
                billable_weight_kg=billable,
                logistics_charge_type=str(calculation["logistics_type"]),
                logistics_band=str(calculation["logistics_band"]),
                unit_cost_ml=float(calculation["unit_cost"]),
                shipping_ml=float(calculation["shipping"]),
                final_customer_price=float(calculation["final_customer_price"]),
                publication_price=float(calculation["publication_price"]),
                visible_discount=strategy.descuento_visible / 100.0,
                commission=float(calculation["commission"]),
                advertising=float(calculation["advertising"]),
                taxes=float(calculation["taxes"]),
                other_variables=float(calculation["other_variables"]),
                fixed_costs=float(calculation["fixed_costs"]),
                total_charges=float(calculation["total_charges"]),
                net_profit=float(calculation["net_profit"]),
                net_margin=float(calculation["net_margin"]),
                logistics_status=str(calculation["logistics_status"]),
                status=status,
                observation=_observation(status, strategy),
                fiscal_mode=strategy.fiscal_mode,
                sale_net_of_vat=float(
                    calculation["sale_net_of_vat"]
                ),
                replacement_cost_net=float(
                    calculation["replacement_cost_net"]
                ),
                marketplace_charges_net=float(
                    calculation["marketplace_charges_net"]
                ),
                vat_debit=float(calculation["vat_debit"]),
                vat_credit_product=float(
                    calculation["vat_credit_product"]
                ),
                vat_credit_marketplace=float(
                    calculation["vat_credit_marketplace"]
                ),
                vat_credit_total=float(
                    calculation["vat_credit_total"]
                ),
                vat_balance=float(calculation["vat_balance"]),
                tax_advances=float(calculation["tax_advances"]),
                cash_profit_after_advances=float(
                    calculation["cash_profit_after_advances"]
                ),
                cash_margin_after_advances=float(
                    calculation["cash_margin_after_advances"]
                ),
            )
            items.append(item)

            stock_units = max(0.0, available)
            net_profit_stock += item.net_profit * stock_units
            stock_value += item.final_customer_price * stock_units
            publication_total += item.publication_price
            margin_total += item.net_margin

    rows = [item.as_row() for item in items]
    dataframe = pd.DataFrame(rows)

    calculated = len(items)

    summary = PricingSummary(
        source_products=int(len(normalized)),
        calculated_products=calculated,
        applicable_products=applicable,
        review_products=review,
        without_cost=without_cost,
        with_unit_cost=with_unit,
        with_shipping=with_shipping,
        without_logistics=without_logistics,
        weight_outside_table=outside_table,
        low_margin=low_margin,
        net_profit_stock=_round_money(net_profit_stock),
        publishable_stock_value=_round_money(stock_value),
        average_publication_price=_round_money(
            publication_total / calculated if calculated else 0
        ),
        average_net_margin=(
            margin_total / calculated if calculated else 0.0
        ),
    )

    return PricingRun(
        dataframe=dataframe,
        items=items,
        summary=summary,
        strategy=strategy,
    )
