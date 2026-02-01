# Vapor API Quick Reference

## Base URL
```
http://localhost:8000
```

## Endpoints

### 1. Health Check
```bash
GET /health
```

**Response:**
```json
{
  "status": "healthy",
  "checks": {
    "browserbase_api_key": true,
    "browserbase_project_id": true,
    "openai_api_key": true,
    "weave_initialized": true
  }
}
```

### 2. Root
```bash
GET /
```

**Response:**
```json
{
  "status": "healthy",
  "service": "Vapor API",
  "version": "0.1.0"
}
```

### 3. Distill (Main Endpoint)
```bash
POST /distill
Content-Type: application/json

{
  "url": "https://example.com",
  "goal": "Find and click the login button"
}
```

**Response:**
```json
{
  "session_id": "bc8b2958-cd71-4515-a284-97399754f5b4",
  "status": "started",
  "message": "Browserbase session created. Apprentice agent started in background."
}
```

## cURL Examples

### Health Check
```bash
curl http://localhost:8000/health
```

### Start Distillation
```bash
curl -X POST http://localhost:8000/distill \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://example.com",
    "goal": "Click the More Information link"
  }'
```

## Python Examples

### Using requests library
```python
import requests

# Health check
response = requests.get("http://localhost:8000/health")
print(response.json())

# Start distillation
response = requests.post(
    "http://localhost:8000/distill",
    json={
        "url": "https://example.com",
        "goal": "Fill out the contact form"
    }
)
data = response.json()
print(f"Session ID: {data['session_id']}")
```

## JavaScript/TypeScript Examples

### Using fetch
```javascript
// Health check
const health = await fetch('http://localhost:8000/health');
const healthData = await health.json();
console.log(healthData);

// Start distillation
const response = await fetch('http://localhost:8000/distill', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    url: 'https://example.com',
    goal: 'Navigate to the pricing page'
  })
});
const data = await response.json();
console.log('Session ID:', data.session_id);
```

## Session ID Usage

The `session_id` returned from `/distill` can be used to:

1. **View live browser session** in Browserbase dashboard
2. **Track execution** in Weave traces
3. **Connect frontend iFrame** to display live automation

### Example iFrame Integration
```html
<iframe
  src="https://browserbase.com/sessions/{session_id}/live"
  width="100%"
  height="600px"
></iframe>
```

## Error Handling

### Rate Limit Error (429)
```json
{
  "session_id": "",
  "status": "error",
  "message": "You've exceeded your max concurrent sessions limit"
}
```

**Solution:** Wait for existing session to complete or upgrade Browserbase plan.

### Invalid Request (422)
```json
{
  "detail": [
    {
      "loc": ["body", "url"],
      "msg": "invalid or missing URL scheme",
      "type": "value_error"
    }
  ]
}
```

**Solution:** Ensure `url` is a valid URL with scheme (http:// or https://).

## Interactive Documentation

FastAPI provides automatic interactive API documentation:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

These interfaces allow you to:
- Test endpoints directly in the browser
- See request/response schemas
- View all available endpoints
