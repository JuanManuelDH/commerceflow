from __future__ import annotations

from dataclasses import replace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.fiscal_engine import (
    calculate_fiscal_breakdown,
    required_gross_sale_price,
)
from app.core.pricing_engine import ShippingRate, UnitRate
from app.services.calculator_service import (
    SaleCalculatorInput,
    calculate_sale_breakdown,
)
from app.services.strategy_service import StrategyConfig
from app.services.wholesale_list_service import (
    WholesaleListItem,
    WholesaleListOptions,
    WholesaleListRun,
    WholesaleListSummary,
    export_wholesale_pdf,
)


def _calculator_input(**changes) -> SaleCalculatorInput:
    values = {
        "final_sale_price": 45_000,
        "replacement_cost": 23_500,
        "billable_weight_kg": 1.0,
        "visible_discount_pct": 0,
        "commission_pct": 14,
        "advertising_pct": 3,
        "taxes_pct": 2,
        "installments_pct": 0,
        "other_variables_pct": 0,
        "fixed_cost": 0,
        "packaging_cost": 0,
        "target_margin_pct": 10,
        "rounding_mode": "TERMINAR_990",
        "shipping_threshold": 33_000,
        "high_shipping_threshold": 50_000,
    }
    values.update(changes)
    return SaleCalculatorInput(**values)


class MarginAndLogisticsTests(unittest.TestCase):
    def test_window_icon_asset_is_packaged(self):
        project_root = Path(__file__).resolve().parents[1]
        icon_path = project_root / "app" / "assets" / "priceflow_icon.svg"
        main_window = (
            project_root / "app" / "ui" / "main_window.py"
        ).read_text(encoding="utf-8")

        self.assertTrue(icon_path.exists())
        self.assertGreater(icon_path.stat().st_size, 200)
        self.assertIn('"priceflow_icon.svg"', main_window)

    def test_marketplace_visual_identity_is_scoped_to_calculator(self):
        project_root = Path(__file__).resolve().parents[1]
        styles = (project_root / "app" / "ui" / "styles.py").read_text(
            encoding="utf-8"
        )
        calculator = (
            project_root / "app" / "ui" / "calculator_page.py"
        ).read_text(encoding="utf-8")

        self.assertIn('#MLHero', styles)
        self.assertIn('#FFE600', styles)
        self.assertIn('#3483FA', styles)
        self.assertIn('content.setObjectName("MLCalculator")', calculator)
        self.assertIn("self.table_left", calculator)
        self.assertIn("self.table_right", calculator)
        self.assertIn("BreakdownChart(compact=True)", calculator)

    def test_simple_and_fiscal_modes_hit_exact_target_before_rounding(self):
        for mode in ("SIMPLE", "RESPONSABLE_INSCRIPTO"):
            strategy = StrategyConfig(
                rentabilidad_neta=10,
                comision_ml=14,
                publicidad=5,
                impuestos=2,
                fiscal_mode=mode,
            )
            price = required_gross_sale_price(
                replacement_gross=60_500,
                fixed_gross=1_000,
                logistics_gross=7_000,
                strategy=strategy,
            )
            result = calculate_fiscal_breakdown(
                sale_gross=price,
                replacement_gross=60_500,
                fixed_gross=1_000,
                logistics_gross=7_000,
                strategy=strategy,
            )
            self.assertAlmostEqual(result.economic_margin, 0.10, places=8)

    def test_target_revalidates_logistics_after_rounding_crosses_threshold(self):
        shipping = [ShippingRate(0, 5, 8_000, 10_000)]
        unit = [UnitRate(0, None, 800, 900, 1_000, "Prueba")]
        with patch(
            "app.services.calculator_service._load_marketplace_rates",
            return_value=(shipping, unit),
        ):
            result = calculate_sale_breakdown(_calculator_input())

        self.assertGreaterEqual(result.target_final_price, 33_000)
        self.assertTrue(result.target_is_valid)
        self.assertGreaterEqual(result.target_achieved_margin, 0.10)

    def test_missing_logistics_never_reports_validated_target(self):
        with patch(
            "app.services.calculator_service._load_marketplace_rates",
            side_effect=RuntimeError("sin tarifas"),
        ):
            result = calculate_sale_breakdown(_calculator_input())

        self.assertFalse(result.target_is_valid)
        self.assertTrue(result.warnings)
        self.assertEqual(result.logistics_status, "SIN TARIFAS")

    def test_estimated_payout_matches_marketplace_style_receives_kpi(self):
        shipping = [ShippingRate(0, 5, 8_000, 10_000)]
        unit = [UnitRate(0, None, 800, 900, 1_000, "Prueba")]
        with patch(
            "app.services.calculator_service._load_marketplace_rates",
            return_value=(shipping, unit),
        ):
            result = calculate_sale_breakdown(
                _calculator_input(
                    final_sale_price=40_000,
                    commission_pct=15,
                    installments_pct=8.4,
                    taxes_pct=2,
                    tax_advances_pct=1.25,
                )
            )

        expected_deductions = (
            result.commission
            + result.installments
            + result.logistics_total
            + result.taxes
            + result.tax_advances
        )
        self.assertAlmostEqual(
            result.payout_deductions,
            expected_deductions,
            places=2,
        )
        self.assertAlmostEqual(
            result.estimated_payout,
            result.final_sale_price - expected_deductions,
            places=2,
        )

    def test_seller_shipping_is_transferred_to_recommended_price(self):
        shipping_free = [ShippingRate(0, 100, 0, 0)]
        shipping_paid = [ShippingRate(0, 100, 35_490, 35_490)]
        unit = [UnitRate(0, None, 0, 0, 0, "Prueba")]
        data = _calculator_input(
            final_sale_price=0,
            replacement_cost=84_564.85,
            billable_weight_kg=49.920,
            commission_pct=15,
            installments_pct=0.5,
            taxes_pct=2,
            target_margin_pct=10,
            fiscal_mode="RESPONSABLE_INSCRIPTO",
            vat_sale_pct=21,
            vat_purchases_pct=21,
            vat_ml_charges_pct=21,
            costs_include_vat=True,
            ml_charges_include_vat=True,
            tax_advances_pct=1.25,
        )

        with patch(
            "app.services.calculator_service._load_marketplace_rates",
            return_value=(shipping_free, unit),
        ):
            without_shipping = calculate_sale_breakdown(data)

        with patch(
            "app.services.calculator_service._load_marketplace_rates",
            return_value=(shipping_paid, unit),
        ):
            with_shipping = calculate_sale_breakdown(data)
            recommended = calculate_sale_breakdown(
                replace(
                    data,
                    final_sale_price=with_shipping.target_final_price,
                )
            )

        self.assertEqual(recommended.logistics_total, 35_490)
        self.assertGreater(
            with_shipping.target_final_price,
            without_shipping.target_final_price + 35_490,
        )
        self.assertTrue(with_shipping.target_is_valid)
        self.assertGreaterEqual(
            with_shipping.target_achieved_margin,
            0.10,
        )

    def test_customer_pdf_is_white_label(self):
        summary = WholesaleListSummary(
            source_rows=1,
            included=1,
            units=1,
            with_normal_price=1,
            with_offer=0,
            discarded_offers=0,
            alternatives=0,
            without_stock_included=0,
            omitted_without_stock=0,
            omitted_without_price=0,
            omitted_alternatives=0,
            minimum_price=1_000,
            maximum_price=1_000,
            partial_totals=False,
        )
        run = WholesaleListRun(
            options=WholesaleListOptions("Cliente Demo", "31/12/2026", 20),
            items=(
                WholesaleListItem(
                    pn="ABC123",
                    description="Producto de prueba",
                    available=1,
                    item_type="NORMAL",
                    base_cost=700,
                    equalized_cost=0,
                    normal_price_without_vat=1_000,
                    normal_price_with_vat=1_210,
                    offer_price_without_vat=None,
                    offer_price_with_vat=None,
                    observation="",
                ),
            ),
            discarded_equalized=(),
            summary=summary,
            warnings=(),
            source_file="demo.xlsx",
            source_sheet="Stock",
            created_at="2026-08-12T00:00:00+00:00",
        )
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = export_wholesale_pdf(
                run,
                Path(directory) / "lista.pdf",
            )
            raw = pdf_path.read_bytes()

        self.assertNotIn(b"PriceFlow", raw)
        self.assertNotIn(b"PRICEFLOW", raw)
        self.assertNotIn(b"CommerceFlow", raw)
        self.assertNotIn(b"COMMERCEFLOW", raw)


if __name__ == "__main__":
    unittest.main()
