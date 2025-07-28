#!/bin/bash
# Development script with auto-reload

echo "Starting development servers with auto-reload..."

# Function to run servers with colored output
run_api() {
    echo -e "\n🔵 API Server (port 8100):"
    uv run uvicorn api:app --reload --host 0.0.0.0 --port 8100 2>&1 | sed 's/^/[API] /'
}

run_app() {
    echo -e "\n🟢 App Server (port 8101):"
    uv run uvicorn app:app --reload --host 0.0.0.0 --port 8101 2>&1 | sed 's/^/[APP] /'
}

# Start servers in background with output
run_api &
API_PID=$!

run_app &
APP_PID=$!

echo ""
echo "✅ Servers started with auto-reload!"
echo "📍 API: http://localhost:8100"
echo "📍 Web: http://localhost:8101"
echo ""
echo "Press Ctrl+C to stop all servers"

# Wait for Ctrl+C
trap "kill $API_PID $APP_PID 2>/dev/null" INT
wait