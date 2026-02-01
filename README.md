# Vapor - Digital Apprenticeship Factory

A system that "compiles" expensive reasoning (gpt-4o) into cheap, specialized execution (fine-tuned gpt-4o-mini) via automated web-action distillation.

## 🎯 What is Vapor?

Vapor enables you to:
1. **Collect Training Data**: Run tasks with a student model (gpt-4o-mini) that learns from a teacher model (gpt-4o)
2. **Auto Fine-Tune**: Automatically trigger OpenAI fine-tuning when enough training pairs are collected
3. **Deploy Specialists**: Use fine-tuned specialist models that are 10x faster and 33x cheaper than gpt-4o

## 🏗️ Architecture

- **Frontend**: Next.js dashboard for real-time monitoring
- **Backend**: FastAPI with async web automation
- **Browser**: Browserbase + Stagehand for web interactions
- **Observability**: Weights & Biases Weave for tracing
- **Storage**: SQLite for training data, Redis for session cache

## 📚 Documentation

- **[VAPOR_SYSTEM_DESIGN.md](./VAPOR_SYSTEM_DESIGN.md)** - Complete system architecture and design
- **[SYSTEM_DIAGRAM.txt](./SYSTEM_DIAGRAM.txt)** - ASCII diagrams of system components
- **[agents.md](./agents.md)** - Agent specifications and workflows

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- OpenAI API key
- Browserbase API key
- Weights & Biases account (optional)
- Redis Cloud account (optional)

### Backend Setup

```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Start server
./start.sh
# or
python -m uvicorn main:app --reload
```

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

### Access

- **Frontend Dashboard**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

## 🎮 Usage

### 1. Run a Task (Operator Mode)

The Operator (gpt-4o-mini) attempts tasks and learns from failures:

```bash
curl -X POST http://localhost:8000/distill \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://www.amazon.com",
    "goal": "search for Sony headphones and look at the reviews",
    "model": "gpt-4o-mini"
  }'
```

### 2. Monitor Training

Watch the dashboard at http://localhost:3000 to see:
- Real-time task execution
- Student/Teacher interactions
- Golden Pairs being collected
- Fine-tuning progress

### 3. Trigger Fine-Tuning

When you have 20+ Golden Pairs, fine-tuning triggers automatically, or manually:

```bash
curl -X POST http://localhost:8000/trigger-fine-tune
```

### 4. Use Specialists

Once trained, specialists activate automatically for matching tasks:

```bash
curl -X POST http://localhost:8000/distill \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://www.google.com",
    "goal": "search for iPhone reviews",
    "model": "gpt-4o-mini",
    "use_specialist": true
  }'
```

## 🧪 Example Use Case

**Task**: Extract product reviews from e-commerce sites

**Training Phase** (20 examples):
- Student tries extracting reviews from Amazon
- Fails on review section detection
- Teacher analyzes and provides correction
- Student learns and retries successfully
- Golden Pair saved

**After Fine-Tuning**:
- Specialist activates for any "review" task
- Works across Amazon, Best Buy, Reddit, Google
- 6-8 seconds vs 60+ seconds (10x faster)
- $0.0003 vs $0.01 (33x cheaper)

## 📊 Performance

| Mode | Model | Speed | Cost | Use Case |
|------|-------|-------|------|----------|
| **Operator** | gpt-4o-mini | ~60s | $0.0016 | Training data collection |
| **Optimizer** | gpt-4o | ~15s | $0.01 | Proof of concept |
| **Specialist** | fine-tuned mini | ~8s | $0.0003 | Production |

## 🛠️ Tech Stack

**Backend:**
- FastAPI (async Python web framework)
- Stagehand (browser automation)
- Browserbase (remote browsers)
- OpenAI API (LLMs + fine-tuning)
- SQLite (training data)
- Redis (session cache)
- Weights & Biases Weave (observability)

**Frontend:**
- Next.js 14 (React framework)
- TypeScript
- Tailwind CSS
- Server-Sent Events (real-time updates)

## 📁 Project Structure

```
vapor/
├── backend/              # FastAPI backend
│   ├── engine/          # Core AI agents
│   ├── models/          # Data models
│   ├── db/              # Database layer
│   └── scripts/         # Utility scripts
├── frontend/            # Next.js dashboard
│   ├── app/            # Pages
│   ├── components/     # React components
│   └── hooks/          # Custom hooks
└── docs/               # Documentation
```

## 🔑 Environment Variables

### Backend (.env)

```bash
# Browserbase
BROWSERBASE_API_KEY=your_key
BROWSERBASE_PROJECT_ID=your_project_id

# OpenAI
OPENAI_API_KEY=your_key

# Weights & Biases (optional)
WANDB_API_KEY=your_key

# Redis Cloud (optional)
REDIS_HOST=your_host
REDIS_PORT=6379
REDIS_PASSWORD=your_password
```

## 🎯 Key Features

- **Self-Healing Loop**: Student fails → Teacher analyzes → Student retries with lesson
- **Task-Based Routing**: Automatically uses specialists for matching tasks
- **Real-Time Dashboard**: Live traces of student/teacher interactions
- **Auto Fine-Tuning**: Triggers at threshold (default: 20 pairs)
- **Cross-Session Learning**: Redis cache shares lessons across sessions
- **Cost Tracking**: ROI metrics comparing base vs specialist models

## 📖 Learn More

- [System Architecture](./VAPOR_SYSTEM_DESIGN.md) - Deep dive into system design
- [System Diagrams](./SYSTEM_DIAGRAM.txt) - Visual architecture reference
- [Agent Specifications](./agents.md) - Detailed agent workflows
- [API Reference](./backend/API_REFERENCE.md) - Complete API documentation

## 🤝 Contributing

This is a research project demonstrating automated model distillation via web interactions.

## 📄 License

MIT

## 🙏 Credits

Built with:
- [OpenAI](https://openai.com) - LLMs and fine-tuning
- [Browserbase](https://browserbase.com) - Remote browser infrastructure
- [Stagehand](https://github.com/browserbase/stagehand) - Browser automation
- [Weights & Biases](https://wandb.ai) - Experiment tracking
