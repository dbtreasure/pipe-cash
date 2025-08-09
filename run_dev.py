#!/usr/bin/env python3
"""
Development runner for Pipe Cash
Starts both FastAPI and FastHTML servers
"""

import subprocess
import sys
import time
import os
from pathlib import Path

def check_env():
    env_file = Path(".env")
    if not env_file.exists():
        print("❌ .env file not found!")
        print("Please copy .env.example to .env and fill in your API keys")
        return False
    
    # Check for required keys
    required_keys = ["ANTHROPIC_API_KEY", "TELLER_API_KEY", "SECRET_KEY"]
    with open(env_file) as f:
        env_content = f.read()
        missing = [key for key in required_keys if f"{key}=" not in env_content]
    
    if missing:
        print(f"❌ Missing required environment variables: {', '.join(missing)}")
        return False
    
    return True

def check_venv():
    """Check if we're in a virtual environment"""
    if not hasattr(sys, 'base_prefix'):
        return False
    return sys.base_prefix != sys.prefix

def main():
    if not check_env():
        sys.exit(1)
    
    # Check if we're in a virtual environment
    if not check_venv():
        print("⚠️  Not in a virtual environment!")
        print("Run: uv venv && source .venv/bin/activate")
        print("Or run this script with: uv run python run_dev.py")
        sys.exit(1)
    
    print("🚀 Starting Pipe Cash development servers...")
    
    # Start API server with reload (output to terminal)
    # Add timeout-keep-alive to prevent timeouts during long Claude operations
    api_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api:app", "--reload", "--host", "0.0.0.0", "--port", "8100", "--timeout-keep-alive", "300"],
        text=True
    )
    
    # Give API time to start
    time.sleep(2)
    
    # Start FastHTML app with reload (output to terminal)
    app_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--reload", "--host", "0.0.0.0", "--port", "8101"],
        text=True
    )
    
    print("✅ Servers started!")
    print("📍 API: http://localhost:8100")
    print("📍 Web: http://localhost:8101")
    print("\nPress Ctrl+C to stop all servers")
    
    try:
        # Wait for Ctrl+C
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Shutting down servers...")
        api_process.terminate()
        app_process.terminate()
        
        # Wait for processes to end
        api_process.wait()
        app_process.wait()
        
        print("✅ Servers stopped")

if __name__ == "__main__":
    main()