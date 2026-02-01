# Vapor Backend

Backend API for the Vapor Digital Apprenticeship Factory.

## Tech Stack

- **FastAPI**: Modern Python web framework
- **Browserbase**: Cloud browser infrastructure for web automation
- **Stagehand**: Web automation framework (v3)
- **Weave**: Weights & Biases observability and tracing
- **OpenAI**: LLM provider (o3-mini for Teacher, gpt-4o-mini for Student)

## Setup

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Configure Environment Variables

Copy the example environment file and fill in your API keys:

```bash
cp .env.example .env
```

Required API keys:

1. **BROWSERBASE_API_KEY**
   - Sign up at: https://www.browserbase.com/
   - Get your API key from the dashboard

2. **OPENAI_API_KEY**
   - Get from: https://platform.openai.com/api-keys
   - Ensure you have access to `gpt-4o-mini` and `o3-mini` models

3. **WANDB_API_KEY**
   - Sign up at: https://wandb.ai/
   - Get your API key from: https://wandb.ai/authorize

### 3. Run the Server

Development mode (with auto-reload):

```bash
python main.py
```

Or with uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## API Endpoints

### `POST /distill`

Start a distillation task.

**Request Body:**
```json
{
  "url": "https://example.com",
  "goal": "Click the login button and fill in the form"
}
```

**Response:**
```json
{
  "session_id": "browserbase-session-id",
  "status": "started",
  "message": "Browserbase session created. Apprentice agent started in background."
}
```

The `session_id` can be used to display a live iFrame of the browser session in the frontend.

### `GET /health`

Health check endpoint with environment validation.

**Response:**
```json
{
  "status": "healthy",
  "checks": {
    "browserbase_api_key": true,
    "openai_api_key": true,
    "weave_initialized": true
  }
}
```

## Architecture

### Weave Integration

All agent operations are wrapped with `@weave.op()` for automatic tracing and observability. The Weave project is initialized as `vapor-factory`.

### Background Task Flow

1. **Immediate Response**: `/distill` endpoint returns the Browserbase `session_id` immediately
2. **Background Processing**: Apprentice agent runs in a FastAPI background task
3. **Student Attempt**: gpt-4o-mini tries to complete the task
4. **Teacher Intervention**: On failure, o3-mini analyzes and provides the correct action
5. **Golden Pair Logging**: State + Action pairs are logged to Weave

## Next Steps

The current implementation provides the foundation. Next steps:

1. Implement the full Apprentice workflow in `run_apprentice_task()`
2. Integrate Stagehand for web automation
3. Add Student (gpt-4o-mini) execution logic
4. Add Teacher (o3-mini) intervention logic
5. Implement Golden Pair logging to Weave
6. Add auto-tuning trigger at 25 pairs

## Testing

Run the test suite to verify all endpoints are working:

```bash
python test_api.py
```

This will test:
- ✅ Root endpoint
- ✅ Health check with environment validation
- ✅ Distill endpoint with Browserbase session creation

## Development

The server runs with auto-reload enabled in development mode. Any changes to the code will automatically restart the server.

## Viewing Weave Traces

All API calls and agent operations are automatically traced in Weave. View your traces at:

```
https://wandb.ai/pumeshnagalakshmi1-california-state-university-dominguez/vapor-factory/weave
```

Each request will generate a trace URL that you can use to debug and analyze the execution.
