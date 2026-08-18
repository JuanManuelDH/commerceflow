"""Métricas del dashboard de stock actual."""

from __future__ import annotations

from dataclasses import dataclass
import math

import pandas as pd

from app.core.pricing_engine import PricingRun
from app.services.normalizer_service import NormalizationResult
from app.services.sales_service import get_sales_units_by_sku


@dataclass(slots=True, frozen=True)
class StockBand:
    label: str
    count: int
    units: float
    share: float


@dataclass(slots=True, frozen=True)
class StockProductMetric:
    pn: str
    description: str
    item_type: str
    available: float
    reference_cost: float
    replacement_value: float
    conservative_final_price: float
    potential_sale_value: float
    potential_profit: float
    units_sold_30d: float
    cover_days: float | None
    status: str


@dataclass(slots=True, frozen=True)
class StockDashboardData:
    configured: bool
    product_count: int
    total_units: float
    average_units_per_pn: float
    replacement_value: float
    potential_sale_value: float
    potential_profit: float
    priced_products: int
    pricing_coverage: float
    logistics_ready_products: int
    logistics_coverage: float
    low_stock_products: int
    single_unit_products: int
    high_stock_products: int
    no_sales_products: int
    stockout_risk_products: int
    overstock_risk_products: int
    sold_units_30d: float
    sell_through_proxy: float
    top10_unit_concentration: float
    sales_data_available: bool
    availability_bands: tuple[StockBand, ...]
    type_bands: tuple[StockBand, ...]
    top_by_units: tuple[StockProductMetric, ...]
    top_by_capital: tuple[StockProductMetric, ...]
    replenishment_risk: tuple[StockProductMetric, ...]
    dormant_stock: tuple[StockProductMetric, ...]


def _number(value: object) -> float:
    try:
        parsed = pd.to_numeric(
            pd.Series([value]),
            errors="coerce",
        ).fillna(0).iloc[0]
        return float(parsed)
    except Exception:
        return 0.0


def _pricing_by_base(
    run: PricingRun | None,
) -> dict[str, list[object]]:
    grouped: dict[str, list[object]] = {}

    if run is None:
        return grouped

    for item in run.items:
        key = str(item.pn_base or "").strip().upper()
        if not key:
            continue
        grouped.setdefault(key, []).append(item)

    return grouped


def _sales_for_base(
    sales: dict[str, float],
    pn: str,
) -> float:
    normalized = pn.strip().upper()
    return (
        float(sales.get(normalized, 0))
        + float(sales.get(f"E/{normalized}", 0))
        + float(sales.get(f"/{normalized}", 0))
    )


def build_stock_dashboard(
    normalization: NormalizationResult | None,
    pricing_run: PricingRun | None,
) -> StockDashboardData:
    if normalization is None or normalization.dataframe.empty:
        return StockDashboardData(
            configured=False,
            product_count=0,
            total_units=0,
            average_units_per_pn=0,
            replacement_value=0,
            potential_sale_value=0,
            potential_profit=0,
            priced_products=0,
            pricing_coverage=0,
            logistics_ready_products=0,
            logistics_coverage=0,
            low_stock_products=0,
            single_unit_products=0,
            high_stock_products=0,
            no_sales_products=0,
            stockout_risk_products=0,
            overstock_risk_products=0,
            sold_units_30d=0,
            sell_through_proxy=0,
            top10_unit_concentration=0,
            sales_data_available=False,
            availability_bands=(),
            type_bands=(),
            top_by_units=(),
            top_by_capital=(),
            replenishment_risk=(),
            dormant_stock=(),
        )

    try:
        sales = get_sales_units_by_sku(30)
    except Exception:
        sales = {}

    sales_available = bool(sales)
    pricing_map = _pricing_by_base(pricing_run)
    products: list[StockProductMetric] = []

    priced_products = 0
    logistics_ready_products = 0
    replacement_value = 0.0
    potential_sale_value = 0.0
    potential_profit = 0.0
    sold_units_30d = 0.0

    for _, record in normalization.dataframe.iterrows():
        pn = str(record.get("NRO. DE PIEZA", "") or "").strip().upper()
        if not pn:
            continue

        description = str(record.get("DESCRIPCIÓN", "") or "").strip()
        item_type = str(record.get("TIPO", "") or "").strip()
        available = max(0.0, _number(record.get("DISPONIBLE")))
        base_cost = max(0.0, _number(record.get("COSTO BASE")))
        equalized_cost = max(
            0.0,
            _number(record.get("COSTO EQUALIZADO")),
        )
        reference_cost = max(base_cost, equalized_cost)
        capital = reference_cost * available
        replacement_value += capital

        price_items = pricing_map.get(pn, [])
        applicable_items = [
            item
            for item in price_items
            if getattr(item, "status", "") == "APLICAR"
            and float(getattr(item, "final_customer_price", 0)) > 0
        ]

        if applicable_items:
            priced_products += 1
            conservative_price = min(
                float(item.final_customer_price)
                for item in applicable_items
            )
            conservative_profit = min(
                float(item.net_profit)
                for item in applicable_items
            )
            potential_sale = conservative_price * available
            profit_value = conservative_profit * available
        else:
            conservative_price = 0.0
            potential_sale = 0.0
            profit_value = 0.0

        potential_sale_value += potential_sale
        potential_profit += profit_value

        logistics_ready = any(
            getattr(item, "logistics_status", "") == "OK"
            for item in price_items
        )
        if logistics_ready:
            logistics_ready_products += 1

        sold = _sales_for_base(sales, pn)
        sold_units_30d += sold

        if sold > 0:
            daily_velocity = sold / 30.0
            cover_days = (
                available / daily_velocity
                if daily_velocity > 0
                else None
            )
        else:
            cover_days = None

        if sold > 0 and cover_days is not None and cover_days < 15:
            status = "RIESGO DE QUIEBRE"
        elif sold == 0 and available >= 10:
            status = "STOCK INMOVILIZADO"
        elif (
            sold > 0
            and cover_days is not None
            and cover_days > 120
            and available >= 5
        ):
            status = "EXCESO RELATIVO"
        elif available <= 2:
            status = "STOCK BAJO"
        else:
            status = "OK"

        products.append(
            StockProductMetric(
                pn=pn,
                description=description,
                item_type=item_type,
                available=available,
                reference_cost=reference_cost,
                replacement_value=capital,
                conservative_final_price=conservative_price,
                potential_sale_value=potential_sale,
                potential_profit=profit_value,
                units_sold_30d=sold,
                cover_days=cover_days,
                status=status,
            )
        )

    product_count = len(products)
    total_units = sum(product.available for product in products)
    low_stock = sum(
        1 for product in products if 0 < product.available <= 2
    )
    single_unit = sum(
        1 for product in products if product.available == 1
    )
    high_stock = sum(
        1 for product in products if product.available >= 20
    )
    no_sales = sum(
        1
        for product in products
        if product.units_sold_30d <= 0
    ) if sales_available else 0
    stockout_risk = sum(
        1
        for product in products
        if product.status == "RIESGO DE QUIEBRE"
    )
    overstock_risk = sum(
        1
        for product in products
        if product.status in {
            "STOCK INMOVILIZADO",
            "EXCESO RELATIVO",
        }
    )

    availability_definitions = (
        ("1 unidad", lambda value: value == 1),
        ("2–3 unidades", lambda value: 2 <= value <= 3),
        ("4–10 unidades", lambda value: 4 <= value <= 10),
        ("11 o más", lambda value: value >= 11),
    )
    availability_bands = []

    for label, matcher in availability_definitions:
        members = [
            product
            for product in products
            if matcher(product.available)
        ]
        units = sum(product.available for product in members)
        availability_bands.append(
            StockBand(
                label=label,
                count=len(members),
                units=units,
                share=(
                    len(members) / product_count
                    if product_count
                    else 0.0
                ),
            )
        )

    type_map: dict[str, list[StockProductMetric]] = {}
    for product in products:
        type_map.setdefault(
            product.item_type or "SIN TIPO",
            [],
        ).append(product)

    type_bands = tuple(
        StockBand(
            label=label,
            count=len(members),
            units=sum(product.available for product in members),
            share=(
                len(members) / product_count
                if product_count
                else 0.0
            ),
        )
        for label, members in sorted(
            type_map.items(),
            key=lambda pair: len(pair[1]),
            reverse=True,
        )
    )

    top_by_units = tuple(
        sorted(
            products,
            key=lambda product: product.available,
            reverse=True,
        )[:10]
    )
    top_by_capital = tuple(
        sorted(
            products,
            key=lambda product: product.replacement_value,
            reverse=True,
        )[:10]
    )
    replenishment_risk = tuple(
        sorted(
            (
                product
                for product in products
                if product.status == "RIESGO DE QUIEBRE"
            ),
            key=lambda product: (
                product.cover_days
                if product.cover_days is not None
                else math.inf
            ),
        )[:50]
    )
    dormant_stock = tuple(
        sorted(
            (
                product
                for product in products
                if product.status in {
                    "STOCK INMOVILIZADO",
                    "EXCESO RELATIVO",
                }
            ),
            key=lambda product: product.replacement_value,
            reverse=True,
        )[:50]
    )

    top10_units = sum(
        product.available for product in top_by_units
    )

    return StockDashboardData(
        configured=True,
        product_count=product_count,
        total_units=round(total_units, 2),
        average_units_per_pn=(
            total_units / product_count
            if product_count
            else 0.0
        ),
        replacement_value=round(replacement_value, 2),
        potential_sale_value=round(potential_sale_value, 2),
        potential_profit=round(potential_profit, 2),
        priced_products=priced_products,
        pricing_coverage=(
            priced_products / product_count
            if product_count
            else 0.0
        ),
        logistics_ready_products=logistics_ready_products,
        logistics_coverage=(
            logistics_ready_products / product_count
            if product_count
            else 0.0
        ),
        low_stock_products=low_stock,
        single_unit_products=single_unit,
        high_stock_products=high_stock,
        no_sales_products=no_sales,
        stockout_risk_products=stockout_risk,
        overstock_risk_products=overstock_risk,
        sold_units_30d=round(sold_units_30d, 2),
        sell_through_proxy=(
            sold_units_30d / total_units
            if total_units > 0
            else 0.0
        ),
        top10_unit_concentration=(
            top10_units / total_units
            if total_units > 0
            else 0.0
        ),
        sales_data_available=sales_available,
        availability_bands=tuple(availability_bands),
        type_bands=type_bands,
        top_by_units=top_by_units,
        top_by_capital=top_by_capital,
        replenishment_risk=replenishment_risk,
        dormant_stock=dormant_stock,
    )
