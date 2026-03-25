# Hosting the SEO Report Web App (public URL + password)

You can put the password-protected “Run report” site on the internet so anyone with the URL and password can trigger the report. Below are three practical options.

For **Heroku** (same env-var style as Railway) and **Slack slash commands**, see **[HEROKU.md](HEROKU.md)**.

---

## Option 1: Google Cloud Run (recommended if you use Google Cloud)

Cloud Run gives you a **public HTTPS URL** (e.g. `https://seo-report-xxxxx.run.app`). You already use Google Cloud for Sheets/GA4, so secrets and credentials fit in the same place.

### Steps

**1. Install [Google Cloud CLI](https://cloud.google.com/sdk/docs/install)** and log in:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
```

**2. Build and push the web app image**

From the `seo-report-automation` folder:

```bash
# Build the image that runs the Flask app (see Dockerfile.web in the project)
docker build -f Dockerfile.web -t gcr.io/YOUR_PROJECT_ID/seo-report-web .
docker push gcr.io/YOUR_PROJECT_ID/seo-report-web
```

Or use Cloud Build (no local Docker needed):

```bash
gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/seo-report-web -f Dockerfile.web .
```

**3. Create secrets for the web app**

- **Report password** (for your users to log in):

  ```bash
  echo -n "YOUR_CHOSEN_PASSWORD" | gcloud secrets create report-password --data-file=-
  ```

- **Flask secret** (for session cookies; use a long random string):

  ```bash
  openssl rand -hex 24
  # then:
  echo -n "PASTE_THE_HEX_HERE" | gcloud secrets create flask-secret-key --data-file=-
  ```

- **Moz token** (if not already created):

  ```bash
  echo -n "YOUR_MOZ_API_TOKEN" | gcloud secrets create moz-api-token --data-file=-
  ```

**4. Deploy to Cloud Run**

- In **Cloud Console**: **Cloud Run** → **Create Service**.
- **Container image:** `gcr.io/YOUR_PROJECT_ID/seo-report-web`.
- **Authentication:** choose **Allow unauthenticated invocations** so people can open the URL (they still need the password to log in).
- **Service account:** use the same one that has access to the Google Sheet and GA4 (and Secret Manager). If you created `seo-report-runner`, use that.
- **Secrets (Environment variables):**
  - `REPORT_PASSWORD` → reference secret `report-password`, latest version.
  - `FLASK_SECRET_KEY` → reference secret `flask-secret-key`, latest version.
  - `MOZ_API_TOKEN` → reference secret `moz-api-token`, latest version.
- **Variables:**  
  - `PORT=8080` (Cloud Run sets this; Flask will use it if you run with `PORT` from env).
- Under **Container**, set **Port** to **8080**.

Grant the Cloud Run service account **Secret Manager Secret Accessor** on `report-password`, `flask-secret-key`, and `moz-api-token`.

**5. Get the URL**

After deployment, Cloud Run shows the service URL, e.g. `https://seo-report-xxxxx-uc.a.run.app`. Share that URL and the report password with whoever should be able to run the report.

**Notes**

- The app runs `python main.py` when the user clicks “Run report now”; the same service account is used for Sheets and GA4 (no key file in the container).
- For a custom domain, use Cloud Run’s “Manage custom domains” and point your domain to the service.

---

## Option 2: Railway

[Railway](https://railway.app) gives you a URL like `https://your-app.up.railway.app` with minimal config.

1. Sign up at [railway.app](https://railway.app) and create a **New project**.
2. **Add a service** → **Deploy from GitHub** (connect your repo) or **Empty service** and deploy with the Railway CLI.
3. In the service **Variables** tab, set:
   - `REPORT_PASSWORD` = your login password
   - `FLASK_SECRET_KEY` = a long random string (e.g. from `openssl rand -hex 24`)
   - `MOZ_API_TOKEN` = your Moz token
   - `GOOGLE_APPLICATION_CREDENTIALS` = **contents** of your service account JSON (Railway often expects the JSON string in a variable; see [Railway docs](https://docs.railway.app/develop/variables)). Alternatively, put the JSON in a file and mount it if Railway supports it.
4. Set **Root directory** to the folder that contains `app.py`, `main.py`, `config.yaml`, etc. (e.g. `seo-report-automation` if the repo root is higher).
5. **Settings** → **Deploy**:
   - **Build command:** `pip install -r requirements.txt` (or leave default if it detects Python).
   - **Start command:** `gunicorn -w 1 -b 0.0.0.0:$PORT app:app` (and set `PORT` if Railway doesn’t set it).

Railway will assign a public URL. Share that URL and the report password.

**Important:** The service account key must be available to the app. If Railway doesn’t support file mounts, you can set an env var to the **entire JSON string** and in code write it to a temp file and set `GOOGLE_APPLICATION_CREDENTIALS` to that path before running the report.

---

## Option 3: Render

[Render](https://render.com) is similar: you get a URL like `https://your-app.onrender.com`.

1. Sign up at [render.com](https://render.com). **New** → **Web Service**.
2. Connect your repo and select the repo (and branch).
3. **Root directory:** set to the folder that contains `app.py`, `main.py`, `config.yaml` (e.g. `seo-report-automation`).
4. **Build command:** `pip install -r requirements.txt`
5. **Start command:** `gunicorn -w 1 -b 0.0.0.0:$PORT app:app`
6. **Environment variables:** add `REPORT_PASSWORD`, `FLASK_SECRET_KEY`, `MOZ_API_TOKEN`, and your Google credentials (same as Railway: either a path to a secret file or the JSON as a variable if you adapt the app to write it to a temp file).
7. Deploy. Render will show the public URL.

Share that URL and the report password.

---

## Security summary

- **HTTPS:** Cloud Run, Railway, and Render all serve over HTTPS so the password is not sent in the clear.
- **Password:** Only people who know `REPORT_PASSWORD` can log in and run the report.
- **Secrets:** Keep `REPORT_PASSWORD`, `FLASK_SECRET_KEY`, and API keys in the platform’s secrets/env (or Secret Manager on GCP), not in code or in the repo.

---

## Making the app use `PORT` and gunicorn

For Cloud Run, Railway, and Render, the host sets the **PORT** environment variable. The app should listen on that port. The project includes a **Dockerfile.web** that runs the app with gunicorn and uses `PORT`; the **app.py** in the repo can be updated to use `os.environ.get("PORT", 5000)` when running the server so it works both locally and on these hosts.
