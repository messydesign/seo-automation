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
| `{{OPENING_SUMMARY}}` | Opening slide: one paragraph (auto, AI, or manual — see below) |
| `{{RECOMMENDATION_1}}`, `{{RECOMMENDATION_2}}`, `{{RECOMMENDATION_3}}` | Closing slide: three bullets |

`extra_placeholders` adds any other `{{TOKENS}}` you use in the deck. Keys here **override** the same placeholders from the narrative step if both are set.

## Opening summary & recommendations (programmatic)

Each report run fills **`{{OPENING_SUMMARY}}`** and **`{{RECOMMENDATION_1}}` … `{{RECOMMENDATION_3}}`** before other extra placeholders.

**Narrative mode** (`slides.narrative_mode` or env `SLIDES_NARRATIVE_MODE`):

| Mode | Behavior |
|------|----------|
| `auto` (default) | Builds a paragraph + three recommendations from **Moz + GA4** numbers (no external API). |
| `ai` | Calls **OpenAI** (`OPENAI_API_KEY` on Heroku or `.env`). Model defaults to `gpt-4o-mini`; override with `OPENAI_MODEL` or `slides.ai.model` in config. If the key is missing or the API errors, falls back to `auto`. |
| `manual` | Uses `slides.opening_summary` and `slides.recommendations` (list of three strings) from **`config.yaml`**. Empty manual fields fall back to `auto`. |

Example **`config.yaml`**:

```yaml
slides:
  enabled: true
  presentation_id: "YOUR_ID"
  narrative_mode: ai   # auto | ai | manual
  opening_summary: ""   # only for manual
  recommendations: []   # only for manual: ["...", "...", "..."]
  ai:
    model: gpt-4o-mini
```

**Deck setup:** On your **opening** slide, put the literal token `{{OPENING_SUMMARY}}` inside one text box (it will be replaced with a full paragraph). On your **closing** slide, put `{{RECOMMENDATION_1}}`, `{{RECOMMENDATION_2}}`, and `{{RECOMMENDATION_3}}` in separate text boxes (or one box each).

**Heroku:** `heroku config:set OPENAI_API_KEY=sk-...` and optionally `heroku config:set SLIDES_NARRATIVE_MODE=ai`.

### Reference deck for tone & style (AI only)

Set **`slides.style_reference_presentation_id`** (or env **`SLIDES_STYLE_REFERENCE_PRESENTATION_ID`**) to another Google Slides presentation whose wording you want the model to **sound like** (consultative voice, sentence length, formality).

On each run with **`narrative_mode: ai`** and a valid **`OPENAI_API_KEY`**, the app uses the Slides API to **read the text** from that reference deck (up to ~8k characters by default) and passes it to the model as **style-only context**—not as facts for the current month. **Share that reference deck** with the same service account (**Viewer** is enough).

`narrative_mode: auto` does **not** use the reference deck (numeric heuristics only). To match your template’s tone, use **`ai`**.

Optional: **`SLIDES_STYLE_REFERENCE_MAX_CHARS`** (default `8000`) trims how much reference text is sent to the model.

## Embedded deck on the web app

If `slides.presentation_id` or **`SLIDES_PRESENTATION_ID`** is set, the password-protected dashboard (**Heroku app `/`**) shows an **iframe** of the same Google Slides deck. For anonymous viewers to see the embed, share the presentation with **Anyone with the link – Viewer** (or viewers must be signed into a Google account that has access).

### Cloud env vars (Heroku, etc.)

| Variable | Purpose |
|----------|---------|
| `SLIDES_PRESENTATION_ID` | Presentation ID (overrides `slides.presentation_id` in config). |
| `SLIDES_ENABLED` | `false` to skip Slides updates. |
| `SLIDES_NARRATIVE_MODE` | `auto`, `ai`, or `manual`. |
| `OPENAI_API_KEY` | For `ai` narrative mode. |
| `OPENAI_MODEL` | Optional (e.g. `gpt-4o-mini`). |
| `SLIDES_STYLE_REFERENCE_PRESENTATION_ID` | Optional: IDs a deck whose **text** guides AI tone (with `narrative_mode=ai`). |
| `SLIDES_STYLE_REFERENCE_MAX_CHARS` | Optional: cap on reference text (default `8000`). |

```bash
heroku config:set SLIDES_PRESENTATION_ID=1YourIdFromTheSlidesURL
heroku config:set SLIDES_NARRATIVE_MODE=ai OPENAI_API_KEY=sk-...
heroku config:set SLIDES_STYLE_REFERENCE_PRESENTATION_ID=1YourTemplateDeckId
```
</think>

Fixing accidental duplication in `docs/SLIDES.md` by reading and correcting it.

<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>
Read

## Behavior

- Replacements use Slides `replaceAllText` (case-sensitive match to the placeholder).
- The same deck is **updated in place** each run (duplicate the deck in Drive first if you need monthly copies).
- If Slides fails, the Sheet write has already completed; check logs for the error.

## PowerPoint (.pptx)

This project targets **Google Slides**. For PowerPoint, options are `python-pptx` or Office scripts—different toolchain; say if you want that path later.
