# Pipe Cash - Personal Finance Voice Assistant

A personal finance assistant that uses Claude Code SDK to analyze your banking data and answer questions about your finances. Built with FastAPI, FastHTML, and prepared for future voice integration with PipeCat and OpenAI Realtime API.

## Phase 1 Features (Current)

- ✅ User authentication (email/password)
- ✅ Teller.io bank account integration
- ✅ Natural language finance queries
- ✅ Claude Code SDK for intelligent analysis
- ✅ Simple FastHTML web interface

## Setup

1. **Install uv and create virtual environment:**
```bash
# Install uv if you haven't already
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install dependencies
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -e .
```

2. **Copy `.env.example` to `.env` and fill in your API keys:**
```bash
cp .env.example .env
```

Required keys:
- `ANTHROPIC_API_KEY` - For Claude Code SDK
- `TELLER_API_KEY` - For banking data access
- `TELLER_APPLICATION_ID` - From Teller dashboard
- `SECRET_KEY` - Generate with: `openssl rand -hex 32`

3. **Run the applications:**

Using the development script:
```bash
uv run python run_dev.py
```

Or run servers separately:

Terminal 1 - API Server:
```bash
uv run python api.py
```

Terminal 2 - Web Interface:
```bash
uv run python app.py
```

4. **Access the app:**
- Web UI: http://localhost:8101
- API: http://localhost:8100

## Architecture

```
User Query → FastHTML UI → FastAPI → Claude Code SDK Agent → Teller.io API
                                          ↓
                                    Python Analysis
                                          ↓
                                    Response to User
```

## Next Phases

**Phase 2: Voice Integration**
- Add PipeCat for audio pipeline management
- Integrate OpenAI Realtime API for voice conversations
- WebSocket endpoint for real-time audio streaming

**Phase 3: MCP Tool**
- Create Model Context Protocol tool for finance queries
- Enable multi-tool agent capabilities

## Teller Integration

1. Sign up for a Teller account at https://teller.io
2. Get your Application ID from the dashboard
3. Update the `TELLER_APPLICATION_ID` in `.env`
4. Use ngrok for local development to handle callbacks

### Setting up Teller Certificates

Teller requires client certificates for API authentication:

1. Log into your Teller Dashboard
2. Navigate to the Certificates section
3. Generate and download your certificate and private key
4. Save them as:
   - `teller-cert.pem` (certificate)
   - `teller-key.pem` (private key)
5. Ensure the paths in `.env` match your file locations

**Important**: Keep your private key secure and never commit it to version control!

## Development Notes

Following "grug brained developer" principles:
- Start simple, complexity emerges naturally
- Working demo over perfect architecture
- Each component does one thing well
- Easy to understand and modify

## Development

```bash
# Install development dependencies
uv pip install -e ".[dev]"

# Run tests
uv run pytest

# Format/lint code
uv run ruff check .
uv run ruff format .
```

## Testing

```bash
# Run tests
uv run pytest

# Test API endpoints
curl -X POST "http://localhost:8100/register" \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"testpass123"}'
```