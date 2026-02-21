# WhatsApp Lead Capture & Nurturing API

Simple API to capture leads from WhatsApp, store them, and view analytics. Uses FastAPI, SQLite, and the WhatsApp Cloud API.

## What it does

- **Leads**: Create, list, get, update leads (name, phone, source, status).
- **Messages**: Log inbound/outbound messages per lead.
- **Webhook**: WhatsApp Cloud API webhook (verify + receive messages, optional auto-reply).
- **Analytics**: `GET /analytics/summary` — counts by status and source.
- **Dashboard**: `GET /dashboard` — simple HTML page with summary and leads table.

## Run locally

1. **Clone or open the project**, then:

```powershell
cd whatsapp_api_demo
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. **Optional — WhatsApp**: Copy `.env.example` to `.env` and set your Meta tokens (see below).

3. **Start the server**:

```powershell
uvicorn app:app --reload
```

- API docs: http://127.0.0.1:8000/docs  
- Dashboard: http://127.0.0.1:8000/dashboard  

## Environment variables (optional)

| Variable | Description |
|----------|-------------|
| `WHATSAPP_VERIFY_TOKEN` | String you choose; same value in Meta webhook config. |
| `WHATSAPP_ACCESS_TOKEN` | Meta WhatsApp Cloud API access token. |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta phone number ID for sending messages. |
| `DATABASE_URL` | Default: `sqlite:///./leads.db`. Override for Postgres if you add it later. |

Without these, the API and dashboard still work; only the real WhatsApp webhook and sending messages need them.

## Deploying the API

- **Host**: Any platform that runs Python (Railway, Render, Fly.io, Heroku, etc.).
- **Start command**: `uvicorn app:app --host 0.0.0.0 --port $PORT` (use the port your host gives, often `PORT`).
- **Database**: By default the app uses SQLite (`./leads.db`). On ephemeral filesystems (e.g. Railway free tier), the DB can reset on redeploy; for production, set `DATABASE_URL` to a persistent Postgres URL and add `psycopg2-binary` (or `asyncpg`) if you switch the app to Postgres.
- **Webhook URL**: Set your Meta webhook to `https://your-domain.com/webhooks/whatsapp`. Use the same `WHATSAPP_VERIFY_TOKEN` in the dashboard.
- **Secrets**: Set `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, and `WHATSAPP_VERIFY_TOKEN` in your host’s environment (do not commit `.env`).

## Main endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Health + total leads. |
| GET | `/docs` | Swagger UI. |
| GET | `/dashboard` | HTML dashboard. |
| GET | `/analytics/summary` | Lead counts by status and source. |
| GET/POST/PATCH | `/leads`, `/leads/{id}` | CRUD leads. |
| GET/POST | `/leads/{id}/messages` | List or add messages. |
| GET/POST | `/webhooks/whatsapp` | Meta webhook (verify + receive). |

## License

Use as you like.
