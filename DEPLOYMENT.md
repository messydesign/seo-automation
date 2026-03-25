# Deployment: Google Cloud (Cloud Run + Scheduler)

This outline lets you run the SEO report automation on a schedule (e.g. monthly) without touching your computer.

## Overview

1. **Cloud Run Job** (or Cloud Function) runs `main.py` in a container.  
2. **Cloud Scheduler** triggers the job monthly (e.g. 1st of the month at 6:00 AM).  
3. **Secret Manager** holds your Moz API token; the job reads it at runtime.  
4. The **same service account** used for Cloud Run is given access to the Google Sheet and GA4 so no extra key file is needed in production.

## Prerequisites

- Google Cloud project with billing enabled.  
- **APIs enabled:** Cloud Run, Cloud Scheduler, Secret Manager, Google Sheets API, Google Analytics Data API.  
- Service account that will run the job: it needs:
  - Permission to read the Moz secret from Secret Manager.  
  - The Google Sheet shared with this service account (Editor).  
  - GA4 property access (add the service account as a user with Viewer).

## Step 1: Store Moz token in Secret Manager

```bash
# Create secret with your Moz API token
echo -n "YOUR_MOZ_API_TOKEN" | gcloud secrets create moz-api-token --data-file=-
```

Or in the Cloud Console: Secret Manager → Create Secret → name `moz-api-token`, value = your Moz API token.

## Step 2: Package the app

From the project root (e.g. `seo-report-automation/`):

- Ensure `requirements.txt` and `config.yaml` are in the same directory as `main.py`, `pull_moz.py`, `pull_ga4.py`, `write_sheet.py`.  
- For **Cloud Run**, you need a **Dockerfile** so the job runs in a container. Example:

**Dockerfile** (in project root):

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Config can be mounted or baked in; for scheduled job, bake in or use env
CMD ["python", "main.py"]
```

- Build and push to Artifact Registry (or Container Registry):

```bash
# Set your project and region
export PROJECT_ID=your-gcp-project
export REGION=us-central1
gcloud builds submit --tag gcr.io/$PROJECT_ID/seo-report-automation
```

## Step 3: Create a service account for the job

```bash
gcloud iam service-accounts create seo-report-runner \
  --display-name="SEO Report Automation"
```

Grant it:

- **Secret Manager Secret Accessor** on the secret `moz-api-token`.  
- (Optional) **Cloud Run Invoker** if you trigger via HTTP; for Cloud Scheduler → Cloud Run Job, the default compute SA is often used.

For Cloud Run **Job**, the job runs as a service account. Assign that SA (e.g. `seo-report-runner`) access to the secret and to the Sheet/GA4 as above.

## Step 4: Create the Cloud Run job

Create a **Cloud Run job** (not a service) so Scheduler can run it on a schedule:

1. In Cloud Console: Cloud Run → **Jobs** → **Create Job**.  
2. **Container image:** `gcr.io/YOUR_PROJECT_ID/seo-report-automation`.  
3. **Job configuration:**
   - **Service account:** `seo-report-runner@YOUR_PROJECT_ID.iam.gserviceaccount.com`.  
   - **Environment variables:**
     - `MOZ_API_TOKEN`: use **Reference a secret** → Secret Manager → `moz-api-token`, version `latest`.  
     - `GOOGLE_APPLICATION_CREDENTIALS`: leave unset (Cloud Run uses the job’s service account as default credentials for Sheets and GA4).  
   - **Secrets:** If your runtime doesn’t support “reference secret as env” directly, mount the secret as a file and set `MOZ_API_TOKEN` from that file in an entrypoint script, or use a small wrapper that reads the secret and then runs `python main.py`.

4. **Config in the image:** Either:
   - Bake `config.yaml` into the image (with your spreadsheet ID, tab names, GA4 property IDs), or  
   - Mount `config.yaml` from Cloud Storage or a Secret (more advanced).  
   For simplicity, build `config.yaml` into the image with production values.

5. Create the job.

## Step 5: Schedule the job with Cloud Scheduler

1. Cloud Scheduler → **Create Job**.  
2. **Frequency:** e.g. `0 6 1 * *` (6:00 AM on the 1st of every month; adjust timezone in the scheduler).  
3. **Target type:** **Cloud Run job**.  
4. **Job:** Select the Cloud Run job you created.  
5. **Body:** Leave empty.  
6. Create the schedule.

## Step 6: Grant Scheduler permission to run the job

The Cloud Scheduler service account needs permission to execute the Cloud Run job:

```bash
# Get the scheduler SA (e.g. project-number@cloudscheduler.iam.gserviceaccount.com)
# Grant it Cloud Run Job Runner or the role that allows invoking the job
gcloud run jobs add-iam-policy-binding SEO_REPORT_JOB_NAME \
  --region=REGION \
  --member="serviceAccount:PROJECT_NUMBER@cloudscheduler.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
```

Replace `SEO_REPORT_JOB_NAME`, `REGION`, and `PROJECT_NUMBER` with your values.

## Verification

- Run the Cloud Run job **once manually** from the console (Cloud Run → Jobs → Execute).  
- Check the Sheet for new Moz and GA4 data.  
- Confirm the report date and date range (e.g. last month) match expectations.  
- After that, the monthly schedule will keep the Sheet updated without manual steps.

## Optional: Cloud Function instead of Cloud Run job

You can also run `main.py` as a **Cloud Function** (2nd gen) triggered by Scheduler:

- Build the function with a `main` that calls your existing `main()` and deploy with the same dependencies.  
- Scheduler sends an HTTP request to the function URL on a cron.  
- Store the Moz token in Secret Manager and configure the function to use it (e.g. secret as env var in the function config).

The script itself does not need to change; only the deployment target (Run job vs Function) and how secrets are injected differ.
