# agenda-svc

FastAPI service for organizers to build and manage official conference agenda items:

- organization events: breakfast, lunch, dinner, coffee breaks, networking, check-in
- speeches
- workshops
- company request overview: companies that requested to join the event, with related stand, speech and workshop requests
- schedule suggestions and manual scheduling for the official agenda

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# If stand registrations live in stand-svc MongoDB, set STAND_MONGODB_URL in .env.
# If AI suggestions are needed, set GEMINI_API_KEY in .env.
docker compose up -d
uvicorn app.main:app --reload
```

Open API docs at `http://127.0.0.1:8000/docs`.

## API

Company request overview:

- `GET /api/organizer/company-requests`
- `GET /api/organizer/company-requests?search=acme`
- `GET /api/organizer/company-requests?status=pending`

The overview reads `stands` from the local agenda database by default. If stand requests live in `stand-svc`, configure `STAND_MONGODB_URL` and `STAND_DATABASE_NAME` in `.env`.

Scheduling:

- `GET /api/organizer/schedule/items`
- `POST /api/organizer/schedule/suggestions`
- `POST /api/organizer/schedule/apply`

Scheduling rules:

- organization events are mandatory and are treated as fixed agenda blocks
- accepted company stands are included from `stands`
- approved speeches and workshops are included from agenda collections
- Gemini is used when `GEMINI_API_KEY` is configured and `use_ai=true`
- if Gemini is unavailable, the API returns a deterministic fallback suggestion
- organizers can accept the suggestion or send their own assignments through `/api/organizer/schedule/apply`

Suggestion request example:

```json
{
  "event_window": {
    "starts_at": "2026-07-01T08:00:00Z",
    "ends_at": "2026-07-01T18:00:00Z"
  },
  "rooms": ["Main hall", "Room A", "Room B"],
  "use_ai": true,
  "constraints": "Keep workshops in Room A or Room B when possible."
}
```

Manual apply example:

```json
{
  "assignments": [
    {
      "item_type": "speech",
      "id": "64f000000000000000000001",
      "starts_at": "2026-07-01T10:00:00Z",
      "ends_at": "2026-07-01T10:45:00Z",
      "location": "Main hall"
    }
  ]
}
```

Organization events:

- `POST /api/organizer/organization-events`
- `GET /api/organizer/organization-events`
- `GET /api/organizer/organization-events/{id}`
- `PUT /api/organizer/organization-events/{id}`
- `DELETE /api/organizer/organization-events/{id}`

Speeches:

- `POST /api/organizer/speeches`
- `GET /api/organizer/speeches`
- `GET /api/organizer/speeches/{id}`
- `PUT /api/organizer/speeches/{id}`
- `DELETE /api/organizer/speeches/{id}`

Workshops:

- `POST /api/organizer/workshops`
- `GET /api/organizer/workshops`
- `GET /api/organizer/workshops/{id}`
- `PUT /api/organizer/workshops/{id}`
- `DELETE /api/organizer/workshops/{id}`
