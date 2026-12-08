#!/usr/bin/env bash
# One-time setup for the pierhead-ping Google Cloud project. Run from the repo root:
#     ./infra/gcp_setup.sh
#
# Safe to re-run: every step either checks first or overwrites with the same values.
# Needs: gcloud installed and signed in (gcloud auth login).
set -euo pipefail  # stop at the first error; treat unset variables as errors

PROJECT=pierhead-ping
BUDGET_NAME="pierhead-ping-3-dollar-alert"
BUDGET_USD=3
QUERY_CAP_GIB=20   # BigQuery hard limit: GiB of data scanned per day, across the whole project

# Point every gcloud command at this project without changing the laptop's active configuration.
export CLOUDSDK_CORE_PROJECT="$PROJECT"
export CLOUDSDK_CORE_DISABLE_PROMPTS=1

BILLING_ACCOUNT=$(gcloud billing projects describe "$PROJECT" --format='value(billingAccountName)')
BILLING_ACCOUNT=${BILLING_ACCOUNT#billingAccounts/}   # keep only the ID

echo "== 1. Turn on the Google Cloud services we use"
# Enabling a service is free; only using it can cost money.
#   bigquery        - the data warehouse
#   billingbudgets  - budget alert emails
#   cloudquotas     - hard usage limits
#   iam, cloudresourcemanager - service accounts and the permissions they're granted
gcloud services enable \
    bigquery.googleapis.com \
    billingbudgets.googleapis.com \
    cloudquotas.googleapis.com \
    iam.googleapis.com \
    cloudresourcemanager.googleapis.com

echo "== 2. Budget alert: emails at \$1, \$2 and \$3 of monthly spend on this project"
# A budget only sends email. It never stops spending; the quota in step 3 does that.
if gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" --billing-project="$PROJECT" \
        --format='value(displayName)' | grep -qx "$BUDGET_NAME"; then
    echo "   already exists"
else
    gcloud billing budgets create \
        --billing-account="$BILLING_ACCOUNT" \
        --billing-project="$PROJECT" \
        --display-name="$BUDGET_NAME" \
        --budget-amount="${BUDGET_USD}USD" \
        --filter-projects="projects/$PROJECT" \
        --threshold-rule=percent=0.33 \
        --threshold-rule=percent=0.67 \
        --threshold-rule=percent=1.0
fi

echo "== 3. BigQuery hard limit: ${QUERY_CAP_GIB} GiB of queries per day"
# Past this limit, queries fail instead of costing money. The count resets at midnight
# Pacific time. ${QUERY_CAP_GIB} GiB/day x 30 days stays under BigQuery's free 1 TB/month.
# There's no plain gcloud command for this yet, so call the Cloud Quotas API directly.
#   allowMissing=true creates the setting the first time and updates it after that.
#   ignoreSafetyChecks: Google blocks quota cuts of more than 10% unless acknowledged.
#   The default is 200 TiB/day, so cutting to a few GiB is a deliberate ~99.99% decrease.
QUOTA_URL="https://cloudquotas.googleapis.com/v1/projects/$PROJECT/locations/global/quotaPreferences/bigquery-query-usage-per-day"
curl --silent --show-error --fail-with-body --request PATCH \
    --header "Authorization: Bearer $(gcloud auth print-access-token)" \
    --header "x-goog-user-project: $PROJECT" \
    --header "Content-Type: application/json" \
    "$QUOTA_URL?allowMissing=true&ignoreSafetyChecks=QUOTA_DECREASE_PERCENTAGE_TOO_HIGH" \
    --data "{
        \"service\": \"bigquery.googleapis.com\",
        \"quotaId\": \"QueryUsagePerDay\",
        \"quotaConfig\": {\"preferredValue\": \"$((QUERY_CAP_GIB * 1024))\"}
    }" > /dev/null || { echo "   quota update failed (rerun the curl without '> /dev/null' to see why)"; exit 1; }
echo "   set to $((QUERY_CAP_GIB * 1024)) MiB/day"

echo "== 4. BigQuery datasets (folders for tables), all in the US location"
# Location can't be changed after creation. US matches BigQuery's public datasets
# (e.g. NOAA weather), so they can be joined with ours. Empty datasets cost nothing.
# Split by who writes to them, so each service account can be given only the access it needs.
create_dataset() {
    local name=$1 description=$2
    if bq --headless show --dataset "$PROJECT:$name" > /dev/null 2>&1; then
        echo "   $name: already exists"
    else
        bq --headless mk --dataset --location=US --description="$description" "$PROJECT:$name" > /dev/null
        echo "   $name: created"
    fi
}
create_dataset raw      "Source data exactly as received from the APIs. Written by the extractor."
create_dataset ops      "Pipeline records, e.g. which alerts have been sent. Written by the alert sender."
create_dataset dbt_dev  "dbt models built during development."
create_dataset dbt_prod "dbt models built by the scheduled job. Read by alerts and the dashboard."

echo "== 5. Service accounts and their permissions"
# On Cloud Run, a job runs *as* its service account and Google supplies short-lived tokens,
# so no password or key file is ever stored.
PIPELINE_SA="pierhead-pipeline@$PROJECT.iam.gserviceaccount.com"
DASHBOARD_SA="pierhead-dashboard@$PROJECT.iam.gserviceaccount.com"

create_service_account() {
    local email=$1 display_name=$2 description=$3
    if gcloud iam service-accounts describe "$email" > /dev/null 2>&1; then
        echo "   ${email%%@*}: already exists"
    else
        gcloud iam service-accounts create "${email%%@*}" \
            --display-name="$display_name" --description="$description" > /dev/null
        echo "   ${email%%@*}: created"
    fi
}
create_service_account "$PIPELINE_SA" "Pierhead pipeline" \
    "Runs the hourly job: extract, dbt build, send alerts."
create_service_account "$DASHBOARD_SA" "Pierhead dashboard" \
    "Streamlit dashboard. Read-only on dbt_prod."

# Project level: BigQuery Job User lets an account *run* queries and load jobs.
# Which tables it can touch is granted separately, per dataset, below.
for sa in "$PIPELINE_SA" "$DASHBOARD_SA"; do
    gcloud projects add-iam-policy-binding "$PROJECT" --condition=None \
        --member="serviceAccount:$sa" --role=roles/bigquery.jobUser > /dev/null
done
echo "   both: can run BigQuery jobs"

# Dataset level, using BigQuery's GRANT statement. Granting a role that's already held
# changes nothing, so this is safe to re-run. GRANT statements read no data and cost nothing.
grant() {
    local role=$1 dataset=$2 sa=$3
    bq --headless query --location=US --use_legacy_sql=false --quiet \
        "GRANT \`roles/bigquery.$role\` ON SCHEMA \`$PROJECT.$dataset\` TO \"serviceAccount:$sa\"" > /dev/null
    echo "   ${sa%%@*}: $role on $dataset"
}
grant dataEditor raw      "$PIPELINE_SA"
grant dataEditor ops      "$PIPELINE_SA"
grant dataEditor dbt_prod "$PIPELINE_SA"
grant dataViewer dbt_prod "$DASHBOARD_SA"

echo
echo "Done. Check: Billing > Budgets & alerts, IAM & Admin > Quotas (search QueryUsagePerDay),"
echo "and BigQuery > Explorer for the datasets."
