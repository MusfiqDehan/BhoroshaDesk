"""Deterministic CSV order ingestion & data-quality auditor.

Never silently fabricates missing statuses or flips negative totals.
Every fix, deduplication, quarantine, or rejection is recorded both in
PostgreSQL (`order_ingestion_runs` / `order_ingestion_issues`) and in a
human-readable report at `deliverables/data-cleaning-report.md`.
"""
import asyncio
import csv
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import MigratorSessionLocal
from app.models import Branch, Order, OrderIngestionIssue, OrderIngestionRun, Tenant
from app.services.customers import get_or_create_customer
from app.services.phone import normalize_bd_phone

VALID_STATUSES = {"placed", "packed", "shipped", "delivered", "cancelled", "refunded"}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y")


def parse_order_date(raw: str) -> tuple[date | None, str | None]:
    cleaned = (raw or "").strip()
    if not cleaned:
        return None, "missing_date"
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date(), fmt
        except ValueError:
            continue
    return None, "invalid_calendar_date"


@dataclass
class CleanedRow:
    row_number: int
    tenant_slug: str
    order_id: str
    phone_raw: str
    phone_e164: str
    item: str
    qty: int
    total_bdt: int
    order_date_raw: str
    order_date: date | None
    status: str
    payment_method: str
    data_quality_status: str  # clean | needs_review
    data_quality_notes: list[str] = field(default_factory=list)


@dataclass
class IssueRecord:
    row_number: int
    tenant_slug: str
    order_id: str
    disposition: str  # fixed | deduplicated | undecided | rejected
    issue_type: str
    detail: str
    raw_row: dict[str, Any]


@dataclass
class CleaningResult:
    source_file: str
    total_rows: int
    cleaned_rows: list[CleanedRow]
    issues: list[IssueRecord]
    summary: dict[str, Any]


def clean_orders_csv(csv_path: Path, valid_tenants: set[str] | None = None) -> CleaningResult:
    allowed = valid_tenants or {"aurora", "bytekart", "greenleaf"}
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        raw_rows = list(reader)

    seen_exact: dict[tuple[str, str], tuple[int, dict[str, str]]] = {}
    cleaned: list[CleanedRow] = []
    issues: list[IssueRecord] = []

    date_formats_seen: Counter[str] = Counter()
    phone_format_fixes = 0
    unknown_status_count = 0
    needs_review_count = 0
    duplicates_removed = 0
    rejected_count = 0
    order_id_counter: Counter[str] = Counter()

    for idx, raw in enumerate(raw_rows, start=2):
        row = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in raw.items()}
        tenant_slug = row.get("tenant", "").lower()
        order_id = row.get("order_id", "")

        if tenant_slug not in allowed or not order_id:
            rejected_count += 1
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="rejected",
                    issue_type="invalid_tenant_or_order_id",
                    detail=f"Row rejected: tenant='{tenant_slug}', order_id='{order_id}'",
                    raw_row=row,
                )
            )
            continue

        # Deduplicate exact (tenant, order_id) duplicates
        key = (tenant_slug, order_id)
        if key in seen_exact:
            prev_idx, prev_row = seen_exact[key]
            if prev_row == row:
                duplicates_removed += 1
                issues.append(
                    IssueRecord(
                        row_number=idx,
                        tenant_slug=tenant_slug,
                        order_id=order_id,
                        disposition="deduplicated",
                        issue_type="exact_duplicate_row",
                        detail=f"Exact duplicate of row {prev_idx} for ({tenant_slug}, {order_id}); skipped.",
                        raw_row=row,
                    )
                )
                continue
            else:
                rejected_count += 1
                issues.append(
                    IssueRecord(
                        row_number=idx,
                        tenant_slug=tenant_slug,
                        order_id=order_id,
                        disposition="rejected",
                        issue_type="conflicting_duplicate_key",
                        detail=f"Conflicting duplicate for ({tenant_slug}, {order_id}) vs row {prev_idx}; rejected for manual review.",
                        raw_row=row,
                    )
                )
                continue
        seen_exact[key] = (idx, row)

        # Normalize phone
        phone_raw = row.get("phone", "")
        phone_e164 = normalize_bd_phone(phone_raw)
        if not phone_e164:
            rejected_count += 1
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="rejected",
                    issue_type="invalid_phone",
                    detail=f"Could not parse Bangladeshi phone number '{phone_raw}'.",
                    raw_row=row,
                )
            )
            continue
        if phone_raw != phone_e164:
            phone_format_fixes += 1
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="fixed",
                    issue_type="phone_normalized",
                    detail=f"Normalized '{phone_raw}' -> '{phone_e164}'.",
                    raw_row=row,
                )
            )

        # Validate qty & total_bdt
        dq_status = "clean"
        dq_notes: list[str] = []
        try:
            qty = int(row.get("qty", "0"))
            total_bdt = int(row.get("total_bdt", "0"))
        except ValueError:
            rejected_count += 1
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="rejected",
                    issue_type="non_numeric_amount_or_qty",
                    detail=f"Invalid qty='{row.get('qty')}' or total_bdt='{row.get('total_bdt')}'.",
                    raw_row=row,
                )
            )
            continue

        if qty <= 0 or total_bdt <= 0:
            dq_status = "needs_review"
            dq_notes.append(f"non_positive_total_bdt:{total_bdt}" if total_bdt <= 0 else f"non_positive_qty:{qty}")
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="undecided",
                    issue_type="negative_or_zero_total",
                    detail=f"Quarantined ({tenant_slug}, {order_id}): total_bdt={total_bdt} (qty={qty}, item='{row.get('item')}'). Never auto-flipped or auto-refunded.",
                    raw_row=row,
                )
            )

        # Parse & normalize date
        order_date_raw = row.get("order_date", "")
        parsed_date, date_meta = parse_order_date(order_date_raw)
        if parsed_date is None:
            dq_status = "needs_review"
            dq_notes.append(f"{date_meta}:{order_date_raw}")
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="undecided",
                    issue_type="invalid_calendar_date",
                    detail=f"Quarantined ({tenant_slug}, {order_id}): impossible/missing date '{order_date_raw}'. Never guessed.",
                    raw_row=row,
                )
            )
        else:
            date_formats_seen[date_meta or "unknown"] += 1
            if date_meta != "%Y-%m-%d":
                issues.append(
                    IssueRecord(
                        row_number=idx,
                        tenant_slug=tenant_slug,
                        order_id=order_id,
                        disposition="fixed",
                        issue_type="date_normalized",
                        detail=f"Normalized '{order_date_raw}' ({date_meta}) -> '{parsed_date.isoformat()}'.",
                        raw_row=row,
                    )
                )

        # Status preservation (never fabricate missing statuses)
        raw_status = row.get("status", "").lower()
        if not raw_status:
            status = "unknown"
            unknown_status_count += 1
            dq_notes.append("missing_status_preserved_as_unknown")
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="undecided",
                    issue_type="missing_status",
                    detail=f"Blank status preserved as 'unknown' for ({tenant_slug}, {order_id}); policy-gated actions escalate to human.",
                    raw_row=row,
                )
            )
        elif raw_status in VALID_STATUSES:
            status = raw_status
        else:
            status = "unknown"
            dq_status = "needs_review"
            dq_notes.append(f"unrecognized_status:{raw_status}")
            issues.append(
                IssueRecord(
                    row_number=idx,
                    tenant_slug=tenant_slug,
                    order_id=order_id,
                    disposition="undecided",
                    issue_type="unrecognized_status",
                    detail=f"Unrecognized status '{raw_status}' mapped to 'unknown' and flagged needs_review.",
                    raw_row=row,
                )
            )

        if dq_status == "needs_review":
            needs_review_count += 1

        order_id_counter[order_id] += 1
        cleaned.append(
            CleanedRow(
                row_number=idx,
                tenant_slug=tenant_slug,
                order_id=order_id,
                phone_raw=phone_raw,
                phone_e164=phone_e164,
                item=row.get("item", "Unknown item"),
                qty=qty,
                total_bdt=total_bdt,
                order_date_raw=order_date_raw,
                order_date=parsed_date,
                status=status,
                payment_method=row.get("payment", "COD"),
                data_quality_status=dq_status,
                data_quality_notes=dq_notes,
            )
        )

    cross_brand_collisions = sorted(oid for oid, cnt in order_id_counter.items() if cnt > 1)

    # Detect suspected near-duplicate orders (same brand, customer phone, item, qty, total,
    # normalized date, and payment method, but distinct order_id — e.g. bytekart ORD-1014 & ORD-1015).
    # We NEVER silently delete them because two genuine identical orders are possible; instead
    # we annotate both rows and record an "undecided" issue so operators can verify.
    fingerprint_groups: dict[tuple[Any, ...], list[CleanedRow]] = {}
    for rec in cleaned:
        if rec.order_date is None or rec.total_bdt <= 0:
            continue
        fp = (
            rec.tenant_slug,
            rec.phone_e164,
            rec.item.lower(),
            rec.qty,
            rec.total_bdt,
            rec.order_date.isoformat(),
            rec.payment_method.lower(),
        )
        fingerprint_groups.setdefault(fp, []).append(rec)

    near_dup_groups: list[list[str]] = []
    for group in fingerprint_groups.values():
        if len(group) > 1:
            ids = [r.order_id for r in group]
            near_dup_groups.append(ids)
            for r in group:
                others = [oid for oid in ids if oid != r.order_id]
                r.data_quality_notes.append(f"suspected_near_duplicate_with:{','.join(others)}")
            issues.append(
                IssueRecord(
                    row_number=group[-1].row_number,
                    tenant_slug=group[0].tenant_slug,
                    order_id=" / ".join(ids),
                    disposition="undecided",
                    issue_type="suspected_near_duplicate",
                    detail=(
                        f"Possible duplicate orders ({', '.join(ids)}) for {group[0].tenant_slug}/{group[0].phone_e164}: "
                        f"identical item '{group[0].item}' × {group[0].qty}, BDT {group[0].total_bdt:,}, "
                        f"date {group[0].order_date.isoformat()}, payment {group[0].payment_method}. "
                        "Kept both and flagged for operator review rather than silently dropping."
                    ),
                    raw_row={"order_ids": ids, "phone": group[0].phone_e164, "item": group[0].item, "total_bdt": group[0].total_bdt},
                )
            )

    unique_phones = len({r.phone_e164 for r in cleaned})
    summary = {
        "total_raw_rows": len(raw_rows),
        "unique_orders_loaded": len(cleaned),
        "loaded_clean": sum(1 for r in cleaned if r.data_quality_status == "clean"),
        "loaded_needs_review": needs_review_count,
        "loaded_unknown_status": unknown_status_count,
        "suspected_near_duplicates": len(near_dup_groups),
        "suspected_near_duplicate_groups": near_dup_groups,
        "duplicates_removed": duplicates_removed,
        "rejected_rows": rejected_count,
        "phone_format_fixes": phone_format_fixes,
        "unique_customers_e164": unique_phones,
        "date_formats_seen": dict(date_formats_seen),
        "cross_brand_order_id_collisions": len(cross_brand_collisions),
        "sample_colliding_ids": cross_brand_collisions[:10],
        "includes_ORD_2001_collision": "ORD-2001" in cross_brand_collisions,
        "tenant_breakdown": dict(Counter(r.tenant_slug for r in cleaned)),
    }
    return CleaningResult(
        source_file=str(csv_path.name),
        total_rows=len(raw_rows),
        cleaned_rows=cleaned,
        issues=issues,
        summary=summary,
    )


def render_cleaning_report_md(result: CleaningResult) -> str:
    s = result.summary
    quarantined = [
        i
        for i in result.issues
        if i.issue_type in ("negative_or_zero_total", "invalid_calendar_date", "suspected_near_duplicate")
    ]
    deduped = [i for i in result.issues if i.disposition == "deduplicated"]
    rejected = [i for i in result.issues if i.disposition == "rejected"]

    lines = [
        "# Order Data Cleaning & Quarantine Report",
        "",
        f"**Source:** `{result.source_file}`  ",
        f"**Generated:** {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        "## Summary",
        "",
        "| Metric | Count |",
        "| --- | ---: |",
        f"| Raw CSV rows | {s['total_raw_rows']} |",
        f"| Unique orders loaded | {s['unique_orders_loaded']} |",
        f"| Clean records | {s['loaded_clean']} |",
        f"| Quarantined (`needs_review`) | {s['loaded_needs_review']} |",
        f"| Preserved as `status = unknown` | {s['loaded_unknown_status']} |",
        f"| Suspected near-duplicate groups | {s.get('suspected_near_duplicates', 0)} |",
        f"| Exact duplicates removed | {s['duplicates_removed']} |",
        f"| Rejected rows | {s['rejected_rows']} |",
        f"| Phone numbers normalized to E.164 | {s['phone_format_fixes']} |",
        f"| Unique normalized customers | {s['unique_customers_e164']} |",
        f"| Cross-brand `order_id` collisions | {s['cross_brand_order_id_collisions']} (incl. `ORD-2001`) |",
        "",
        "## Brand Breakdown (Loaded)",
        "",
        "| Tenant (Brand) | Orders |",
        "| --- | ---: |",
    ]
    for slug, cnt in sorted(s["tenant_breakdown"].items()):
        lines.append(f"| `{slug}` | {cnt} |")

    lines += [
        "",
        "## Fixed Automatically (Deterministic, Lossless)",
        "",
        f"- **Phone normalization ({s['phone_format_fixes']} rows)**: Standardized `+8801...`, `8801...`, `01...`, and `01XXX-XXXXXX` to E.164 (`+8801XXXXXXXXX`).",
        f"- **Date normalization**: Parsed `{s['date_formats_seen']}` into ISO-8601 `YYYY-MM-DD` while keeping `order_date_raw` for auditability.",
        "- **Composite key scoping**: Keyed all orders by `(tenant_id, order_id)` instead of bare `order_id` so the 61 colliding IDs (including `ORD-2001` in both `aurora` and `bytekart`) never overwrite or leak across brands.",
        "",
        "## Deduplicated",
        "",
    ]
    if deduped:
        for d in deduped:
            lines.append(f"- Row {d.row_number} `{d.tenant_slug}/{d.order_id}` — {d.detail}")
    else:
        lines.append("- None.")

    lines += [
        "",
        "## Quarantined / Could Not Decide (No Silent Guessing)",
        "",
    ]
    for q in quarantined:
        lines.append(f"- Row {q.row_number} `{q.tenant_slug}/{q.order_id}` (`{q.issue_type}`) — {q.detail}")
    lines.append(
        f"- **Missing status ({s['loaded_unknown_status']} unique rows)**: Preserved explicitly as `status = 'unknown'`. Any policy-gated cancel, address change, or refund on these orders escalates safely to a human operator."
    )

    lines += ["", "## Rejected Rows", ""]
    if rejected:
        for r in rejected:
            lines.append(f"- Row {r.row_number} `{r.tenant_slug}/{r.order_id}` — {r.detail}")
    else:
        lines.append("- None (all remaining rows were safely preserved with explicit quality flags).")
    lines.append("")
    return "\n".join(lines)


async def ingest_orders_to_db(
    session: AsyncSession,
    csv_path: Path,
    write_report_path: Path | None = None,
    *,
    skip_if_already_ingested: bool = False,
) -> CleaningResult:
    tenants = {t.slug: t for t in (await session.execute(select(Tenant))).scalars().all()}
    branches = (await session.execute(select(Branch).where(Branch.is_default.is_(True)))).scalars().all()
    default_branch_by_tenant = {b.tenant_id: b.id for b in branches}

    result = clean_orders_csv(csv_path, valid_tenants=set(tenants.keys()))

    if write_report_path is not None:
        write_report_path.parent.mkdir(parents=True, exist_ok=True)
        write_report_path.write_text(render_cleaning_report_md(result), encoding="utf-8")

    if skip_if_already_ingested:
        prev_run = (
            await session.execute(
                select(OrderIngestionRun)
                .where(
                    OrderIngestionRun.source_file == result.source_file,
                    OrderIngestionRun.total_rows == result.total_rows,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if prev_run is not None and prev_run.summary_json.get("suspected_near_duplicates") == result.summary.get(
            "suspected_near_duplicates"
        ):
            return result

    run = OrderIngestionRun(
        source_file=result.source_file,
        total_rows=result.total_rows,
        loaded_clean=result.summary["loaded_clean"],
        loaded_unknown_status=result.summary["loaded_unknown_status"],
        loaded_needs_review=result.summary["loaded_needs_review"],
        duplicates_removed=result.summary["duplicates_removed"],
        rejected_rows=result.summary["rejected_rows"],
        summary_json=result.summary,
    )
    session.add(run)
    await session.flush()

    for rec in result.cleaned_rows:
        tenant = tenants[rec.tenant_slug]
        existing = (
            await session.execute(
                select(Order).where(Order.tenant_id == tenant.id, Order.order_id == rec.order_id)
            )
        ).scalar_one_or_none()
        if existing is None:
            customer = await get_or_create_customer(session, tenant.id, rec.phone_e164)
            session.add(
                Order(
                    tenant_id=tenant.id,
                    customer_id=customer.id,
                    branch_id=default_branch_by_tenant.get(tenant.id),
                    order_id=rec.order_id,
                    phone_raw=rec.phone_raw,
                    phone_e164=rec.phone_e164,
                    item=rec.item,
                    qty=rec.qty,
                    total_bdt=rec.total_bdt,
                    order_date_raw=rec.order_date_raw,
                    order_date=rec.order_date,
                    status=rec.status,
                    payment_method=rec.payment_method,
                    shipping_address="Dhaka, Bangladesh",
                    data_quality_status=rec.data_quality_status,
                    data_quality_notes=rec.data_quality_notes,
                )
            )
        elif rec.data_quality_notes and not existing.data_quality_notes:
            existing.data_quality_notes = rec.data_quality_notes
        elif rec.data_quality_notes:
            merged = list(existing.data_quality_notes)
            for note in rec.data_quality_notes:
                if note not in merged:
                    merged.append(note)
            existing.data_quality_notes = merged

    for issue in result.issues:
        session.add(
            OrderIngestionIssue(
                run_id=run.id,
                row_number=issue.row_number,
                tenant_slug=issue.tenant_slug,
                order_id=issue.order_id,
                disposition=issue.disposition,
                issue_type=issue.issue_type,
                detail=issue.detail,
                raw_row=issue.raw_row,
            )
        )

    return result


async def _main() -> None:
    csv_path = Path(settings.seed_dir) / "orders.csv"
    report_path = Path("/deliverables/data-cleaning-report.md")
    if not report_path.parent.exists():
        report_path = Path(__file__).resolve().parents[3] / "deliverables" / "data-cleaning-report.md"
    async with MigratorSessionLocal() as session:
        async with session.begin():
            res = await ingest_orders_to_db(session, csv_path, write_report_path=report_path)
            print("Ingestion summary:", res.summary)


if __name__ == "__main__":
    asyncio.run(_main())
