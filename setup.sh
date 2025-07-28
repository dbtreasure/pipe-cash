#!/bin/bash

echo "🚀 Setting up Pipe Cash with uv..."

# Check if uv is installed
if ! command -v uv &> /dev/null; then
    echo "📦 Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.cargo/bin:$PATH"
fi

# Create virtual environment
echo "🐍 Creating virtual environment..."
uv venv

# Install dependencies
echo "📚 Installing dependencies..."
uv pip install -e .

# Check for .env file
if [ ! -f .env ]; then
    echo "📝 Creating .env file from template..."
    cp .env.example .env
    echo "⚠️  Please edit .env and add your API keys!"
fi

echo "✅ Setup complete!"
echo ""
echo "To activate the environment and run the app:"
echo "  source .venv/bin/activate"
echo "  uv run python run_dev.py"
echo ""
echo "Or run directly with:"
echo "  uv run python run_dev.py"