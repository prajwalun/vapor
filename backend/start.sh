#!/bin/bash
# Vapor Backend Start Script

echo "🚀 Starting Vapor Backend..."
echo ""

# Check if .env exists
if [ ! -f .env ]; then
    echo "⚠️  .env file not found!"
    echo "Please copy .env.example to .env and add your API keys:"
    echo "  cp .env.example .env"
    exit 1
fi

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python -m venv venv
fi

# Activate virtual environment
echo "🔌 Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies..."
pip install -q -r requirements.txt

# Start the server
echo ""
echo "✨ Starting Vapor API server on http://localhost:8000"
echo "📊 Weave dashboard: https://wandb.ai/your-username/vapor-factory/weave"
echo ""
python main.py
