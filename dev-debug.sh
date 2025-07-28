#!/bin/bash
# Debug development script with full logging

echo "Starting development servers with debug logging..."

# Kill any existing processes on our ports
lsof -ti:8100 | xargs kill -9 2>/dev/null
lsof -ti:8101 | xargs kill -9 2>/dev/null

# Start API server in one terminal-like view
echo -e "\n🔵 Starting API Server on port 8100..."
uv run uvicorn api:app --reload --host 0.0.0.0 --port 8100 --log-level info &
API_PID=$!

sleep 2

# Start App server
echo -e "\n🟢 Starting App Server on port 8101..."
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8101 --log-level info &
APP_PID=$!

echo -e "\n✅ Servers started!"
echo "📍 API: http://localhost:8100"
echo "📍 Web: http://localhost:8101"
echo -e "\nPress Ctrl+C to stop all servers\n"

# Function to cleanup on exit
cleanup() {
    echo -e "\n🛑 Stopping servers..."
    kill $API_PID $APP_PID 2>/dev/null
    exit 0
}

# Set trap for cleanup
trap cleanup INT TERM

# Wait and show all output
wait