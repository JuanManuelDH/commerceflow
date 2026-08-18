"""Motor fiscal unitario compartido por pricing y calculadora.

El modo SIMPLE conserva la lógica histórica de CommerceFlow.
El modo RESPONSABLE_INSCRIPTO mide la utilidad sobre importes netos de IVA:
- precio de venta sin IVA;
- costos netos de IVA cuando el crédito fiscal es computable;
- saldo IVA estimado = débito de venta - créditos de compra y cargos ML;
- percepciones separadas como pago a cuenta / efecto de caja.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.strategy_service import StrategyConfig


@dataclass(slots=True, frozen=True)
class FiscalBreakdown:
    sale_gross: float
    sale_net: float
    vat_debit: float

    replacement_gross: float
    replacement_net: float
    vat_credit_product: float

    fixed_gross: float
    fixed_net: float
    vat_credit_fixed: float

    commission_gross: float
    commission_net: float
    advertising_gross: float
    advertising_net: float
    extra_ml_gross: float
    extra_ml_net: float
    logistics_gross: float
    logistics_net: float
    vat_credit_marketplace: float

    nonrecoverable_taxes: float
    other_variables: float

    vat_credit_total: float
    vat_balance: float
    tax_advances: float

    marketplace_charges_gross: float
    marketplace_charges_net: float
    settlement_before_product_cost_gross: float
    economic_profit: float
    economic_margin: float
    cash_profit_after_advances: float
    cash_margin_after_advances: float


def _net_and_credit(
    gross: float,
    vat_rate_pct: float,
    includes_vat: bool,
) -> tuple[float, float]:
    gross = max(0.0, float(gross))

    if not includes_vat or vat_rate_pct <= 0:
        return gross, 0.0

    factor = 1.0 + vat_rate_pct / 100.0
    net = gross / factor
    return net, gross - net


def calculate_fiscal_breakdown(
    *,
    sale_gross: float,
    replacement_gross: float,
    fixed_gross: float,
    logistics_gross: float,
    strategy: StrategyConfig,
    extra_ml_rate_pct: float = 0.0,
    nonrecoverable_rate_override_pct: float | None = None,
    other_rate_override_pct: float | None = None,
) -> FiscalBreakdown:
    sale_gross = max(0.0, float(sale_gross))
    replacement_gross = max(0.0, float(replacement_gross))
    fixed_gross = max(0.0, float(fixed_gross))
    logistics_gross = max(0.0, float(logistics_gross))

    commission_gross = (
        sale_gross * strategy.comision_ml / 100.0
    )
    advertising_gross = (
        sale_gross * strategy.publicidad / 100.0
    )
    extra_ml_gross = (
        sale_gross * max(0.0, extra_ml_rate_pct) / 100.0
    )

    nonrecoverable_rate = (
        strategy.impuestos
        if nonrecoverable_rate_override_pct is None
        else nonrecoverable_rate_override_pct
    )
    other_rate = (
        strategy.otros_variables
        if other_rate_override_pct is None
        else other_rate_override_pct
    )

    nonrecoverable_taxes = (
        sale_gross * max(0.0, nonrecoverable_rate) / 100.0
    )
    other_variables = (
        sale_gross * max(0.0, other_rate) / 100.0
    )
    tax_advances = (
        sale_gross
        * max(0.0, strategy.percepciones_pago_cuenta)
        / 100.0
    )

    if strategy.fiscal_mode != "RESPONSABLE_INSCRIPTO":
        marketplace_gross = (
            commission_gross
            + advertising_gross
            + extra_ml_gross
            + logistics_gross
            + nonrecoverable_taxes
            + other_variables
            + fixed_gross
        )
        settlement = sale_gross - marketplace_gross
        profit = settlement - replacement_gross
        margin = profit / sale_gross if sale_gross > 0 else 0.0
        cash_profit = profit - tax_advances
        cash_margin = (
            cash_profit / sale_gross
            if sale_gross > 0
            else 0.0
        )

        return FiscalBreakdown(
            sale_gross=sale_gross,
            sale_net=sale_gross,
            vat_debit=0.0,
            replacement_gross=replacement_gross,
            replacement_net=replacement_gross,
            vat_credit_product=0.0,
            fixed_gross=fixed_gross,
            fixed_net=fixed_gross,
            vat_credit_fixed=0.0,
            commission_gross=commission_gross,
            commission_net=commission_gross,
            advertising_gross=advertising_gross,
            advertising_net=advertising_gross,
            extra_ml_gross=extra_ml_gross,
            extra_ml_net=extra_ml_gross,
            logistics_gross=logistics_gross,
            logistics_net=logistics_gross,
            vat_credit_marketplace=0.0,
            nonrecoverable_taxes=nonrecoverable_taxes,
            other_variables=other_variables,
            vat_credit_total=0.0,
            vat_balance=0.0,
            tax_advances=tax_advances,
            marketplace_charges_gross=marketplace_gross,
            marketplace_charges_net=marketplace_gross,
            settlement_before_product_cost_gross=settlement,
            economic_profit=profit,
            economic_margin=margin,
            cash_profit_after_advances=cash_profit,
            cash_margin_after_advances=cash_margin,
        )

    sale_factor = 1.0 + strategy.iva_venta / 100.0
    sale_net = sale_gross / sale_factor
    vat_debit = sale_gross - sale_net

    replacement_net, vat_credit_product = _net_and_credit(
        replacement_gross,
        strategy.iva_compras,
        strategy.costos_incluyen_iva,
    )
    fixed_net, vat_credit_fixed = _net_and_credit(
        fixed_gross,
        strategy.iva_compras,
        strategy.costos_incluyen_iva,
    )

    commission_net, commission_credit = _net_and_credit(
        commission_gross,
        strategy.iva_cargos_ml,
        strategy.cargos_ml_incluyen_iva,
    )
    advertising_net, advertising_credit = _net_and_credit(
        advertising_gross,
        strategy.iva_cargos_ml,
        strategy.cargos_ml_incluyen_iva,
    )
    extra_ml_net, extra_ml_credit = _net_and_credit(
        extra_ml_gross,
        strategy.iva_cargos_ml,
        strategy.cargos_ml_incluyen_iva,
    )
    logistics_net, logistics_credit = _net_and_credit(
        logistics_gross,
        strategy.iva_cargos_ml,
        strategy.cargos_ml_incluyen_iva,
    )

    vat_credit_marketplace = (
        commission_credit
        + advertising_credit
        + extra_ml_credit
        + logistics_credit
    )
    vat_credit_total = (
        vat_credit_product
        + vat_credit_fixed
        + vat_credit_marketplace
    )
    vat_balance = vat_debit - vat_credit_total

    marketplace_gross = (
        commission_gross
        + advertising_gross
        + extra_ml_gross
        + logistics_gross
        + nonrecoverable_taxes
        + other_variables
        + fixed_gross
    )
    marketplace_net = (
        commission_net
        + advertising_net
        + extra_ml_net
        + logistics_net
        + nonrecoverable_taxes
        + other_variables
        + fixed_net
    )

    settlement_gross = sale_gross - marketplace_gross
    economic_profit = (
        sale_net
        - replacement_net
        - marketplace_net
    )
    economic_margin = (
        economic_profit / sale_net
        if sale_net > 0
        else 0.0
    )

    # La percepción no es costo económico: se muestra como liquidez retenida.
    cash_profit = economic_profit - tax_advances
    cash_margin = (
        cash_profit / sale_net
        if sale_net > 0
        else 0.0
    )

    return FiscalBreakdown(
        sale_gross=sale_gross,
        sale_net=sale_net,
        vat_debit=vat_debit,
        replacement_gross=replacement_gross,
        replacement_net=replacement_net,
        vat_credit_product=vat_credit_product,
        fixed_gross=fixed_gross,
        fixed_net=fixed_net,
        vat_credit_fixed=vat_credit_fixed,
        commission_gross=commission_gross,
        commission_net=commission_net,
        advertising_gross=advertising_gross,
        advertising_net=advertising_net,
        extra_ml_gross=extra_ml_gross,
        extra_ml_net=extra_ml_net,
        logistics_gross=logistics_gross,
        logistics_net=logistics_net,
        vat_credit_marketplace=vat_credit_marketplace,
        nonrecoverable_taxes=nonrecoverable_taxes,
        other_variables=other_variables,
        vat_credit_total=vat_credit_total,
        vat_balance=vat_balance,
        tax_advances=tax_advances,
        marketplace_charges_gross=marketplace_gross,
        marketplace_charges_net=marketplace_net,
        settlement_before_product_cost_gross=settlement_gross,
        economic_profit=economic_profit,
        economic_margin=economic_margin,
        cash_profit_after_advances=cash_profit,
        cash_margin_after_advances=cash_margin,
    )


def required_gross_sale_price(
    *,
    replacement_gross: float,
    fixed_gross: float,
    logistics_gross: float,
    strategy: StrategyConfig,
    target_margin_pct: float | None = None,
    extra_ml_rate_pct: float = 0.0,
    nonrecoverable_rate_override_pct: float | None = None,
    other_rate_override_pct: float | None = None,
) -> float:
    margin = (
        strategy.rentabilidad_neta
        if target_margin_pct is None
        else target_margin_pct
    ) / 100.0

    nonrecoverable_rate = (
        strategy.impuestos
        if nonrecoverable_rate_override_pct is None
        else nonrecoverable_rate_override_pct
    ) / 100.0
    other_rate = (
        strategy.otros_variables
        if other_rate_override_pct is None
        else other_rate_override_pct
    ) / 100.0

    if strategy.fiscal_mode != "RESPONSABLE_INSCRIPTO":
        variable_rate = (
            strategy.comision_ml
            + strategy.publicidad
            + max(0.0, extra_ml_rate_pct)
        ) / 100.0 + nonrecoverable_rate + other_rate

        denominator = 1.0 - variable_rate - margin
        constant = (
            max(0.0, replacement_gross)
            + max(0.0, fixed_gross)
            + max(0.0, logistics_gross)
        )
    else:
        sale_factor = 1.0 + strategy.iva_venta / 100.0
        charge_factor = (
            1.0 + strategy.iva_cargos_ml / 100.0
            if strategy.cargos_ml_incluyen_iva
            else 1.0
        )
        purchase_factor = (
            1.0 + strategy.iva_compras / 100.0
            if strategy.costos_incluyen_iva
            else 1.0
        )

        ml_rate_net = (
            strategy.comision_ml
            + strategy.publicidad
            + max(0.0, extra_ml_rate_pct)
        ) / 100.0 / charge_factor

        denominator = (
            (1.0 - margin) / sale_factor
            - ml_rate_net
            - nonrecoverable_rate
            - other_rate
        )
        constant = (
            max(0.0, replacement_gross) / purchase_factor
            + max(0.0, fixed_gross) / purchase_factor
            + max(0.0, logistics_gross) / charge_factor
        )

    if denominator <= 0:
        raise ValueError(
            "La configuración fiscal y comercial no permite "
            "alcanzar el margen indicado."
        )

    return constant / denominator
