# PSMC Daily RFQ Automation User Manual

This automation reads RFQ data from the PSMC/Tata RFQ Command Centre Supabase database, creates a daily at-a-glance RFQ analysis report, and emails the report with CSV attachments.

Local project folder:

```text
C:\Users\cyan\psmc-rfq-automation
```

Source app analyzed:

```text
https://psmc-rfq-command-centre.vercel.app/
```

## What Is Included

```text
psmc-rfq-automation/
  .github/workflows/daily-rfq-report.yml
  scripts/daily_rfq_report.py
  tests/test_daily_rfq_report.py
  requirements.txt
  README.md
  .gitignore
```

Main files:

- `scripts/daily_rfq_report.py` runs the report automation.
- `.github/workflows/daily-rfq-report.yml` runs it every day in GitHub Actions.
- `tests/test_daily_rfq_report.py` contains unit tests for the report logic.
- `README.md` is this user manual.

## What The Automation Reads

The automation is read-only. It pulls data from these Supabase REST tables:

- `rfq_enquiries`
- `rfq_line_items`
- `psmc_suppliers`
- `psmc_supplier_enquiries`
- `psmc_supplier_responses`
- `psmc_quotations`

It does not modify RFQ data in the app.

## What The Daily Report Shows

The HTML email report includes:

- Total RFQs
- Open RFQs
- Quoted RFQs
- Won, PO received, and dispatched RFQs
- RFQs closing within 5 days
- Critical RFQs that are overdue, due today, or due tomorrow
- RFQs waiting for supplier prices, drawings, negotiation, or internal action
- Supplier response coverage
- Lowest quoted supplier signals where supplier response data exists
- RFQ status breakdown

The email also attaches these CSV files:

- `rfq_master_YYYY-MM-DD.csv`
- `rfq_line_items_YYYY-MM-DD.csv`
- `urgent_rfq_alerts_YYYY-MM-DD.csv`
- `supplier_response_status_YYYY-MM-DD.csv`

## Required Accounts And Access

You need:

- A GitHub account
- A GitHub repository for this automation
- Supabase project URL for the RFQ Command Centre
- Supabase API key with read access to the RFQ tables
- SMTP email credentials for sending the daily report

Use a service-role key only if your Supabase row-level security requires it. If an anon key can read the required tables safely, prefer the anon key.

## GitHub Push Setup

Open PowerShell in the project folder:

```powershell
cd C:\Users\cyan\psmc-rfq-automation
```

Initialize git:

```powershell
git init
```

Add the files:

```powershell
git add .
```

Create the first commit:

```powershell
git commit -m "Add daily RFQ automation"
```

Create an empty repository on GitHub, then connect this local folder to it:

```powershell
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

Replace `YOUR-USERNAME` and `YOUR-REPOSITORY` with your actual GitHub username and repository name.

If Git is not installed on this computer, install Git for Windows first:

```text
https://git-scm.com/download/win
```

## GitHub Secrets Setup

In GitHub:

1. Open your repository.
2. Go to `Settings`.
3. Go to `Secrets and variables`.
4. Open `Actions`.
5. Click `New repository secret`.
6. Add each secret below.

Required secrets:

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

Example values:

```text
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-api-key
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=alerts@yourcompany.com
SMTP_PASSWORD=your-email-app-password
REPORT_FROM_EMAIL=alerts@yourcompany.com
REPORT_TO_EMAILS=buyer1@yourcompany.com,buyer2@yourcompany.com
```

`REPORT_TO_EMAILS` supports multiple comma-separated email addresses.

For Gmail, use an app password instead of your normal Gmail password.

## Daily Schedule

The GitHub Actions workflow runs every day at:

```text
08:00 IST
02:30 UTC
```

The schedule is configured here:

```text
.github/workflows/daily-rfq-report.yml
```

Current cron:

```yaml
cron: "30 2 * * *"
```

## Run The Automation Manually In GitHub

After pushing the repository and adding secrets:

1. Open the GitHub repository.
2. Go to `Actions`.
3. Select `Daily RFQ Alert Report`.
4. Click `Run workflow`.
5. Select the `main` branch.
6. Click `Run workflow`.

When the run completes:

- The configured recipients should receive the HTML email.
- GitHub will also store the generated report files as a workflow artifact named `daily-rfq-report`.

## Run Locally With Sample Data

This checks the report generator without Supabase and without sending email:

```powershell
cd C:\Users\cyan\psmc-rfq-automation
python scripts\daily_rfq_report.py --sample --dry-run --out-dir .\report-output
```

Expected result:

- No email is sent.
- HTML and CSV files are created in `report-output`.

## Run Locally With Real Supabase Data

Set Supabase credentials:

```powershell
$env:SUPABASE_URL="https://your-project.supabase.co"
$env:SUPABASE_KEY="your-supabase-api-key"
```

Run without sending email:

```powershell
python scripts\daily_rfq_report.py --dry-run --out-dir .\report-output
```

Run and send email:

```powershell
$env:SMTP_HOST="smtp.gmail.com"
$env:SMTP_PORT="587"
$env:SMTP_USER="alerts@yourcompany.com"
$env:SMTP_PASSWORD="your-email-app-password"
$env:REPORT_FROM_EMAIL="alerts@yourcompany.com"
$env:REPORT_TO_EMAILS="buyer1@yourcompany.com,buyer2@yourcompany.com"
python scripts\daily_rfq_report.py --out-dir .\report-output
```

## Run Tests

```powershell
cd C:\Users\cyan\psmc-rfq-automation
python -m unittest discover -s tests
```

Note: Python was not installed in the local Windows shell when this project was created, so local tests could not be executed here. GitHub Actions installs Python automatically.

Install Python for local testing:

```text
https://www.python.org/downloads/windows/
```

During installation, enable `Add python.exe to PATH`.

## End-To-End Implementation Checklist

Use this checklist to launch the automation:

1. Install Git for Windows if `git` is not available.
2. Install Python if you want to test locally.
3. Open `C:\Users\cyan\psmc-rfq-automation`.
4. Run the sample dry run locally if Python is installed.
5. Create a new GitHub repository.
6. Push this project to GitHub.
7. Add all required GitHub Actions secrets.
8. Open the GitHub `Actions` tab.
9. Run `Daily RFQ Alert Report` manually once.
10. Confirm the email arrives.
11. Download the `daily-rfq-report` artifact and check the CSV files.
12. Leave the workflow enabled for the automatic 08:00 IST daily run.

## Troubleshooting

If the GitHub Action fails with Supabase errors:

- Check `SUPABASE_URL`.
- Check `SUPABASE_KEY`.
- Confirm the key has read access to all required tables.
- Confirm table names match the RFQ Command Centre database.

If the GitHub Action succeeds but no email arrives:

- Check `SMTP_HOST` and `SMTP_PORT`.
- Check `SMTP_USER` and `SMTP_PASSWORD`.
- Check whether the email provider requires an app password.
- Check spam or quarantine folders.
- Confirm `REPORT_TO_EMAILS` contains valid comma-separated email addresses.

If no RFQs appear in the report:

- Confirm the app database has records in `rfq_enquiries`.
- Confirm the Supabase key can read rows through REST.
- Run locally with `--dry-run` to inspect generated files before email delivery.

## Security Notes

- Do not commit Supabase keys or SMTP passwords into this repository.
- Keep credentials only in GitHub repository secrets or local environment variables.
- Rotate credentials if they are pasted into chat, email, or committed by mistake.
- Use the least-privileged Supabase key that can read the required report data.

## Maintenance

To change the report schedule, edit:

```text
.github/workflows/daily-rfq-report.yml
```

To change report logic, edit:

```text
scripts/daily_rfq_report.py
```

To change recipients, update this GitHub secret:

```text
REPORT_TO_EMAILS
```

To add more report columns, update the CSV-writing functions in:

```text
scripts/daily_rfq_report.py
```
