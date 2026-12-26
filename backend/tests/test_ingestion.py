from pathlib import Path

from app.core.config import settings
from app.services.ingestion import clean_orders_csv
from app.services.phone import normalize_bd_phone


def test_phone_normalization():
    assert normalize_bd_phone("+8801711000001") == "+8801711000001"
    assert normalize_bd_phone("8801711000003") == "+8801711000003"
    assert normalize_bd_phone("01711000001") == "+8801711000001"
    assert normalize_bd_phone("01711-000001") == "+8801711000001"
    assert normalize_bd_phone("invalid") is None


def test_orders_csv_cleaning_exact_counts():
    csv_path = Path(settings.seed_dir) / "orders.csv"
    res = clean_orders_csv(csv_path)
    s = res.summary
    assert s["total_raw_rows"] == 185
    assert s["duplicates_removed"] == 1
    assert s["unique_orders_loaded"] == 184
    assert s["loaded_needs_review"] == 2
    assert s["suspected_near_duplicates"] == 1
    assert ["ORD-1014", "ORD-1015"] in s["suspected_near_duplicate_groups"]
    assert s["unique_customers_e164"] == 43
    assert s["includes_ORD_2001_collision"] is True
    assert s["cross_brand_order_id_collisions"] >= 60

    quarantined = {(r.tenant_slug, r.order_id) for r in res.cleaned_rows if r.data_quality_status == "needs_review"}
    assert ("aurora", "ORD-1005") in quarantined  # negative total -13600
    assert ("bytekart", "ORD-1010") in quarantined  # impossible date 31/11/2026

    # Missing statuses are preserved as 'unknown' (never fabricated)
    unknowns = [r for r in res.cleaned_rows if r.status == "unknown"]
    assert len(unknowns) == 26
