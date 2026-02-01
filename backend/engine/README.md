# Vapor Engine

The core engine for the Digital Apprenticeship Factory, implementing the **Evaluator-Optimizer** pattern.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                       Distillation Loop                          │
│                                                                   │
│   ┌────────────────┐              ┌────────────────┐             │
│   │   Apprentice   │   failure    │    Teacher     │             │
│   │   (Student)    │ ──────────▶  │   (Oracle)     │             │
│   │  gpt-4o-mini   │              │    o3-mini     │             │
│   └────────────────┘              └────────────────┘             │
│          │                               │                        │
│          │ ReAct Steps                   │ Reflection             │
│          ▼                               ▼                        │
│   ┌────────────────┐              ┌────────────────┐             │
│   │  Stagehand     │              │  Golden Pair   │             │
│   │  (Actions)     │              │  (Training)    │             │
│   └────────────────┘              └────────────────┘             │
│                                          │                        │
│                                          ▼                        │
│                                   ┌────────────────┐             │
│                                   │     Weave      │             │
│                                   │   (Logging)    │             │
│                                   └────────────────┘             │
└─────────────────────────────────────────────────────────────────┘
```

## Components

### 1. Apprentice (Student) - `apprentice.py`

The **Generator** in the Evaluator-Optimizer pattern.

**Model**: `gpt-4o-mini`

**Pattern**: ReAct (Reason + Act)

**Features**:
- Explicit reasoning before each action
- Stagehand integration for web automation
- Rich error context for Teacher analysis
- Execution trace for debugging

**Usage**:

```python
from engine.apprentice import Apprentice, ApprenticeConfig

# Initialize
apprentice = Apprentice(
    session_id="browserbase-session-id",
    config=ApprenticeConfig(
        model="gpt-4o-mini",
        max_steps=10,
        verbose=True,
    )
)

# Connect to browser
await apprentice.initialize()

try:
    # Execute task
    result = await apprentice.execute(
        goal="Click the login button",
        start_url="https://example.com"
    )
    
    if result.success:
        print(f"Completed in {len(result.steps)} steps")
        
except ApprenticeError as error:
    # Pass to Teacher for correction
    print(f"Failed: {error.error_message}")
    print(f"DOM: {error.dom_snapshot}")
    
finally:
    await apprentice.close()
```

**ReAct Output Format**:
```
Thought: I need to find the login button on the page. Looking at the available elements...
Action: click
Action Input: Click on the "Login" button in the header navigation
```

**ApprenticeError Contains**:
- `goal`: What was being attempted
- `last_reasoning`: The reasoning before failure
- `error_message`: What went wrong
- `dom_snapshot`: Current page elements
- `attempted_action`: The action that failed
- `reasoning_trace`: Full execution history

### 2. Teacher (Oracle) - `teacher.py`

The **Validator/Reflector** in the Evaluator-Optimizer pattern.

**Model**: `o3-mini` with `reasoning_effort: "high"`

**Features**:
- Deep analysis of Student failures
- Corrective instruction generation
- Golden Pair creation for fine-tuning
- Confidence scoring

**Usage**:

```python
from engine.teacher import Teacher, TeacherConfig

# Initialize
teacher = Teacher(
    config=TeacherConfig(
        model="o3-mini",
        reasoning_effort="high",  # low, medium, or high
        verbose=True,
    )
)

# Analyze a Student failure
reflection, golden_pair = await teacher.reflect_and_heal(
    error=apprentice_error,
    session_id="session-123"
)

# Use the reflection
print(f"Critique: {reflection.critique}")
print(f"Healing: {reflection.healing_instruction}")
print(f"Correct Action: {reflection.corrected_action}")

# The Golden Pair is ready for fine-tuning
training_example = golden_pair.to_training_example()
```

**Teacher Reflection Output**:
```json
{
    "critique": "The student clicked on an advertisement instead of the login button because both had similar styling.",
    "root_cause": "wrong element targeted",
    "corrected_reasoning": "The login button is in the top navigation bar, not in the main content area.",
    "corrected_action": "click",
    "corrected_action_input": "Click the 'Sign In' button in the top-right corner of the navigation header",
    "healing_instruction": "Look for the login/sign-in button in the header navigation bar at the top of the page, not in the content area.",
    "confidence": 0.95
}
```

## Data Models

### ReActStep

A single step in the ReAct chain:

```python
@dataclass
class ReActStep:
    step_number: int
    reasoning: str      # "Thought" - why this action
    action: str         # "Action" - what to do
    action_input: str   # Specific instruction
    observation: str    # Result of the action
    success: bool
```

### GoldenPair

A training example for fine-tuning:

```python
@dataclass
class GoldenPair:
    # State
    url: str
    goal: str
    dom_snapshot: str
    
    # Incorrect (for learning what NOT to do)
    incorrect_reasoning: str
    incorrect_action: str
    
    # Correct (for learning what TO do)
    correct_reasoning: str
    correct_action: str
    correct_action_input: str
    
    # Teacher's analysis
    critique: str
    healing_instruction: str
```

### TeacherReflection

The Teacher's analysis:

```python
@dataclass
class TeacherReflection:
    critique: str           # Why did the student fail?
    healing_instruction: str  # How to fix it
    corrected_action: str     # The right action
    corrected_action_input: str
    reasoning: str           # Teacher's thought process
    confidence: float        # 0.0 to 1.0
```

## Self-Healing Loop

The system implements a self-healing loop:

```
1. Student attempts task with ReAct pattern
   ↓
2. If success → Return result
   If failure → Create ApprenticeError
   ↓
3. Teacher analyzes the error
   - Why did it fail?
   - What should have been done?
   ↓
4. Teacher provides healing instruction
   ↓
5. Golden Pair logged to Weave
   ↓
6. Student retries with healed instruction
   ↓
7. Repeat up to max_healing_attempts
```

## Weave Integration

All operations are traced in Weave:

- `@weave.op()` decorators on key methods
- Golden Pairs logged for analytics
- Execution traces for debugging

View traces at: https://wandb.ai/pumeshnagalakshmi1-california-state-university-dominguez/vapor-factory/weave

## Configuration

### ApprenticeConfig

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `model` | str | `"gpt-4o-mini"` | OpenAI model for reasoning |
| `max_steps` | int | `10` | Maximum ReAct steps |
| `temperature` | float | `0.2` | LLM temperature |
| `max_tokens` | int | `1024` | Max response tokens |
| `verbose` | bool | `True` | Print execution logs |
| `retry_on_failure` | int | `1` | Retries before error |

### TeacherConfig

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `model` | str | `"o3-mini"` | OpenAI model (supports reasoning) |
| `reasoning_effort` | str | `"high"` | `low`, `medium`, or `high` |
| `temperature` | float | `1.0` | LLM temperature (o3 uses 1.0) |
| `max_completion_tokens` | int | `8192` | Max response tokens |
| `verbose` | bool | `True` | Print analysis logs |

## Fine-Tuning Pipeline

When 25 Golden Pairs are collected:

1. Export pairs in JSONL format:
   ```bash
   curl http://localhost:8000/golden-pairs/export
   ```

2. Upload to OpenAI for fine-tuning
3. Register new Specialist model
4. Update routing to use Specialist

## Example: Full Distillation Flow

```python
import asyncio
from engine.apprentice import Apprentice
from engine.teacher import Teacher
from models.errors import ApprenticeError

async def distill_task(session_id: str, url: str, goal: str):
    apprentice = Apprentice(session_id)
    teacher = Teacher()
    
    await apprentice.initialize()
    
    healing_attempts = 3
    current_goal = goal
    
    for attempt in range(healing_attempts):
        try:
            result = await apprentice.execute(current_goal, url)
            if result.success:
                print("✅ Task completed!")
                return result
                
        except ApprenticeError as error:
            print(f"❌ Attempt {attempt+1} failed")
            
            # Teacher intervention
            reflection, golden_pair = await teacher.reflect_and_heal(error)
            
            # Log for fine-tuning
            weave.log({"golden_pair": golden_pair.to_dict()})
            
            # Use healed instruction
            current_goal = reflection.healing_instruction
    
    await apprentice.close()
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/distill` | POST | Start distillation task |
| `/stats` | GET | Golden Pair count and progress |
| `/golden-pairs` | GET | View recent Golden Pairs |
| `/golden-pairs/export` | GET | Export in JSONL format |

## Cost Tracking

- **Student (gpt-4o-mini)**: ~$0.15 / 1M tokens
- **Teacher (o3-mini)**: ~$1.10 / 1M tokens
- **Fine-tuned Specialist**: ~$0.30 / 1M tokens

The goal is to minimize Teacher calls by training better Specialists.

## Best Practices

1. **Set Specific Goals**: "Click the blue 'Login' button in the header" is better than "Login"

2. **Limit Max Steps**: Prevent infinite loops with reasonable step limits

3. **Use High Reasoning for Complex Tasks**: Set `reasoning_effort: "high"` for nuanced corrections

4. **Monitor Golden Pair Quality**: Review pairs before fine-tuning

5. **Track Confidence Scores**: Low confidence indicates uncertain corrections

## Troubleshooting

### "Max steps reached without completion"
- Increase `max_steps` in ApprenticeConfig
- Simplify the goal into smaller tasks
- Check if the page requires authentication

### "Stagehand action failed"
- Verify Browserbase session is active
- Check element selectors in DOM snapshot
- Ensure page has fully loaded

### "Teacher parsing error"
- Check API quota for o3-mini
- Verify OpenAI API key permissions
- Try lower `reasoning_effort` setting

## Future Enhancements

- [ ] Specialist routing based on domain/task type
- [ ] Automatic fine-tuning trigger
- [ ] Human-in-the-loop annotation
- [ ] Multi-tab support
- [ ] Vision-based DOM analysis
