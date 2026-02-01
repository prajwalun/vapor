# Vapor System Design

> Digital Apprenticeship Factory — Self-Improving AI Agents via Distillation

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            VAPOR ARCHITECTURE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                 │
│   │   FRONTEND   │    │   BACKEND    │    │   EXTERNAL   │                 │
│   │   (Next.js)  │◄──►│   (FastAPI)  │◄──►│   SERVICES   │                 │
│   └──────────────┘    └──────────────┘    └──────────────┘                 │
│         │                    │                    │                         │
│         │ SSE                │                    │                         │
│         ▼                    ▼                    ▼                         │
│   ┌──────────┐        ┌──────────┐        ┌──────────────┐                 │
│   │ Dashboard │        │Broadcaster│        │ Browserbase  │                 │
│   │ Components│◄───────│  Queue   │        │  + Stagehand │                 │
│   └──────────┘        └──────────┘        └──────────────┘                 │
│                              │                    │                         │
│                              │                    ▼                         │
│                              │             ┌──────────────┐                 │
│                              │             │   OpenAI     │                 │
│                              │             │ gpt-4o-mini  │                 │
│                              │             │   gpt-4o     │                 │
│                              │             └──────────────┘                 │
│                              │                    │                         │
│                              ▼                    ▼                         │
│                        ┌──────────┐        ┌──────────────┐                 │
│                        │  Weave   │        │   SQLite     │                 │
│                        │ (W&B)    │        │  Database    │                 │
│                        └──────────┘        └──────────────┘                 │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Core Components

### 1. Execution Layer (Stagehand)

The Apprentice agent uses Stagehand v3 primitives to interact with web pages:

```
┌─────────────────────────────────────────────────────────────────┐
│                    STAGEHAND PRIMITIVES                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   act(instruction)      Execute an action on the page          │
│   ├── click            Click elements                          │
│   ├── type             Enter text into fields                  │
│   └── scroll           Navigate the viewport                   │
│                                                                 │
│   observe(instruction)  Analyze page state                     │
│   ├── elements         List of matching elements               │
│   └── descriptions     AI-generated descriptions               │
│                                                                 │
│   extract(instruction)  Extract structured data                │
│   └── schema           Pydantic model for typed extraction     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**Action History Tracking**:
Every Stagehand call is wrapped with `@weave.op()` and logged to `action_history`:

```python
@dataclass
class StagehandAction:
    action_type: str          # "act" | "observe" | "extract"
    instruction: str          # What the agent requested
    result: Dict[str, Any]    # Stagehand response
    success: bool             # Did it succeed?
    error: Optional[str]      # Error message if failed
    duration_ms: int          # Execution time
    step_number: int          # Position in sequence
    timestamp: str            # ISO timestamp
```

---

### 2. Observability Layer (Weave)

Weights & Biases Weave provides full tracing of the agent lifecycle:

```
┌─────────────────────────────────────────────────────────────────┐
│                      WEAVE TRACE STRUCTURE                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   vapor-factory (Project)                                       │
│   │                                                             │
│   ├── distillation_session                                      │
│   │   ├── apprentice.execute                                    │
│   │   │   ├── _stagehand_act (Step 1)                          │
│   │   │   ├── _stagehand_observe (Step 2)                      │
│   │   │   ├── _stagehand_act (Step 3)                          │
│   │   │   └── [ApprenticeError]                                │
│   │   │                                                         │
│   │   └── teacher.reflect_and_heal                             │
│   │       ├── _generate_reflection                              │
│   │       ├── critique: "Clicked wrong element..."             │
│   │       ├── healing_instruction: "Look for..."               │
│   │       └── lesson_learned: "Always verify..."               │
│   │                                                             │
│   └── golden_pair_logged                                        │
│       ├── goal, dom_snapshot, action                           │
│       └── verified: true/false                                  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

### 3. Reflection Layer (gpt-4o Teacher)

The Teacher (Optimizer model) analyzes failures and generates corrections:

```
┌─────────────────────────────────────────────────────────────────┐
│                    TEACHER REFLECTION FLOW                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   INPUT (ApprenticeError)                                       │
│   ├── goal: Original task instruction                          │
│   ├── dom_snapshot: HTML at failure point                      │
│   ├── action_history: List[StagehandAction]                    │
│   ├── flawed_action: The specific step that failed             │
│   └── error_message: What went wrong                           │
│                                                                 │
│   PROCESSING (gpt-4o with temperature=0.3)                      │
│   ├── Analyze action history step-by-step                      │
│   ├── Identify root cause of failure                           │
│   ├── Determine error category                                 │
│   └── Generate correction strategy                             │
│                                                                 │
│   OUTPUT (TeacherReflection)                                    │
│   ├── critique: Why did the student fail?                      │
│   ├── healing_instruction: Corrected task prompt               │
│   ├── lesson_learned: Permanent rule for future               │
│   ├── flawed_step_number: Which step failed                    │
│   ├── error_category: Classification of failure                │
│   └── confidence: 0.0-1.0 reliability score                    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

### 4. Evolution Layer (Fine-Tuning Factory)

The Factory converts verified Golden Pairs into training data:

```
┌─────────────────────────────────────────────────────────────────┐
│                    FINE-TUNING PIPELINE                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   COLLECTION                                                    │
│   │                                                             │
│   ├── ApprenticeError triggers Teacher                         │
│   ├── Teacher generates Golden Pair                            │
│   ├── Pair stored in pending_golden_pairs                      │
│   └── ONLY saved to SQLite if retry succeeds                   │
│                                                                 │
│   VALIDATION (Golden Pair Quality)                              │
│   │                                                             │
│   ├── is_valid() checks:                                       │
│   │   ├── DOM snapshot exists and length > 100                 │
│   │   ├── Goal is specified                                    │
│   │   ├── Correct action exists                                │
│   │   └── Teacher critique provided                            │
│   │                                                             │
│   └── get_quality_score() returns 0.0-1.0                      │
│                                                                 │
│   EXPORT (distiller.py)                                        │
│   │                                                             │
│   └── Converts to OpenAI JSONL format:                         │
│       {                                                         │
│         "messages": [                                           │
│           {"role": "system", "content": "You are..."},         │
│           {"role": "user", "content": "<dom>...</dom>"},       │
│           {"role": "assistant", "content": "Thought:..."}      │
│         ]                                                       │
│       }                                                         │
│                                                                 │
│   TRAINING (factory.py)                                        │
│   │                                                             │
│   ├── Triggers at count >= 20 pairs                            │
│   ├── Uploads JSONL to OpenAI                                  │
│   ├── Starts gpt-4o-mini-2024-07-18 fine-tuning job            │
│   └── Stores job_id in SQLite specialists table                │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## Specialist Router Architecture

### Why a Registry Beats a Single "Elite" Model

Maintaining a **Specialist Registry** is architecturally superior to building one monolithic 
fine-tuned model. Here's why this matters:

```
┌─────────────────────────────────────────────────────────────────┐
│              SPECIALIST REGISTRY ADVANTAGES                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   1. ACCURACY OVER VERSATILITY                                  │
│   ├── Generalist models suffer from "instruction dilution"     │
│   ├── They try to know everything → fail in ambiguous flows    │
│   └── Specialists achieve 95-99% accuracy in narrow domains    │
│                                                                 │
│   2. REDUCED LATENCY & COST                                     │
│   ├── Smaller, specialized models = fewer parameters           │
│   ├── Faster inference times                                   │
│   └── Lower computational and operational costs                │
│                                                                 │
│   3. PREDICTABLE SCALING                                        │
│   ├── Update "Zillow specialist" without risking LinkedIn      │
│   ├── Hot-swap models on demand                                │
│   └── Rollback to base model if specialist degrades            │
│                                                                 │
│   4. DOMAIN ISOLATION                                           │
│   ├── Each specialist trained on domain-specific patterns      │
│   ├── No cross-domain confusion                                │
│   └── Zillow price format ≠ Redfin price format               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Routing Workflow (Dual Strategy: Domain + Task-Based)

The router uses **two strategies** to match tasks to specialists:

```
┌─────────────────────────────────────────────────────────────────┐
│                    SPECIALIST ROUTING FLOW                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   1. INCOMING TASK                                              │
│      User: "search for Sony headphones and look at reviews"    │
│      URL: https://www.amazon.com                               │
│      Goal: "search for Sony headphones and look at reviews"    │
│                                                                 │
│   2. STRATEGY A: DOMAIN-BASED                                    │
│      Extract domain from URL → "amazon.com"                      │
│      Lookup: SELECT * FROM specialists                           │
│              WHERE domain = 'amazon.com' AND status = 'ready'   │
│      If found → Use domain specialist                           │
│                                                                 │
│   3. STRATEGY B: TASK-BASED (if no domain match)                │
│      Parse goal for keywords: "review", "reviews", "rating",   │
│                               "feedback", "customer review"     │
│      Lookup: specialists WHERE domain IN ('product-reviews',   │
│              'price-comparison', 'data-extraction')              │
│      If goal contains matching keyword → Use task specialist    │
│      Example: "product-reviews" specialist activates for       │
│               ANY URL when goal contains "reviews"              │
│                                                                 │
│   4a. SPECIALIST FOUND                                          │
│       ├── Load fine-tuned model (e.g. ft:gpt-4o-mini:personal:  │
│       │   vapor-general:xxx for product-reviews)                │
│       ├── Emit: [ROUTER] Matched 'product-reviews' specialist! │
│       └── Execute with high accuracy (95%+), 6-8 sec, $0.0003  │
│                                                                 │
│   4b. NO SPECIALIST                                              │
│       ├── Use base model: gpt-4o-mini                           │
│       ├── Emit: [ROUTER] New domain. Initiating distillation...│
│       ├── Enable Teacher-Healing mode                           │
│       └── Collect Golden Pairs → Train specialist               │
│                                                                 │
│   5. GRADUATION (After 20 Golden Pairs)                          │
│      ├── Factory triggers fine-tuning                          │
│      ├── New specialist auto-registered to SQLite              │
│      └── Next matching task uses the specialist               │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**Task-based routing** enables one specialist (e.g. `product-reviews`) to serve **all sites** (Amazon, Best Buy, Google, Reddit) when the goal matches the task category.

### RoutingDecision Data Structure

```python
@dataclass
class RoutingDecision:
    """Result of the Specialist Router's decision."""
    
    domain: str              # e.g., "zillow.com"
    model_id: str            # e.g., "ft:gpt-4o-mini:vapor-zillow-v1"
    is_specialist: bool      # True if using fine-tuned model
    specialist_name: str     # e.g., "Zillow Specialist v1"
    success_rate: float      # Historical accuracy (0.0-1.0)
    total_uses: int          # Times this specialist has been used
    
    @property
    def is_new_domain(self) -> bool:
        """True if no specialist exists → triggers distillation."""
        return not self.is_specialist
```

### SSE Router Events

The Router emits trace events to the Neural Trace sidebar:

| Scenario | Event Type | Message |
|----------|------------|---------|
| Specialist Found | `router` | "Matched 'product-reviews' specialist! Using optimized model..." |
| New Domain | `router` | "New domain detected. Initiating distillation protocol..." |
| Specialist Graduated | `system` | "Specialist graduated: product-reviews specialist is now ready!" |
| Optimizer Mode | `optimizer` | "OPTIMIZER MODE ACTIVATED - Using gpt-4o (no healing needed)" |

---

## SSE Broadcaster Bridge

The Broadcaster enables real-time communication between backend agents and the frontend dashboard:

```
┌─────────────────────────────────────────────────────────────────┐
│                    SSE BROADCASTER FLOW                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   BACKEND (broadcaster.py)                                      │
│   │                                                             │
│   ├── TraceEventType:                                          │
│   │   ├── STUDENT   (Operator / Apprentice thinking/acting)    │
│   │   ├── OPTIMIZER (Direct gpt-4o execution - no healing)     │
│   │   ├── TEACHER   (Teacher intervention on Operator failure) │
│   │   ├── ROUTER    (Specialist routing decisions)             │
│   │   ├── SYSTEM    (Factory updates, training)                │
│   │   ├── CRITIQUE  (Teacher analysis - displayed in red)      │
│   │   ├── HEALING   (Corrected instruction - cyan)              │
│   │   ├── ERROR     (Failures)                                 │
│   │   └── SUCCESS   (Task completion)                          │
│   │                                                             │
│   ├── emit_student(session_id, message, **metadata)            │
│   ├── emit_teacher(session_id, message, **metadata)            │
│   ├── emit_system(session_id, message, **metadata)             │
│   ├── emit_critique(session_id, message, **metadata)           │
│   └── emit_healing(session_id, message, **metadata)            │
│                                                                 │
│   TRANSPORT                                                     │
│   │                                                             │
│   └── GET /stream-trace/{session_id}                           │
│       ├── StreamingResponse(media_type="text/event-stream")    │
│       ├── Format: data: {"type": "...", "message": "..."}      │
│       └── Heartbeat every 15s to keep connection alive         │
│                                                                 │
│   FRONTEND (useTraceStream hook)                                │
│   │                                                             │
│   ├── EventSource connects to SSE endpoint                     │
│   ├── Parses TraceEvent from JSON                              │
│   ├── Updates events[] state                                   │
│   └── Triggers re-render of NeuralTrace component              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Event Metadata Structure

```typescript
interface TraceEventMetadata {
  // Stagehand action context
  action?: string;           // "click" | "type" | "observe"
  step?: number;             // Step number in sequence
  duration_ms?: number;      // Action execution time
  
  // Teacher reflection context
  critique?: string;         // Why did it fail?
  lesson_learned?: string;   // Permanent rule
  flawed_step?: number;      // Which step failed
  error_category?: string;   // Classification
  
  // Factory context
  pairs_added?: number;      // Golden pairs saved
  total_pairs?: number;      // Total in database
  training_started?: boolean; // Fine-tuning triggered
}
```

---

## Self-Healing Loop

The core innovation: real-time learning without formal training.

```
┌─────────────────────────────────────────────────────────────────┐
│                    SELF-HEALING LOOP                            │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   ┌─────────┐                                                   │
│   │  START  │                                                   │
│   └────┬────┘                                                   │
│        │                                                        │
│        ▼                                                        │
│   ┌─────────────────────────────────────────┐                   │
│   │  Apprentice.execute(goal)               │                   │
│   │  ├── System prompt includes lessons     │                   │
│   │  └── Uses Stagehand primitives          │                   │
│   └────────────────┬────────────────────────┘                   │
│                    │                                            │
│        ┌───────────┴───────────┐                                │
│        │                       │                                │
│        ▼                       ▼                                │
│   ┌─────────┐           ┌──────────────┐                        │
│   │ SUCCESS │           │    FAILURE   │                        │
│   └────┬────┘           └──────┬───────┘                        │
│        │                       │                                │
│        │                       ▼                                │
│        │              ┌─────────────────────────────────┐       │
│        │              │  Teacher.reflect_and_heal()     │       │
│        │              │  ├── Analyze action_history     │       │
│        │              │  ├── Generate critique          │       │
│        │              │  ├── Create healing_instruction │       │
│        │              │  └── Extract lesson_learned     │       │
│        │              └────────────────┬────────────────┘       │
│        │                               │                        │
│        │                               ▼                        │
│        │              ┌─────────────────────────────────┐       │
│        │              │  Apprentice.add_lesson_learned()│       │
│        │              │  ├── Add to in-memory list      │       │
│        │              │  ├── Apply sliding window (5)   │       │
│        │              │  └── Summarize if over limit    │       │
│        │              └────────────────┬────────────────┘       │
│        │                               │                        │
│        │                               ▼                        │
│        │              ┌─────────────────────────────────┐       │
│        │              │  Store pending_golden_pair      │       │
│        │              └────────────────┬────────────────┘       │
│        │                               │                        │
│        │                               ▼                        │
│        │              ┌─────────────────────────────────┐       │
│        │              │  Apprentice.clear_history()     │       │
│        │              │  Retry with healing_instruction │       │
│        │              └────────────────┬────────────────┘       │
│        │                               │                        │
│        │               ┌───────────────┴───────────────┐        │
│        │               │                               │        │
│        │               ▼                               ▼        │
│        │         ┌─────────┐                    ┌──────────┐    │
│        │         │ SUCCESS │                    │  RETRY   │    │
│        │         └────┬────┘                    │ (max 3)  │    │
│        │              │                         └──────────┘    │
│        │              │                                         │
│        ▼              ▼                                         │
│   ┌──────────────────────────────────────────────────────┐      │
│   │  GOLDEN VERIFICATION                                 │      │
│   │  ├── Only commit pending_golden_pairs on success     │      │
│   │  ├── Validate with golden_pair.is_valid()            │      │
│   │  └── Save to SQLite if valid                         │      │
│   └──────────────────────────────────────────────────────┘      │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**Note:** The Self-Healing Loop runs only when using **Operator** (gpt-4o-mini). When using **Optimizer** (gpt-4o) mode, the system executes once with no retries and no Teacher intervention.

---

## Execution Modes (Operator vs Optimizer)

The system supports two execution modes, selectable per task:

```
┌─────────────────────────────────────────────────────────────────┐
│                    EXECUTION MODES                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   OPERATOR MODE (gpt-4o-mini) — Learning / Production           │
│   ├── Student attempts task                                    │
│   ├── On failure → Teacher (gpt-4o) analyzes                   │
│   ├── Lesson applied → Retry (up to 3 attempts)                 │
│   ├── Golden Pairs collected for fine-tuning                    │
│   ├── Cost: ~$0.001–0.002 per task                              │
│   └── Use: Training data collection, or production with        │
│       specialist routing                                        │
│                                                                 │
│   OPTIMIZER MODE (gpt-4o) — Direct / Demo                       │
│   ├── Single attempt, no retries                               │
│   ├── No Teacher intervention                                  │
│   ├── No Golden Pairs generated                                │
│   ├── Cost: ~$0.01 per task (10x more)                         │
│   └── Use: Demo, baseline, or when first-try success is         │
│       critical                                                  │
│                                                                 │
│   SPECIALIST (fine-tuned gpt-4o-mini) — Production Fast Path    │
│   ├── Activated by task-based or domain-based routing           │
│   ├── Single attempt, high accuracy                            │
│   ├── Cost: ~$0.0003 per task (33x cheaper than Optimizer)     │
│   └── Use: Production once trained (e.g. product-reviews)     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## Lessons Persistence: Prompt vs. Database

### Short-Term Memory (Prompt Injection)

```python
class Apprentice:
    lessons_learned: List[str] = []  # In-memory, per-session
    
    def add_lesson_learned(self, lesson: str):
        self.lessons_learned.append(lesson)
        
        # Sliding window: keep only 5 most recent
        if len(self.lessons_learned) > self.config.max_lessons:
            if self.config.summarize_lessons:
                self._summarize_lessons()  # Consolidate similar
            else:
                self.lessons_learned.pop(0)  # FIFO
    
    def _build_system_prompt(self) -> str:
        base = REACT_SYSTEM_PROMPT
        
        if self.lessons_learned:
            lessons_text = "\n".join(f"- {l}" for l in self.lessons_learned)
            base += f"\n\n## Lessons Learned\n{lessons_text}"
        
        return base
```

**Characteristics**:
- Immediate effect on current session
- Limited to 5 lessons (prevents prompt bloat)
- Lost when session ends
- Used for real-time self-improvement

### Long-Term Memory (SQLite Database)

```sql
CREATE TABLE golden_pairs (
    id INTEGER PRIMARY KEY,
    task_goal TEXT NOT NULL,
    student_fail_dom TEXT,           -- DOM at failure
    teacher_fix TEXT,                 -- Correct action
    teacher_critique TEXT,            -- Why it failed
    teacher_healing_instruction TEXT, -- Corrected prompt
    url TEXT,
    session_id TEXT,
    exported INTEGER DEFAULT 0,       -- Used for training?
    created_at TIMESTAMP
);
```

**Characteristics**:
- Permanent storage across sessions
- Used for fine-tuning dataset
- Only saved after verified success
- Includes full context (DOM, action, critique)

---

## Critical Audit: Teacher-Student Handoff

### Current Context Capture

The `ApprenticeError` provides:

| Field | Purpose | Adequacy |
|-------|---------|----------|
| `goal` | Original task | Sufficient |
| `dom_snapshot` | Page HTML at failure | May be large; consider extraction |
| `action_history` | Full Stagehand trace | Excellent for step-by-step analysis |
| `flawed_action` | Specific failed step | Enables precise critique |
| `error_message` | What went wrong | Good for error categorization |
| `last_reasoning` | Student's thought process | Helps identify logical errors |

### Identified Gaps

1. **Visual Context**: DOM snapshot lacks visual layout info. Consider adding:
   - Screenshot at failure point
   - Bounding box of target element
   - Viewport dimensions

2. **Timing Information**: Action history includes `duration_ms` but not:
   - Time between actions
   - Page load state at action time
   - Network activity indicators

3. **Element Selector Quality**: Currently captures what was clicked but not:
   - Alternative selectors that would work
   - Selector confidence score
   - Element visibility state

### Recommendations

```python
# Enhanced error context (proposed)
@dataclass
class EnhancedApprenticeError(ApprenticeError):
    screenshot_b64: Optional[str] = None       # Visual context
    target_element_bbox: Optional[Dict] = None # Element location
    page_load_state: str = ""                  # "complete" | "loading"
    selector_alternatives: List[str] = None    # Other valid selectors
```

---

## File Structure

```
vapor/
├── backend/
│   ├── main.py                    # FastAPI app, endpoints, healing loop
│   ├── engine/
│   │   ├── apprentice.py          # Student agent (gpt-4o-mini)
│   │   ├── teacher.py             # Teacher agent (gpt-4o)
│   │   ├── broadcaster.py         # SSE event system
│   │   ├── factory.py             # Fine-tuning trigger
│   │   └── distiller.py           # JSONL export
│   ├── models/
│   │   ├── errors.py              # ApprenticeError, StagehandActionError
│   │   └── golden_pair.py         # Data models for training
│   ├── db/
│   │   ├── storage.py             # SQLite operations
│   │   └── models.sql             # Schema definitions
│   └── scripts/
│       ├── demo_marathon.py       # Batch evaluation runner
│       ├── eval_suite.py          # Prompt version analyzer
│       └── tasks.json             # Test task definitions
│
├── frontend/
│   ├── app/
│   │   ├── page.tsx               # Main dashboard
│   │   └── layout.tsx             # App shell
│   ├── components/
│   │   └── dashboard/
│   │       ├── factory-floor.tsx  # Browser viewport + Ghost Mode
│   │       ├── neural-trace.tsx   # Real-time event log
│   │       ├── specialist-lab.tsx # Model registry
│   │       └── roi-ticker.tsx     # Cost metrics
│   ├── hooks/
│   │   └── use-api.ts             # Data fetching + SSE hooks
│   ├── lib/
│   │   └── api-client.ts          # HTTP client
│   └── types/
│       └── index.ts               # TypeScript interfaces
│
└── VAPOR_SYSTEM_DESIGN.md         # This document
```

---

## Performance Metrics

| Metric | Target | Current |
|--------|--------|---------|
| Healing Success Rate | > 80% | Measured via marathon |
| Golden Pair Quality | > 0.7 score | Validated before save |
| Cost per Task (Teacher) | ~$0.002 | gpt-4o pricing |
| Cost per Task (Specialist) | ~$0.0002 | 90% reduction target |
| SSE Latency | < 100ms | Near real-time |
| Fine-tune Threshold | 20 pairs | Configurable |

---

## Security Considerations

1. **API Keys**: Stored in `.env`, never committed
2. **Session Isolation**: Each Browserbase session is sandboxed
3. **Input Validation**: Goals are sanitized before execution
4. **Rate Limiting**: Respects OpenAI and Browserbase limits
5. **Data Retention**: Golden pairs stored locally, not exposed

---

*Last updated: 2026-01-31*
