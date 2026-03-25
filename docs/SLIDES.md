# Google Slides automation (client deck)

After each successful `main.py` run, the tool can **replace placeholder text** in a Google Slides presentation with the same metrics that feed the sheet (Moz + GA4 for DallasBuilders.com / .org).

## Setup

1. **Enable API:** In Google Cloud Console (same project as your service account), enable **Google Slides API**.
2. **Create or pick a deck** with literal placeholder strings in text boxes, for example: `{{REPORT_PERIOD}}`, `{{GA4_USERS_COM}}`.
3. **Share the deck** with your service account email (Editor), the same one used for Sheets.
4. **Presentation ID:** From the URL  
   `https://docs.google.com/presentation/d/THIS_PART_IS_THE_ID/edit`
5. **config.yaml:**

```yaml
slides:
  enabled: true
  presentation_id: "YOUR_PRESENTATION_ID"
  extra_placeholders:
    "{{CLIENT_NAME}}": "Dallas Builders Association"
```

Set `enabled: false` to skip Slides updates without removing the id.

### Heroku / cloud (env vars)

You can set the deck ID without changing `config.yaml`:

| Variable | Purpose |
|----------|---------|
| `SLIDES_PRESENTATION_ID` | Presentation ID from the Slides URL (overrides `slides.presentation_id` in config). |
| `SLIDES_ENABLED` | Set to `false` to skip Slides for that deployment. |

Example:

```bash
heroku config:set SLIDES_PRESENTATION_ID=1YourIdFromTheSlidesURL
```

## Built-in placeholders

| Placeholder | Source |
|-------------|--------|
| `{{REPORT_DATE}}` | Report end date (`YYYY-MM-DD`) |
| `{{REPORT_PERIOD}}` | e.g. `February 2026` |
| `{{MOZ_DA_COM}}`, `{{MOZ_DA_ORG}}` | Moz domain authority |
| `{{MOZ_PA_COM}}`, `{{MOZ_PA_ORG}}` | Moz page authority |
| `{{MOZ_LINKING_ROOTS_COM}}`, `{{MOZ_LINKING_ROOTS_ORG}}` | Linking root domains |
| `{{MOZ_SPAM_COM}}`, `{{MOZ_SPAM_ORG}}` | Spam score |
| `{{GA4_SESSIONS_COM}}`, `{{GA4_SESSIONS_ORG}}` | GA4 sessions (report range) |
| `{{GA4_USERS_COM}}`, `{{GA4_USERS_ORG}}` | Active users |
| `{{GA4_BOUNCE_COM}}`, `{{GA4_BOUNCE_ORG}}` | Bounce rate (0–1 style from GA) |
| `{{GA4_AVG_SESSION_SEC_COM}}`, `{{GA4_AVG_SESSION_SEC_ORG}}` | Avg session (seconds) |
| `{{GA4_CONVERSIONS_COM}}`, `{{GA4_CONVERSIONS_ORG}}` | Conversions |

`extra_placeholders` adds any other `{{TOKENS}}` you use in the deck.

## Behavior

- Replacements use Slides `replaceAllText` (case-sensitive match to the placeholder).
- The same deck is **updated in place** each run (duplicate the deck in Drive first if you need monthly copies).
- If Slides fails, the Sheet write has already completed; check logs for the error.

## PowerPoint (.pptx)

This project targets **Google Slides**. For PowerPoint, options are `python-pptx` or Office scripts—different toolchain; say if you want that path later.
