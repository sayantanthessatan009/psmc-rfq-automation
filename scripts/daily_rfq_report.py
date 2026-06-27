#!/usr/bin/env python3
"""Daily PSMC/Tata RFQ alert and analysis report.

Reads the PSMC RFQ Command Centre Supabase tables, builds an at-a-glance
HTML email, and attaches CSV exports. The script is read-only against Supabase.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import email.message
import html
import json
import os
import smtplib
import ssl
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


STATUSES = [
    "Pending",
    "Quoted",
    "Accepted",
    "Regret / No Bid",
    "Supplier Price Pending",
    "Drawing Req Sent – Not Received",
    "Drawing Req Sent – Received",
    "Supplier Price Received – Not Yet Quoted",
    "Negotiation in Progress",
    "PO Received",
    "Dispatched",
    "Closed",
]

TERMINAL_STATUSES = {"Closed", "Dispatched", "PO Received", "Regret / No Bid"}
QUOTED_STATUSES = {"Quoted", "Accepted", "PO Received", "Dispatched"}
WON_STATUSES = {"Accepted", "PO Received", "Dispatched"}
FOLLOW_UP_STATUSES = {
    "Pending",
    "Supplier Price Pending",
    "Drawing Req Sent – Not Received",
    "Supplier Price Received – Not Yet Quoted",
    "Negotiation in Progress",
}

TABLES = {
    "rfqs": ("rfq_enquiries", "closing_date.asc"),
    "items": ("rfq_line_items", "line_number.asc"),
    "suppliers": ("psmc_suppliers", "supplier_name.asc"),
    "supplier_enquiries": ("psmc_supplier_enquiries", "created_at.desc"),
    "supplier_responses": ("psmc_supplier_responses", "response_date.desc"),
    "quotations": ("psmc_quotations", "logged_at.desc"),
}


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate daily RFQ alert report")
    parser.add_argument("--dry-run", action="store_true", help="Generate files and print summary without sending email")
    parser.add_argument("--sample", action="store_true", help="Use built-in sample data instead of Supabase")
    parser.add_argument("--out-dir", default=None, help="Directory for generated CSV/HTML files")
    parser.add_argument("--date", default=None, help="Report date in YYYY-MM-DD, defaults to today")
    return parser.parse_args()


def parse_date(value: Any) -> dt.datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(text)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def money(value: Any) -> Decimal:
    if value in (None, ""):
        return Decimal("0")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def fmt_money(value: Any) -> str:
    amount = money(value)
    return f"Rs {amount:,.0f}"


def days_until(value: Any, today: dt.date) -> int | None:
    parsed = parse_date(value)
    if parsed is None:
        return None
    return (parsed.date() - today).days


def supabase_headers(key: str) -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
    }


def supabase_select(base_url: str, key: str, table: str, order: str) -> list[dict[str, Any]]:
    base_url = base_url.rstrip("/")
    params = urllib.parse.urlencode({"select": "*", "order": order})
    url = f"{base_url}/rest/v1/{table}?{params}"
    rows: list[dict[str, Any]] = []
    offset = 0
    page_size = 1000

    while True:
        request = urllib.request.Request(url, headers={**supabase_headers(key), "Range": f"{offset}-{offset + page_size - 1}"})
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                page = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Supabase read failed for {table}: HTTP {exc.code} {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Supabase read failed for {table}: {exc.reason}") from exc

        if not isinstance(page, list):
            raise RuntimeError(f"Unexpected Supabase response for {table}: {page!r}")
        rows.extend(page)
        if len(page) < page_size:
            return rows
        offset += page_size


def fetch_data(sample: bool) -> dict[str, list[dict[str, Any]]]:
    if sample:
        return sample_data()

    supabase_url = env("SUPABASE_URL")
    supabase_key = env("SUPABASE_KEY")
    if not supabase_url or not supabase_key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY are required unless --sample is used")

    data: dict[str, list[dict[str, Any]]] = {}
    for key, (table, order) in TABLES.items():
        data[key] = supabase_select(supabase_url, supabase_key, table, order)
    return data


def sample_data() -> dict[str, list[dict[str, Any]]]:
    now = dt.datetime.now(dt.timezone.utc)
    return {
        "rfqs": [
            {
                "id": "sample-rfq-1",
                "rfq_number": "1104198001",
                "rfq_title": "Carbon Brush Holder Assembly",
                "closing_date": (now + dt.timedelta(days=1)).isoformat(),
                "ship_to_location": "Jamshedpur",
                "enquiry_status": "Pending",
                "total_items": 2,
                "updated_at": now.isoformat(),
            },
            {
                "id": "sample-rfq-2",
                "rfq_number": "1104198002",
                "rfq_title": "MCCB 100A 3P",
                "closing_date": (now + dt.timedelta(days=7)).isoformat(),
                "ship_to_location": "Kalinganagar",
                "enquiry_status": "Quoted",
                "total_items": 1,
                "updated_at": (now - dt.timedelta(days=2)).isoformat(),
            },
            {
                "id": "sample-rfq-3",
                "rfq_number": "1104198003",
                "rfq_title": "Porcelain Insulator 11kV",
                "closing_date": (now - dt.timedelta(days=1)).isoformat(),
                "ship_to_location": "Bokaro",
                "enquiry_status": "Drawing Req Sent – Not Received",
                "total_items": 1,
                "updated_at": now.isoformat(),
            },
        ],
        "items": [
            {"rfq_number": "1104198001", "line_number": 1, "material_description": "Carbon Brush", "quantity": 48, "uom": "NOS", "item_status": "Pending", "total_ex_gst": 42432},
            {"rfq_number": "1104198001", "line_number": 2, "material_description": "Carbon Brush Holder", "quantity": 12, "uom": "NOS", "item_status": "Supplier Price Pending", "total_ex_gst": 33120},
            {"rfq_number": "1104198002", "line_number": 1, "material_description": "MCCB 100A", "quantity": 6, "uom": "NOS", "item_status": "Quoted", "total_ex_gst": 53475},
            {"rfq_number": "1104198003", "line_number": 1, "material_description": "Porcelain Insulator", "quantity": 24, "uom": "NOS", "item_status": "Drawing Req Sent – Not Received", "total_ex_gst": 43920},
        ],
        "suppliers": [{"supplier_name": "Sample Supplier"}],
        "supplier_enquiries": [{"enq_ref": "ENQ-1", "rfq_number": "1104198001", "supplier_name": "Sample Supplier", "status": "Sent"}],
        "supplier_responses": [
            {"enq_ref": "ENQ-1", "rfq_number": "1104198001", "supplier_name": "Sample Supplier", "line_number": 1, "material_description": "Carbon Brush", "quoted_rate": 820, "lead_time_days": 14, "response_date": now.date().isoformat()}
        ],
        "quotations": [{"rfq_number": "1104198002", "quot_ref": "Q-001", "status": "Submitted", "total_ex_gst": 53475, "logged_at": now.isoformat()}],
    }


def build_analysis(data: dict[str, list[dict[str, Any]]], report_date: dt.date) -> dict[str, Any]:
    rfqs = data["rfqs"]
    items = data["items"]
    supplier_enquiries = data["supplier_enquiries"]
    supplier_responses = data["supplier_responses"]
    quotations = data["quotations"]

    item_count_by_rfq = Counter(str(item.get("rfq_number") or "") for item in items)
    responses_by_rfq = defaultdict(list)
    for response in supplier_responses:
        responses_by_rfq[str(response.get("rfq_number") or "")].append(response)

    enq_by_rfq = defaultdict(list)
    for enquiry in supplier_enquiries:
        enq_by_rfq[str(enquiry.get("rfq_number") or "")].append(enquiry)

    status_counts = Counter(str(rfq.get("enquiry_status") or "Pending") for rfq in rfqs)
    total_value = sum(money(item.get("total_ex_gst")) for item in items)
    quoted = sum(1 for rfq in rfqs if rfq.get("enquiry_status") in QUOTED_STATUSES)
    won = sum(1 for rfq in rfqs if rfq.get("enquiry_status") in WON_STATUSES)

    urgent_rows = []
    new_or_changed = []
    follow_ups = []
    for rfq in rfqs:
        status = str(rfq.get("enquiry_status") or "Pending")
        remaining = days_until(rfq.get("closing_date"), report_date)
        rfq_number = str(rfq.get("rfq_number") or "")
        response_count = len(responses_by_rfq.get(rfq_number, []))
        enquiry_count = len(enq_by_rfq.get(rfq_number, []))
        item_count = item_count_by_rfq.get(rfq_number, int(rfq.get("total_items") or 0))

        if remaining is not None and remaining <= 5 and status not in TERMINAL_STATUSES:
            urgency = "Overdue" if remaining < 0 else "Today" if remaining == 0 else f"{remaining} day(s)"
            urgent_rows.append({**rfq, "days_remaining": remaining, "urgency": urgency, "item_count": item_count, "response_count": response_count})

        updated = parse_date(rfq.get("updated_at") or rfq.get("created_at") or rfq.get("parsed_at"))
        if updated and (dt.datetime.combine(report_date, dt.time.min, tzinfo=updated.tzinfo) - updated).total_seconds() <= 86400:
            new_or_changed.append({**rfq, "item_count": item_count})

        if status in FOLLOW_UP_STATUSES and status not in TERMINAL_STATUSES:
            reason = status
            if enquiry_count and not response_count:
                reason = f"{status}; supplier response pending"
            follow_ups.append({**rfq, "reason": reason, "item_count": item_count, "response_count": response_count})

    urgent_rows.sort(key=lambda row: (row["days_remaining"], str(row.get("rfq_number") or "")))
    follow_ups.sort(key=lambda row: (days_until(row.get("closing_date"), report_date) if days_until(row.get("closing_date"), report_date) is not None else 9999, str(row.get("rfq_number") or "")))

    price_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for response in supplier_responses:
        key = f"{response.get('rfq_number') or ''}|{response.get('line_number') or ''}|{response.get('material_description') or ''}"
        price_groups[key].append(response)

    price_alerts = []
    for group in price_groups.values():
        priced = [row for row in group if money(row.get("quoted_rate")) > 0]
        if not priced:
            continue
        min_rate = min(money(row.get("quoted_rate")) for row in priced)
        max_rate = max(money(row.get("quoted_rate")) for row in priced)
        l1 = [row for row in priced if money(row.get("quoted_rate")) == min_rate][0]
        spread_pct = float(((max_rate - min_rate) / min_rate) * 100) if min_rate > 0 and len(priced) > 1 else 0.0
        if len(priced) > 1 or not l1.get("lead_time_days"):
            price_alerts.append({
                "rfq_number": l1.get("rfq_number"),
                "material": l1.get("material_description"),
                "l1_supplier": l1.get("supplier_name"),
                "l1_rate": min_rate,
                "spread_pct": spread_pct,
                "responses": len(priced),
                "lead_time_days": l1.get("lead_time_days"),
            })

    return {
        "report_date": report_date,
        "total_rfqs": len(rfqs),
        "total_items": len(items),
        "total_suppliers": len(data["suppliers"]),
        "total_enquiries": len(supplier_enquiries),
        "total_supplier_responses": len(supplier_responses),
        "total_quotations": len(quotations),
        "status_counts": status_counts,
        "open_rfqs": sum(1 for rfq in rfqs if rfq.get("enquiry_status") not in TERMINAL_STATUSES),
        "quoted_rfqs": quoted,
        "won_rfqs": won,
        "pipeline_value": total_value,
        "urgent_rows": urgent_rows,
        "new_or_changed": new_or_changed,
        "follow_ups": follow_ups[:25],
        "price_alerts": price_alerts[:25],
        "item_count_by_rfq": item_count_by_rfq,
        "responses_by_rfq": responses_by_rfq,
    }


def html_table(headers: list[str], rows: list[list[Any]], empty: str) -> str:
    if not rows:
        return f"<p>{html.escape(empty)}</p>"
    head = "".join(f"<th>{html.escape(header)}</th>" for header in headers)
    body_rows = []
    for row in rows:
        body_rows.append("<tr>" + "".join(f"<td>{html.escape(str(cell if cell is not None else ''))}</td>" for cell in row) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>"


def render_html(analysis: dict[str, Any]) -> str:
    status_rows = [[status, analysis["status_counts"].get(status, 0)] for status in STATUSES if analysis["status_counts"].get(status, 0)]
    urgent_rows = [
        [
            row.get("rfq_number"),
            row.get("rfq_title"),
            row.get("ship_to_location"),
            row.get("enquiry_status"),
            row.get("urgency"),
            row.get("item_count"),
            row.get("response_count"),
        ]
        for row in analysis["urgent_rows"][:20]
    ]
    follow_rows = [
        [row.get("rfq_number"), row.get("rfq_title"), row.get("reason"), row.get("item_count"), row.get("response_count")]
        for row in analysis["follow_ups"][:20]
    ]
    price_rows = [
        [row.get("rfq_number"), row.get("material"), row.get("l1_supplier"), fmt_money(row.get("l1_rate")), f"{row.get('spread_pct', 0):.1f}%", row.get("lead_time_days") or "Missing"]
        for row in analysis["price_alerts"][:20]
    ]

    critical_count = sum(1 for row in analysis["urgent_rows"] if row["days_remaining"] <= 1)
    report_date = analysis["report_date"].strftime("%Y-%m-%d")
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    body {{ font-family: Arial, sans-serif; color: #1f2937; line-height: 1.45; }}
    h1 {{ font-size: 22px; margin-bottom: 4px; }}
    h2 {{ font-size: 16px; margin-top: 24px; border-bottom: 1px solid #d1d5db; padding-bottom: 6px; }}
    .muted {{ color: #6b7280; }}
    .kpis {{ display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 8px; margin: 16px 0; }}
    .kpi {{ border: 1px solid #d1d5db; border-radius: 6px; padding: 10px; }}
    .kpi strong {{ display: block; font-size: 22px; color: #111827; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 8px; }}
    th, td {{ border: 1px solid #d1d5db; padding: 7px; font-size: 13px; text-align: left; vertical-align: top; }}
    th {{ background: #f3f4f6; }}
    .alert {{ background: #fff7ed; border-left: 4px solid #f97316; padding: 10px; margin: 14px 0; }}
  </style>
</head>
<body>
  <h1>Daily Tata RFQ Alert</h1>
  <p class="muted">Report date: {html.escape(report_date)}</p>
  <div class="alert"><strong>{critical_count} critical</strong> RFQ(s) are overdue, due today, or due tomorrow. <strong>{len(analysis["urgent_rows"])}</strong> RFQ(s) are closing within 5 days.</div>
  <div class="kpis">
    <div class="kpi"><strong>{analysis["total_rfqs"]}</strong>Total RFQs</div>
    <div class="kpi"><strong>{analysis["open_rfqs"]}</strong>Open RFQs</div>
    <div class="kpi"><strong>{analysis["quoted_rfqs"]}</strong>Quoted RFQs</div>
    <div class="kpi"><strong>{analysis["won_rfqs"]}</strong>Won / PO / Dispatched</div>
    <div class="kpi"><strong>{analysis["total_items"]}</strong>Line Items</div>
    <div class="kpi"><strong>{analysis["total_supplier_responses"]}</strong>Supplier Responses</div>
    <div class="kpi"><strong>{analysis["total_quotations"]}</strong>Quotations</div>
    <div class="kpi"><strong>{fmt_money(analysis["pipeline_value"])}</strong>Pipeline Ex-GST</div>
  </div>
  <h2>Urgent RFQs</h2>
  {html_table(["RFQ", "Title", "Plant", "Status", "Due", "Items", "Responses"], urgent_rows, "No RFQs closing within 5 days.")}
  <h2>Action Follow-Ups</h2>
  {html_table(["RFQ", "Title", "Reason", "Items", "Responses"], follow_rows, "No follow-up actions detected.")}
  <h2>Price / Supplier Signals</h2>
  {html_table(["RFQ", "Material", "L1 Supplier", "L1 Rate", "Spread", "L1 Lead Time"], price_rows, "No price comparison signals yet.")}
  <h2>Status Breakdown</h2>
  {html_table(["Status", "RFQ Count"], status_rows, "No statuses found.")}
  <p class="muted">CSV attachments include full RFQ master, line items, urgent alerts, and supplier response status.</p>
</body>
</html>"""


def write_csv(path: Path, rows: list[dict[str, Any]], headers: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_outputs(data: dict[str, list[dict[str, Any]]], analysis: dict[str, Any], out_dir: Path) -> tuple[Path, list[Path]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = analysis["report_date"].strftime("%Y-%m-%d")
    html_path = out_dir / f"daily_tata_rfq_alert_{stamp}.html"
    html_path.write_text(render_html(analysis), encoding="utf-8")

    response_count = {rfq: len(rows) for rfq, rows in analysis["responses_by_rfq"].items()}
    urgent_export = []
    for row in analysis["urgent_rows"]:
        urgent_export.append({
            "rfq_number": row.get("rfq_number"),
            "rfq_title": row.get("rfq_title"),
            "closing_date": row.get("closing_date"),
            "days_remaining": row.get("days_remaining"),
            "urgency": row.get("urgency"),
            "ship_to_location": row.get("ship_to_location"),
            "enquiry_status": row.get("enquiry_status"),
            "item_count": row.get("item_count"),
            "supplier_response_count": row.get("response_count"),
        })

    supplier_status = []
    for rfq in data["rfqs"]:
        rfq_number = str(rfq.get("rfq_number") or "")
        supplier_status.append({
            "rfq_number": rfq_number,
            "rfq_title": rfq.get("rfq_title"),
            "enquiry_status": rfq.get("enquiry_status"),
            "closing_date": rfq.get("closing_date"),
            "line_items": analysis["item_count_by_rfq"].get(rfq_number, 0),
            "supplier_responses": response_count.get(rfq_number, 0),
        })

    attachments = [
        out_dir / f"rfq_master_{stamp}.csv",
        out_dir / f"rfq_line_items_{stamp}.csv",
        out_dir / f"urgent_rfq_alerts_{stamp}.csv",
        out_dir / f"supplier_response_status_{stamp}.csv",
    ]
    write_csv(attachments[0], data["rfqs"], sorted({key for row in data["rfqs"] for key in row.keys()}))
    write_csv(attachments[1], data["items"], sorted({key for row in data["items"] for key in row.keys()}))
    write_csv(attachments[2], urgent_export, ["rfq_number", "rfq_title", "closing_date", "days_remaining", "urgency", "ship_to_location", "enquiry_status", "item_count", "supplier_response_count"])
    write_csv(attachments[3], supplier_status, ["rfq_number", "rfq_title", "enquiry_status", "closing_date", "line_items", "supplier_responses"])
    return html_path, attachments


def require_email_env() -> dict[str, str]:
    names = ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "REPORT_FROM_EMAIL", "REPORT_TO_EMAILS"]
    missing = [name for name in names if not env(name)]
    if missing:
        raise RuntimeError(f"Missing email environment variables: {', '.join(missing)}")
    return {name: env(name, "") or "" for name in names}


def send_email(subject: str, html_body: str, attachments: list[Path]) -> None:
    cfg = require_email_env()
    message = email.message.EmailMessage()
    message["Subject"] = subject
    message["From"] = cfg["REPORT_FROM_EMAIL"]
    recipients = [part.strip() for part in cfg["REPORT_TO_EMAILS"].split(",") if part.strip()]
    message["To"] = ", ".join(recipients)
    message.set_content("Your email client does not support HTML. Please see the attached CSV report files.")
    message.add_alternative(html_body, subtype="html")

    for path in attachments:
        message.add_attachment(path.read_bytes(), maintype="text", subtype="csv", filename=path.name)

    port = int(cfg["SMTP_PORT"])
    if port == 465:
        with smtplib.SMTP_SSL(cfg["SMTP_HOST"], port, context=ssl.create_default_context(), timeout=45) as smtp:
            smtp.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            smtp.send_message(message)
    else:
        with smtplib.SMTP(cfg["SMTP_HOST"], port, timeout=45) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            smtp.send_message(message)


def main() -> int:
    args = parse_args()
    report_date = dt.date.fromisoformat(args.date) if args.date else dt.datetime.now().date()
    out_dir = Path(args.out_dir) if args.out_dir else Path(tempfile.mkdtemp(prefix="psmc-rfq-report-"))

    data = fetch_data(args.sample)
    analysis = build_analysis(data, report_date)
    html_path, attachments = write_outputs(data, analysis, out_dir)
    html_body = html_path.read_text(encoding="utf-8")
    subject = f"Daily Tata RFQ Alert - {report_date.isoformat()}"

    print(f"Generated report: {html_path}")
    for path in attachments:
        print(f"Generated attachment: {path}")
    print(f"RFQs: {analysis['total_rfqs']} | urgent: {len(analysis['urgent_rows'])} | follow-ups: {len(analysis['follow_ups'])}")

    if args.dry_run:
        print("Dry run enabled; email not sent.")
        return 0

    send_email(subject, html_body, attachments)
    print("Email sent.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
