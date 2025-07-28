# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Pipe Cash is a personal finance voice assistant that combines:
- **Claude Code SDK** for intelligent financial analysis
- **Teller.io** for secure bank account data access
- **FastAPI** backend with **FastHTML** frontend
- Prepared for future **PipeCat** and **OpenAI Realtime API** voice integration

The project follows "grug brained developer" principles: start simple, let complexity emerge naturally.

## Development Commands

```bash
# Setup (one-time)
./setup.sh

# Run both servers
uv run python run_dev.py

# Run servers separately
uv run python api.py  # API on :8100
uv run python app.py  # Web UI on :8101

# Run tests
uv run pytest
uv run pytest -v -s  # verbose with print output
uv run pytest tests/test_auth.py::test_login  # single test

# Code quality
uv run ruff check .
uv run ruff format .
uv run ruff check --fix .  # auto-fix issues

# Database operations
uv run alembic init alembic  # initialize migrations
uv run alembic revision --autogenerate -m "message"  # create migration
uv run alembic upgrade head  # apply migrations
```

## Architecture & Key Components

### Core Flow
```
User Query → FastHTML UI → FastAPI → Claude Code SDK Agent → Teller.io API
                                          ↓
                                    Python Analysis
                                          ↓
                                    Response to User
```

### Key Files and Their Relationships

1. **API Layer** (`api.py`)
   - Main FastAPI application
   - Endpoints: `/register`, `/token`, `/query`, `/teller/enrollment-url`
   - Depends on all other modules
   - The `/query` endpoint is the heart of the finance analysis

2. **Claude Integration** (`claude_agent.py`)
   - `FinanceAgent` class orchestrates the AI analysis
   - Fetches data from Teller, formats prompt, calls Claude Code SDK
   - Returns structured responses ready for voice output

3. **Banking Integration** (`teller_client.py`)
   - `TellerClient` wraps all Teller.io API calls
   - Handles account fetching, balances, transactions
   - Converts cents to dollars, aggregates spending data

4. **Authentication** (`auth.py`)
   - JWT-based auth with bcrypt password hashing
   - `get_current_user` dependency protects endpoints
   - Tokens expire after 7 days

5. **Frontend** (`app.py`)
   - FastHTML with HTMX for interactivity
   - Simple session management in memory
   - Routes: `/`, `/register`, `/login`, `/ask`, `/connect-bank`

### Database Schema

SQLAlchemy models in `models.py`:
- `User` table stores email, hashed password, and encrypted Teller tokens
- Pydantic models handle API request/response validation

### Environment Variables

Required in `.env`:
- `ANTHROPIC_API_KEY` - Powers the Claude Code SDK agent
- `TELLER_API_KEY` & `TELLER_APPLICATION_ID` - Banking data access
- `SECRET_KEY` - JWT signing (generate with `openssl rand -hex 32`)

## Development Patterns

### Adding New Finance Analysis Features

1. Modify the system prompt in `claude_agent.py`
2. Update the data passed to Claude in `process_query()`
3. Add new Teller API methods if needed in `teller_client.py`

### Testing API Endpoints

```bash
# Register user
curl -X POST "http://localhost:8100/register" \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"testpass123"}'

# Get auth token
curl -X POST "http://localhost:8100/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=test@example.com&password=testpass123"

# Query finances (replace TOKEN)
curl -X POST "http://localhost:8100/query" \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query":"What did I spend on food last month?"}'
```

### Future Voice Integration Points

The codebase is structured for easy voice addition:
- API responses are concise and voice-friendly
- All operations are async for real-time processing
- Stateless design supports WebSocket connections
- PipeCat and OpenAI packages already installed

When adding voice:
1. Create WebSocket endpoint in `api.py`
2. Add PipeCat pipeline for audio processing
3. Connect OpenAI Realtime API for speech-to-speech
4. Keep existing `/query` endpoint as fallback

## Common Issues & Solutions

### "Bank Connection Required" Error
User needs to connect Teller account first. The UI will show enrollment link.

### Teller Connect Local Development
- Works with localhost in sandbox mode
- May need to whitelist `localhost:8101` in Teller Dashboard
- Use sandbox test credentials (check Teller docs)
- If CORS issues, check allowed origins in Teller settings

### Claude Code SDK Import Error
Ensure `ANTHROPIC_API_KEY` is set in `.env` and valid.

### Database Connection Issues
SQLite database is created automatically. Delete `pipe_cash.db` to reset.

### CORS Errors
Frontend runs on :8101, API on :8100. CORS is configured for local development.