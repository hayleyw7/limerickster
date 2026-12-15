---
title: Limerickster
emoji: ⌨️
colorFrom: purple
colorTo: pink
sdk: docker
app_port: 7860
pinned: false
short_description: Feed the machine a few quirks. Out pops a limerick.
thumbnail: https://bunhouselabs-limerickster.hf.space/static/og-image.jpg?v=verse-mark-2
---

# Limerickster

Turn a few details about someone into a custom **five-line limerick**—AABBA rhyme, playful and personal.

**Try it:** https://bunhouselabs-limerickster.hf.space/

**Privacy:** [Limerickster privacy policy](https://bunhouselabs.com/limerickster/privacy/).

## How to use it

1. Enter a **name** and **location**. Pick pronouns or choose **Don't use any**.
2. Choose a **tone**. **Whimsical** is selected by default.
3. Fill in **three hobbies**, then expand **Add extra flavor** if you want to add more details.
4. Generate your limerick. Use the copy button to copy the title and all five lines.
5. The form stays filled in this browser when you refresh. You can reset the form or clear the poem separately.

## Tech stack

| Layer | What |
| --- | --- |
| **Language** | Python 3.11 (Docker / Hugging Face Space); local dev may use 3.8+ |
| **Web** | [Flask](https://flask.palletsprojects.com/) — server-rendered UI and a JSON API |
| **Production server** | [Gunicorn](https://gunicorn.org/) |
| **Frontend** | Vanilla HTML, CSS, and JavaScript (Jinja templates, no React/Vue) |
| **AI** | [Groq](https://groq.com/) — OpenAI-compatible API; default model **Llama 3.3 70B** (`llama-3.3-70b-versatile`) |
| **AI client** | [OpenAI Python SDK](https://github.com/openai/openai-python) pointed at Groq’s base URL |
| **Rate limiting** | [Flask-Limiter](https://flask-limiter.readthedocs.io/) (in-memory store) |
| **Config** | Environment variables via [python-dotenv](https://github.com/theskumar/python-dotenv) (`.env`) |
| **Hosting** | [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces) — Docker SDK, port 7860 |

Generation is prompt-driven: the model returns structured JSON (limerick plus optional kit fields like rhyme bank and writing tips). The app checks for five lines, checks syllable counts, and rejects repeated ending words or repeated mentions of the location. If retries cannot fix the meter, it returns the best otherwise valid five-line draft. The prompt specifies the selected tone and AABBA rhyme scheme.

## Run locally

1. Clone the repo and create a virtualenv (optional but recommended).
2. Install dependencies: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and set a free **Groq** API key from [console.groq.com](https://console.groq.com/keys).
4. Start the dev server: `python app.py` (defaults to `http://127.0.0.1:8080`).

Optional env vars: `GROQ_MODEL`, `PORT`, `SITE_URL`, `RATE_LIMIT_GENERATE`, `RATE_LIMIT_DEFAULT`.

## Deploy

The live app runs as a **Docker Space** on Hugging Face. `scripts/deploy-all.sh` pushes code and syncs secrets (HF token + `GROQ_API_KEY`). See `Dockerfile` and `scripts/push-to-hf-space.sh` for the container build.

## License

Licensed under the [GNU General Public License v3.0](https://www.gnu.org/licenses/gpl-3.0.html) (GPL-3.0).

## Private rate-limit emails

On the Hugging Face Space, add a sending-only Resend key as a server-side secret
named `GROQ_ALERT_RESEND_API_KEY`, and set `GROQ_ALERT_TO` to the owner's email.
For a verified sender, set `GROQ_ALERT_FROM`. The default `onboarding@resend.dev`
is suitable for testing delivery to the Resend account owner. Never commit the key
or put the recipient in browser-side settings. Without a configured key, no email
is sent.

Each generation that reports Groq's rate limit enqueues one email containing only
the event type and UTC time. No form answers, IP addresses, or provider error bodies
are included. The app's own per-IP limit does not trigger email. Delivery is best
effort and subject to provider quotas, service availability, and process restarts;
each event is also recorded in server logs.
