# PSMC RFQ Automation Summary

Date created: 2026-06-27

## What Was Built

Built a standalone daily RFQ reporting automation for the PSMC/Tata RFQ Command Centre app:

```text
https://psmc-rfq-command-centre.vercel.app/
```

The automation reads RFQ data from Supabase, analyzes the current RFQ dashboard state, creates an HTML alert report, exports CSV files, and sends the report by email.

## Where It Was Saved

```text
C:\Users\cyan\psmc-rfq-automation
```

## Main Files Created

```text
.github/workflows/daily-rfq-report.yml
scripts/daily_rfq_report.py
tests/test_daily_rfq_report.py
requirements.txt
README.md
.gitignore
reference/implementation-summary.md
```

## Data Sources

The app was inspected and these Supabase tables were mapped:

- `rfq_enquiries`
- `rfq_line_items`
- `psmc_suppliers`
- `psmc_supplier_enquiries`
- `psmc_supplier_responses`
- `psmc_quotations`

The automation is read-only and does not update the RFQ app.

## Report Output

The daily report includes:

- Total RFQs
- Open RFQs
- Quoted RFQs
- Won, PO received, and dispatched RFQs
- Urgent RFQs closing within 5 days
- Critical overdue, due today, and due tomorrow RFQs
- Supplier response gaps
- L1 supplier and price signals where data exists
- RFQ status breakdown

CSV attachments generated:

- `rfq_master_YYYY-MM-DD.csv`
- `rfq_line_items_YYYY-MM-DD.csv`
- `urgent_rfq_alerts_YYYY-MM-DD.csv`
- `supplier_response_status_YYYY-MM-DD.csv`

## Automation Schedule

GitHub Actions workflow:

```text
.github/workflows/daily-rfq-report.yml
```

Runs daily at:

```text
08:00 IST
02:30 UTC
```

It can also be run manually from the GitHub Actions tab.

## Required GitHub Secrets

```text
SUPABASE_URL
SUPABASE_KEY
SMTP_HOST
SMTP_PORT
SMTP_USER
SMTP_PASSWORD
REPORT_FROM_EMAIL
REPORT_TO_EMAILS
```

## User Manual

A full end-to-end setup guide was written here:

```text
C:\Users\cyan\psmc-rfq-automation\README.md
```

It covers GitHub push, secrets setup, manual run, local dry-run, troubleshooting, and maintenance.

## Verification Status

Local Python tests and dry-run could not be executed because Python was not installed in the local Windows shell at creation time. The GitHub Actions workflow installs Python automatically when run on GitHub.

Git also appeared unavailable locally, so the project still needs to be pushed after Git is installed or from another machine with Git available.
