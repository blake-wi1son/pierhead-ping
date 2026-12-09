# Cost model

**Expected cost: $0/month.** Every service stays inside Google Cloud's free tier:

| | Estimate | Free tier | Used |
|---|---|---|---|
| Storage (grows over time) | about 2.5 GB per year | 10 GB | 25% in year 1 |
| Queries | about 140 GB per month | 1 TB per month | about 14% |
| Compute (Cloud Run Job) | 43,000–65,000 vCPU-seconds per month | 180,000 | 24–36% |

Napkin math, rounded on purpose. Free-tier amounts are per billing account, per month.

## Storage

Raw data is pulled every hour (24 pulls a day) and kept.

- **NWS (National Weather Service) forecast:** about 200 KB per pull
  → 200 KB × 24 × 365 = 1,752,000 KB ≈ **1.75 GB per year**
- **NWS alerts:** about 6 KB per pull → about **0.05 GB per year**
- **NDBC (National Data Buoy Center) buoys and shore stations:** each file holds 45 days, and each
  pull keeps only the newest 24 hours (about 1/45 of the file):
  - Muskegon buoy 81 KB, Muskegon station 591 KB, Holland station 987 KB → about 37 KB per pull
  - Plus the Holland buoy (599 KB) from April to November → about 50 KB per pull
  - Averaged over the year → about **0.4 GB per year**
- **dbt models** are small extracts of the raw data; allow about 10% on top.

**Total: about 2.5 GB per year.**

Storage adds up; it doesn't reset like the query allowance. At about 2.5 GB a year, the 10 GB free
tier lasts about 4 years. After that, BigQuery charges about $0.02 per GB per month, or about $0.01
for data unchanged for 90 days (most of it, since raw data is never edited), so pennies a month.

## Queries

BigQuery bills every query for at least **10 MB per table it reads**. Our tables are tiny (KB to
MB per pull), so nearly every query is billed that minimum, and the minimum drives the estimate.

- **Hourly run:** 24 runs × about 15 queries × 10 MB = **3.6 GB per day**
- **Nightly full build:** about 50 queries (every model plus every test; each test is a query) ×
  about 20 MB = **1 GB per day**
- **Total:** about 4.6 GB per day
  - Per month: 4.6 × 30 ≈ **140 GB**, about 14% of the free 1 TB
  - Per day: 4.6 GB vs the hard cap of 20 GiB (about 21 GB)

Development queries and the Streamlit dashboard (cached for 10 minutes) add maybe 10–30 GB per
month and still fit easily.

## Compute

The hourly Cloud Run Job runs 24 × 30 = 720 times a month. At 60–90 seconds per run on 1 vCPU:

- 720 × 60 = 43,200 to 720 × 90 = 64,800 **vCPU-seconds per month**, vs 180,000 free
- Memory at 1 GiB: the same 43,200–64,800 GiB-seconds, vs 360,000 free

Also within the free tier:
- Cloud Scheduler: 1 job; 3 are free.
- Secret Manager: 1 secret, read about 720 times a month.

**Watch item:** Artifact Registry stores the job's container images. Storage past 0.5 GB costs
about $0.10/GB per month, and an image with dbt in it can be several hundred MB. Keep only the most
recent 1–2 images.

## Worst case

What's the most a bug could cost, given the guardrails?

| Bug | What limits it | Worst monthly cost | Status |
|---|---|---|---|
| A query scans far more than expected | Daily BigQuery cap of 20 GiB, so at most 620 GiB a month | **$0** (under the 1 TB free tier) | In place (`infra/gcp_setup.sh`) |
| The extractor loads the same data over and over | BigQuery allows 1,500 load jobs per table per day; about 1 MB each → at most about 45 GB a month | **under $1** | Built into BigQuery |
| The dashboard's key leaks | Read-only on `dbt_prod`, and its queries count toward the same 20 GiB cap | **$0** | Access in place; key not created yet |
| Every job run hangs until it times out | 3-minute timeout, no retries → at most 720 × 180 = 129,600 vCPU-seconds | **$0** (with defaults: about $30) | Planned: set when the Cloud Run Job is created |

**Why the last row needs settings:** Cloud Run Jobs default to a 10-minute timeout and 3 retries.
If every run hung, that's 4 attempts × 10 min × 720 runs ≈ 1.7M vCPU-seconds, about $30 a month.
A 3-minute timeout with no retries (the next hourly run acts as the retry) keeps the same failure
inside the free tier. The job doesn't exist yet, so there's no exposure today.

The budget alert emails at $1, $2 and $3 of monthly spend on this project. Billing data can lag by
hours, so the hard limits above are the real protection and the budget email is the backstop.
