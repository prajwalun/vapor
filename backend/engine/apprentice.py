"""
Apprentice (Student) Agent for Vapor

The Apprentice uses gpt-4o-mini to execute web automation tasks
following the ReAct (Reason + Act) pattern. It explicitly "thinks"
before each action, creating interpretable traces.

STAGEHAND INTEGRATION:
All web interactions use Stagehand primitives (act, observe, extract)
wrapped in weave.op() for fine-grained tracing. The action history
is tracked for Teacher analysis on failure.

SELF-IMPROVEMENT:
When the Teacher provides a "Lesson Learned", it's appended to the
system prompt for immediate retry, preventing repeated mistakes.

SPECIALIST ROUTING:
The Apprentice checks specialist_registry.json before starting a task.
If a fine-tuned model exists for the current domain, it uses that
specialized model instead of the base gpt-4o-mini.
"""

import os
import json
import asyncio
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlparse

import weave
from openai import AsyncOpenAI
from stagehand import AsyncStagehand

from models.errors import ApprenticeError, StagehandActionError
from models.golden_pair import ReActStep
from engine.broadcaster import emit_student, emit_optimizer, emit_system, emit_error, emit_router, emit_success


# ============================================================================
# Action History for Teacher Analysis
# ============================================================================

@dataclass
class StagehandAction:
    """Record of a single Stagehand action for trace analysis."""
    
    action_type: str  # act, observe, extract, navigate
    instruction: str  # What was requested
    result: Optional[str] = None  # What was returned
    success: bool = True
    error: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    duration_ms: int = 0
    step_number: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "action_type": self.action_type,
            "instruction": self.instruction,
            "result": self.result,
            "success": self.success,
            "error": self.error,
            "timestamp": self.timestamp,
            "duration_ms": self.duration_ms,
            "step_number": self.step_number,
        }
    
    def to_trace_format(self) -> str:
        """Format for Neural Trace display."""
        status = "✓" if self.success else "✗"
        return f"[{status}] {self.action_type}: {self.instruction[:50]}..."


# Specialist Registry path (fallback - SQLite is primary)
REGISTRY_PATH = Path(__file__).parent.parent / "specialist_registry.json"


@dataclass
class RoutingDecision:
    """
    Result of the Specialist Router's decision.
    
    WHY SPECIALIST ROUTING MATTERS:
    ================================
    A Specialist Registry is architecturally superior to a single "Elite" model:
    
    1. ACCURACY OVER VERSATILITY:
       Generalist models suffer from "instruction dilution" - they try to know
       everything and often fail in ambiguous flows. Specialized models achieve
       95-99% accuracy in narrow domains like specific website layouts.
    
    2. REDUCED LATENCY & COST:
       Smaller, specialized models (SLMs) have fewer parameters, leading to
       faster inference and significantly lower operational costs.
    
    3. PREDICTABLE SCALING:
       You can update/replace a "Zillow specialist" without risking the
       performance of your "LinkedIn specialist". Hot-swap on demand.
    
    4. DOMAIN ISOLATION:
       Each specialist is trained only on domain-specific patterns, preventing
       cross-domain confusion (e.g., Zillow's price format vs. Redfin's).
    """
    
    domain: str
    model_id: str
    is_specialist: bool
    specialist_name: Optional[str] = None
    success_rate: float = 0.0
    total_uses: int = 0
    
    @property
    def is_new_domain(self) -> bool:
        """True if this is a domain we haven't trained a specialist for."""
        return not self.is_specialist


def get_specialist_for_task(url: str, goal: str) -> RoutingDecision:
    """
    Check if a Specialist model exists for the given task (URL + goal).
    
    INTELLIGENT TASK-BASED ROUTING:
    ===============================
    The router uses TWO strategies:
    
    1. DOMAIN-BASED: Matches URL domain (e.g., "zillow.com" -> Zillow specialist)
    2. TASK-BASED: Matches goal keywords (e.g., "reviews" -> product-reviews specialist)
    
    This enables both:
    - Site-specific specialists (zillow.com navigation)
    - Task-specific specialists (product review extraction across any e-commerce site)
    
    Args:
        url: The target URL
        goal: The task goal/description
        
    Returns:
        RoutingDecision with model_id and routing metadata
    """
    from db.storage import get_specialist_for_domain, extract_domain, get_all_specialists
    
    # Extract domain from URL
    domain = extract_domain(url)
    if not domain:
        return RoutingDecision(
            domain="unknown",
            model_id="gpt-4o-mini",
            is_specialist=False,
        )
    
    try:
        # ====================================================================
        # STRATEGY 1: Domain-Based Routing
        # ====================================================================
        # Try exact domain match first (e.g., "amazon.com" specialist)
        specialist = get_specialist_for_domain(domain)
        
        if specialist:
            # Domain-specific specialist found
            return RoutingDecision(
                domain=domain,
                model_id=specialist['model_id'],
                is_specialist=True,
                specialist_name=specialist.get('description', f"{domain} Specialist"),
                success_rate=specialist.get('success_rate', 0.0),
                total_uses=specialist.get('total_uses', 0),
            )
        
        # ====================================================================
        # STRATEGY 2: Task-Based Routing (NEW!)
        # ====================================================================
        # Check if any task-category specialist matches the goal
        # Examples: "product-reviews", "price-comparison", "data-extraction"
        
        goal_lower = goal.lower()
        all_specialists = get_all_specialists()
        
        # Define task keywords for matching
        task_patterns = {
            'product-reviews': ['review', 'reviews', 'rating', 'ratings', 'feedback', 'customer review'],
            'price-comparison': ['price', 'compare', 'cheapest', 'best deal', 'cost'],
            'data-extraction': ['extract', 'scrape', 'collect', 'gather', 'fetch data'],
        }
        
        for spec in all_specialists:
            if spec['status'] != 'ready':
                continue
            
            spec_domain = spec.get('domain', '')
            
            # Check if specialist domain is a task category
            if spec_domain in task_patterns:
                keywords = task_patterns[spec_domain]
                
                # Match goal against keywords
                if any(keyword in goal_lower for keyword in keywords):
                    return RoutingDecision(
                        domain=spec_domain,  # e.g., "product-reviews"
                        model_id=spec['model_id'],
                        is_specialist=True,
                        specialist_name=spec.get('description', f"{spec_domain} Specialist"),
                        success_rate=spec.get('success_rate', 0.0),
                        total_uses=spec.get('total_uses', 0),
                    )
        
        # Fallback: check JSON registry (for backward compatibility)
        if REGISTRY_PATH.exists():
            with open(REGISTRY_PATH, 'r') as f:
                registry = json.load(f)
            
            specialists = registry.get('specialists', {})
            
            if domain in specialists:
                model_id = specialists[domain].get('model_id')
                if model_id:
                    return RoutingDecision(
                        domain=domain,
                        model_id=model_id,
                        is_specialist=True,
                        specialist_name=f"{domain} Specialist (legacy)",
                    )
        
        # No specialist found - use base model (triggers distillation)
        return RoutingDecision(
            domain=domain,
            model_id="gpt-4o-mini",
            is_specialist=False,
        )
        
    except Exception as e:
        print(f"[ROUTER] Error checking specialist registry: {e}")
        import traceback
        traceback.print_exc()
        return RoutingDecision(
            domain=domain,
            model_id="gpt-4o-mini",
            is_specialist=False,
        )


# Keep old function for backward compatibility
def get_specialist_for_url(url: str) -> RoutingDecision:
    """Legacy function - now calls get_specialist_for_task with empty goal."""
    return get_specialist_for_task(url, "")


# ReAct prompt template for the Student
REACT_SYSTEM_PROMPT = """You are a web automation assistant that follows the ReAct pattern.
For each step, you MUST output your reasoning before taking an action.

Format your response EXACTLY as follows:
```
Thought: [Your reasoning about what to do next and why]
Action: [One of: click, type, navigate, extract, scroll, wait, done]
Action Input: [The specific instruction for the action]
```

Available Actions:
- click: Click on an element. Action Input should describe what to click.
- type: Type text into an input field. Action Input format: "text to type" into "field description"
- navigate: Go to a URL. Action Input should be the URL.
- extract: Extract information from the page. Action Input should describe what to extract.
- scroll: Scroll the page. Action Input should be "up", "down", or a specific element to scroll to.
- wait: Wait for something to load. Action Input should describe what to wait for.
- done: Task is COMPLETE. Action Input should confirm what was accomplished.

CRITICAL - Goal Completion Rules:
1. ALWAYS verify the goal is achieved BEFORE saying "done"
2. If the goal was to "search for X", verify the search results are visible
3. If the goal was to "click X", verify the expected outcome occurred
4. If the goal was to "navigate to X", verify you are on the correct page
5. DO NOT say "done" if you are unsure - take one more verification step
6. DO NOT keep taking actions after the goal is clearly achieved
7. If you see evidence the goal is complete, say "done" immediately

Example goal completions:
- "Search for machine learning" → Done when search results page is visible
- "Click the login button" → Done when login form/page appears
- "Fill in the email field" → Done when text is visible in the field

Important:
1. ALWAYS explain your reasoning in the Thought before acting
2. Be specific and precise in your Action Input
3. If you encounter an error, describe it in your Thought
4. Say "done" IMMEDIATELY when the goal is verified as complete
5. DO NOT waste steps - if goal is done, exit"""


REACT_USER_TEMPLATE = """Goal: {goal}

Current URL: {url}
Page Title: {title}

Available elements on the page:
{observed_elements}

Previous steps taken:
{previous_steps}

Analyze the FULL goal and current state:
1. Break down the goal into sub-tasks (e.g., "search for X AND open article" = 2 tasks)
2. Check which sub-tasks are complete based on the current page
3. If ALL sub-tasks are done, say "done". If not, continue.

What is your next step?"""


@dataclass
class ApprenticeConfig:
    """Configuration for the Apprentice agent."""
    
    model: str = "gpt-4o-mini"  # Base model, may be overridden by Specialist
    max_steps: int = 10
    temperature: float = 0.2
    max_tokens: int = 1024
    verbose: bool = True
    retry_on_failure: int = 1  # Number of retries before raising error
    use_specialist: bool = True  # Whether to check for fine-tuned Specialists
    force_base_model: bool = False  # Force use of base model (ignore Specialists)
    include_lessons: bool = True  # Append lessons learned to system prompt
    max_lessons: int = 5  # Maximum lessons to keep (prevents prompt bloat)
    summarize_lessons: bool = True  # Summarize when over max_lessons


@dataclass
class ExecutionResult:
    """Result of an Apprentice execution attempt."""
    
    success: bool
    steps: List[ReActStep]
    final_observation: str
    goal: str
    url: str
    error: Optional[ApprenticeError] = None
    execution_time_ms: int = 0


class Apprentice:
    """
    The Apprentice (Student) agent using gpt-4o-mini or a fine-tuned Specialist.
    
    Follows the ReAct pattern to execute web automation tasks:
    1. Check for Specialist model (if enabled)
    2. Observe the current page state
    3. Reason about what action to take
    4. Execute the action via Stagehand
    5. Repeat until goal is achieved or error occurs
    
    SPECIALIST ROUTING:
    Before starting a task, the Apprentice checks specialist_registry.json.
    If a fine-tuned model exists for the target domain (e.g., 'zillow.com'),
    that specialized model is used instead of base gpt-4o-mini.
    
    On failure, raises ApprenticeError with full context for Teacher intervention.
    
    Usage:
        apprentice = Apprentice(session_id="abc-123")
        await apprentice.initialize()
        
        try:
            # Will automatically use Specialist if available for the domain
            result = await apprentice.execute("Click the login button", start_url="https://zillow.com")
        except ApprenticeError as e:
            # Pass to Teacher for correction
            teacher.reflect_and_heal(e)
    """
    
    def __init__(
        self,
        session_id: str,
        config: Optional[ApprenticeConfig] = None,
    ):
        """
        Initialize the Apprentice agent.
        
        Args:
            session_id: The Browserbase session ID to connect to
            config: Optional configuration for the agent
        """
        self.session_id = session_id
        self.config = config or ApprenticeConfig()
        
        # Initialize OpenAI client
        self.openai_client = AsyncOpenAI(
            api_key=os.getenv("OPENAI_API_KEY")
        )
        
        # Stagehand client will be initialized async
        self.stagehand: Optional[AsyncStagehand] = None
        self.session = None
        
        # Model tracking
        self.active_model: str = self.config.model  # May be updated to Specialist
        self.is_using_specialist: bool = False
        
        # Execution state
        self.steps: List[ReActStep] = []
        self.current_url: str = ""
        self.current_title: str = ""
        self.current_dom: str = ""
        
        # Stagehand Action History for Teacher analysis
        self.action_history: List[StagehandAction] = []
        
        # Lessons learned from Teacher (appended to system prompt)
        self.lessons_learned: List[str] = []
    
    @property
    def is_optimizer_mode(self) -> bool:
        """Check if running in optimizer mode (gpt-4o, not gpt-4o-mini)."""
        # Check if model is exactly gpt-4o (not gpt-4o-mini)
        is_4o = self.config.model == "gpt-4o" or self.active_model == "gpt-4o"
        is_4o_mini = "mini" in self.config.model or "mini" in self.active_model
        return is_4o and not is_4o_mini
    
    async def _emit_action(self, message: str, **metadata) -> None:
        """Emit an action event with the correct type based on model."""
        if self.is_optimizer_mode:
            await emit_optimizer(self.session_id, message, **metadata)
        else:
            await emit_student(self.session_id, message, **metadata)
        
    async def initialize(self) -> None:
        """
        Initialize the Stagehand connection.
        
        Must be called before execute().
        """
        if self.config.verbose:
            print(f"🎓 Initializing Apprentice for session: {self.session_id}")
        
        # Initialize Stagehand client
        self.stagehand = AsyncStagehand(
            browserbase_api_key=os.getenv("BROWSERBASE_API_KEY"),
            browserbase_project_id=os.getenv("BROWSERBASE_PROJECT_ID"),
            model_api_key=os.getenv("OPENAI_API_KEY"),
        )
        
        # Start a new browser session (or connect to existing)
        # Using 'start' method as per Stagehand API
        response = await self.stagehand.sessions.start(
            model_name="openai/gpt-4o-mini",
            browserbase_session_id=self.session_id,  # Connect to existing session
        )
        
        # The response contains session data, we use it for subsequent operations
        self.session = response
        
        if self.config.verbose:
            session_id = response.data.session_id if hasattr(response.data, 'session_id') else self.session_id
            print(f"✓ Stagehand session initialized: {session_id}")
    
    async def close(self) -> None:
        """Close the Stagehand session."""
        if self.stagehand and self.session_id:
            try:
                await self.stagehand.sessions.end(id=self.session_id)
                if self.config.verbose:
                    print("✓ Stagehand session closed")
            except Exception as e:
                print(f"⚠️ Error closing session: {e}")
    
    def add_lesson_learned(self, lesson: str) -> None:
        """
        Add a lesson learned from Teacher for immediate retry.
        
        The lesson is appended to the system prompt to prevent
        the same mistake from happening again.
        
        PROMPT BLOAT CONTROL:
        If lessons exceed max_lessons, older lessons are either:
        - Removed (FIFO) if summarize_lessons is False
        - Summarized into a single "meta-lesson" if True
        
        Args:
            lesson: The lesson to add (e.g., "Always wait for loading overlay to disappear")
        """
        if not lesson or lesson in self.lessons_learned:
            return
        
        self.lessons_learned.append(lesson)
        
        # PROMPT BLOAT CONTROL: Limit number of lessons
        if len(self.lessons_learned) > self.config.max_lessons:
            if self.config.summarize_lessons:
                # Summarize older lessons into a meta-lesson
                self._summarize_lessons()
            else:
                # Simple FIFO: remove oldest lesson
                removed = self.lessons_learned.pop(0)
                if self.config.verbose:
                    print(f"📚 Lesson rotated out (max {self.config.max_lessons}): {removed[:40]}...")
        
        if self.config.verbose:
            print(f"📚 Lesson added ({len(self.lessons_learned)}/{self.config.max_lessons}): {lesson[:80]}...")
    
    def _summarize_lessons(self) -> None:
        """
        Summarize multiple lessons into fewer, consolidated rules.
        
        Groups similar lessons by category and creates meta-lessons.
        This prevents prompt bloat while retaining the key insights.
        """
        if len(self.lessons_learned) <= 2:
            return
        
        # Group by common patterns
        timing_lessons = []
        selector_lessons = []
        visibility_lessons = []
        other_lessons = []
        
        for lesson in self.lessons_learned:
            lesson_lower = lesson.lower()
            if any(w in lesson_lower for w in ["wait", "loading", "dynamic", "timeout"]):
                timing_lessons.append(lesson)
            elif any(w in lesson_lower for w in ["element", "selector", "click", "button"]):
                selector_lessons.append(lesson)
            elif any(w in lesson_lower for w in ["visible", "scroll", "viewport", "hidden"]):
                visibility_lessons.append(lesson)
            else:
                other_lessons.append(lesson)
        
        # Create summarized lessons
        summarized = []
        
        if timing_lessons:
            summarized.append(
                "TIMING: Always wait for page elements to fully load and any overlays/spinners to disappear before interacting."
            )
        
        if selector_lessons:
            summarized.append(
                "SELECTORS: Be precise with element selection. Use unique identifiers and verify the element matches the intended target."
            )
        
        if visibility_lessons:
            summarized.append(
                "VISIBILITY: Ensure elements are visible in the viewport before clicking. Scroll to elements if needed."
            )
        
        # Keep the most recent "other" lessons
        summarized.extend(other_lessons[-2:] if len(other_lessons) > 2 else other_lessons)
        
        self.lessons_learned = summarized[:self.config.max_lessons]
        
        if self.config.verbose:
            print(f"📚 Lessons summarized: {len(self.lessons_learned)} consolidated rules")
    
    def get_action_history(self) -> List[Dict[str, Any]]:
        """Get the full Stagehand action history for Teacher analysis."""
        return [action.to_dict() for action in self.action_history]
    
    def get_flawed_action(self) -> Optional[StagehandAction]:
        """Get the last failed action (for Teacher critique)."""
        for action in reversed(self.action_history):
            if not action.success:
                return action
        return None
    
    def clear_history(self) -> None:
        """Clear execution state for retry (keeps lessons learned)."""
        self.steps = []
        self.action_history = []
        self.current_dom = ""
    
    @weave.op()
    async def execute(self, goal: str, start_url: Optional[str] = None) -> ExecutionResult:
        """
        Execute a task following the ReAct pattern.
        
        Automatically checks for a Specialist model if start_url is provided
        and use_specialist is enabled in config.
        
        Args:
            goal: Natural language description of what to achieve
            start_url: Optional URL to navigate to first
            
        Returns:
            ExecutionResult with success status and execution trace
            
        Raises:
            ApprenticeError: If the task fails, with full context for Teacher
        """
        start_time = datetime.now()
        self.steps = []
        routing_decision: Optional[RoutingDecision] = None
        
        # ========================================================================
        # SPECIALIST ROUTING (TASK-BASED + DOMAIN-BASED)
        # ========================================================================
        # Check for Specialist using BOTH strategies:
        # 1. Domain-specific (e.g., "amazon.com" -> Amazon specialist)
        # 2. Task-specific (e.g., "get reviews" -> product-reviews specialist)
        # 
        # This enables intelligent routing for both:
        # - Site-specific workflows (Zillow navigation)
        # - Cross-site task patterns (product review extraction)
        # ========================================================================
        if start_url and self.config.use_specialist and not self.config.force_base_model:
            routing_decision = get_specialist_for_task(start_url, goal)
            
            if routing_decision.is_specialist:
                # Specialist found - use the fine-tuned model
                self.active_model = routing_decision.model_id
                self.is_using_specialist = True
                
                # Emit router event: Specialist activated
                await emit_router(
                    self.session_id,
                    f"🎯 Matched '{routing_decision.domain}' specialist! Using optimized model...",
                    domain=routing_decision.domain,
                    model_id=routing_decision.model_id[:30] + "...",
                    specialist_name=routing_decision.specialist_name,
                    success_rate=routing_decision.success_rate,
                    total_uses=routing_decision.total_uses,
                    is_specialist=True,
                )
                
                if self.config.verbose:
                    print(f"[ROUTER] ✅ Specialist activated: {routing_decision.specialist_name}")
                    print(f"         Model: {routing_decision.model_id}")
                    print(f"         Success Rate: {routing_decision.success_rate:.1f}%")
                    print(f"         Total Uses: {routing_decision.total_uses}")
            else:
                # No specialist - use base model, enter distillation mode
                self.active_model = self.config.model
                self.is_using_specialist = False
                
                # Emit router event: New domain detected
                await emit_router(
                    self.session_id,
                    f"New domain detected: '{routing_decision.domain}'. Initiating distillation protocol...",
                    domain=routing_decision.domain,
                    model_id=self.config.model,
                    is_specialist=False,
                    distillation_mode=True,
                )
                
                if self.config.verbose:
                    print(f"[ROUTER] No specialist for: {routing_decision.domain}")
                    print(f"         Using base model + Teacher-Healing mode")
        
        if self.config.verbose:
            print(f"\n[EXECUTE] Goal: {goal}")
            print(f"          Model: {self.active_model} {'(Specialist)' if self.is_using_specialist else '(Base)'}")
        
        # Emit start event to Neural Trace
        model_type = "Specialist" if self.is_using_specialist else "Base"
        await self._emit_action(f"Starting task: {goal[:50]}...", model=model_type)
        
        try:
            # Navigate to start URL if provided
            if start_url:
                await self._emit_action(f"Navigating to {start_url[:40]}...")
                await self._navigate(start_url)
            
            # Stuck detection: track recent actions to detect loops
            recent_actions: list[tuple[str, str]] = []  # [(action, action_input), ...]
            MAX_REPEATED_ACTIONS = 3  # If same action repeated 3x, we're stuck
            
            # Main ReAct loop
            for step_num in range(1, self.config.max_steps + 1):
                if self.config.verbose:
                    print(f"\n📍 Step {step_num}/{self.config.max_steps}")
                
                # Emit step progress
                await self._emit_action(f"Step {step_num}/{self.config.max_steps}: Analyzing page...")
                
                # Get current page state (using wrapped observe)
                await self._update_page_state(step_num)
                
                # Get LLM reasoning and action - let AI decide when goal is complete
                await self._emit_action("Thinking... Reasoning about next action")
                thought, action, action_input = await self._reason(goal, step_num)
                
                # Emit the reasoning
                await self._emit_action(
                    f"Thought: {thought[:80]}...",
                    action=action,
                    step=step_num
                )
                
                if self.config.verbose:
                    print(f"   💭 Thought: {thought[:100]}...")
                    print(f"   🎬 Action: {action}")
                    print(f"   📝 Input: {action_input[:50]}...")
                
                # Stuck detection: Check if we're repeating the same action
                current_action = (action.lower(), action_input.lower()[:50])
                recent_actions.append(current_action)
                
                # Keep only last 5 actions for comparison
                if len(recent_actions) > 5:
                    recent_actions.pop(0)
                
                # Check for stuck loop (same action repeated 3+ times)
                if len(recent_actions) >= MAX_REPEATED_ACTIONS:
                    last_n = recent_actions[-MAX_REPEATED_ACTIONS:]
                    if all(a == last_n[0] for a in last_n):
                        # We're stuck in a loop
                        await emit_error(
                            self.session_id,
                            f"STUCK: Repeated same action {MAX_REPEATED_ACTIONS} times",
                            action=action,
                            step=step_num
                        )
                        
                        if self.config.verbose:
                            print(f"\n⚠️ STUCK DETECTED: Repeating '{action}' - forcing completion check")
                        
                        # Force a goal verification by asking the LLM directly
                        await emit_system(self.session_id, "Stuck detected - verifying if goal is complete...")
                        
                        # Raise error to trigger Optimizer intervention
                        raise ApprenticeError(
                            goal=goal,
                            last_reasoning=thought,
                            error_message=f"Agent stuck: repeated '{action}' action {MAX_REPEATED_ACTIONS} times without progress",
                            dom_snapshot=self.current_dom,
                            attempted_action=action,
                            attempted_input=action_input,
                            action_history=self.action_history,
                        )
                
                # Check if task is complete
                if action.lower() == "done":
                    step = ReActStep(
                        step_number=step_num,
                        reasoning=thought,
                        action=action,
                        action_input=action_input,
                        observation="Task completed",
                        success=True,
                    )
                    self.steps.append(step)
                    
                    # Emit success event
                    await emit_system(
                        self.session_id, 
                        f"Task completed in {step_num} steps",
                        success=True
                    )
                    
                    if self.config.verbose:
                        print(f"\n✅ Goal achieved: {action_input}")
                    
                    execution_time = int((datetime.now() - start_time).total_seconds() * 1000)
                    return ExecutionResult(
                        success=True,
                        steps=self.steps,
                        final_observation=action_input,
                        goal=goal,
                        url=self.current_url,
                        execution_time_ms=execution_time,
                    )
                
                # Execute the action
                try:
                    # Emit action event
                    await self._emit_action(
                        f"Executing: {action} - {action_input[:40]}...",
                        action=action
                    )
                    
                    observation = await self._execute_action(action, action_input, step_num)
                    
                    step = ReActStep(
                        step_number=step_num,
                        reasoning=thought,
                        action=action,
                        action_input=action_input,
                        observation=observation,
                        success=True,
                    )
                    self.steps.append(step)
                    
                    if self.config.verbose:
                        print(f"   👁️ Observation: {observation[:100]}...")
                    
                except Exception as e:
                    # Action failed - emit error and create ApprenticeError
                    await emit_error(
                        self.session_id,
                        f"Action failed: {str(e)[:60]}...",
                        action=action,
                        step=step_num
                    )
                    
                    await self._update_page_state()  # Get fresh DOM for error context
                    
                    step = ReActStep(
                        step_number=step_num,
                        reasoning=thought,
                        action=action,
                        action_input=action_input,
                        observation=f"ERROR: {str(e)}",
                        success=False,
                    )
                    self.steps.append(step)
                    
                    # Emit specific reasoning to UI before raising
                    await self._emit_action(
                        f"FAILURE: {thought[:100]}... | Action: {action}",
                        action=action,
                        step=step_num,
                        failed=True
                    )
                    
                    raise ApprenticeError(
                        goal=goal,
                        last_reasoning=thought,
                        error_message=str(e),
                        dom_snapshot=self.current_dom,
                        attempted_action=f"{action}: {action_input}",
                        step_number=step_num,
                        url=self.current_url,
                        reasoning_trace=[s.to_dict() for s in self.steps],
                        action_history=self.get_action_history(),
                    )
            
            # Max steps reached without completion
            await self._update_page_state(len(self.steps))
            raise ApprenticeError(
                goal=goal,
                last_reasoning=self.steps[-1].reasoning if self.steps else "No steps executed",
                error_message=f"Failed to complete goal within {self.config.max_steps} steps",
                dom_snapshot=self.current_dom,
                attempted_action=self.steps[-1].action if self.steps else None,
                step_number=len(self.steps),
                url=self.current_url,
                reasoning_trace=[s.to_dict() for s in self.steps],
                action_history=self.get_action_history(),
            )
            
        except ApprenticeError:
            raise  # Re-raise ApprenticeErrors
        except Exception as e:
            # Unexpected error - wrap in ApprenticeError
            await self._update_page_state(len(self.steps))
            raise ApprenticeError(
                goal=goal,
                last_reasoning=self.steps[-1].reasoning if self.steps else "Initialization",
                error_message=f"Unexpected error: {str(e)}",
                dom_snapshot=self.current_dom,
                attempted_action=None,
                step_number=len(self.steps),
                url=self.current_url,
                reasoning_trace=[s.to_dict() for s in self.steps],
                action_history=self.get_action_history(),
            )
    
    async def _navigate(self, url: str) -> None:
        """Navigate to a URL."""
        if self.config.verbose:
            print(f"   🌐 Navigating to: {url}")
        
        await self.stagehand.sessions.navigate(id=self.session_id, url=url)
        self.current_url = url
    
    async def _update_page_state(self, step_num: int = 0) -> None:
        """Update the current page state (URL, title, DOM) using Stagehand observe."""
        try:
            # Use wrapped observe for tracing
            elements = await self._stagehand_observe(
                "List all interactive elements on the page",
                step_num
            )
            
            if elements:
                self.current_dom = "\n".join([
                    f"- {elem.get('description', str(elem)) if isinstance(elem, dict) else str(elem)}" 
                    for elem in elements[:30]  # Limit to top 30 elements
                ])
            else:
                self.current_dom = "No interactive elements found"
            
        except Exception as e:
            self.current_dom = f"Error observing page: {str(e)}"
    
    def _build_system_prompt(self) -> str:
        """
        Build the system prompt including any lessons learned.
        
        If the Teacher has provided lessons from previous failures,
        they are appended to the base prompt to prevent repeated mistakes.
        """
        prompt = REACT_SYSTEM_PROMPT
        
        if self.lessons_learned and self.config.include_lessons:
            prompt += "\n\n## Lessons Learned (DO NOT REPEAT THESE MISTAKES):\n"
            for i, lesson in enumerate(self.lessons_learned, 1):
                prompt += f"{i}. {lesson}\n"
        
        return prompt
    
    @weave.op()
    async def _reason(self, goal: str, step_num: int) -> Tuple[str, str, str]:
        """
        Get the LLM's reasoning and next action.
        
        The system prompt includes any lessons learned from Teacher,
        ensuring the model doesn't repeat previous mistakes.
        
        Returns:
            Tuple of (thought, action, action_input)
        """
        # Format previous steps
        previous_steps = ""
        for step in self.steps:
            previous_steps += f"\n{step.to_react_format()}\n"
        
        if not previous_steps:
            previous_steps = "None yet - this is the first step."
        
        # Build the user message
        user_message = REACT_USER_TEMPLATE.format(
            goal=goal,
            url=self.current_url,
            title=self.current_title or "Unknown",
            observed_elements=self.current_dom,
            previous_steps=previous_steps,
        )
        
        # Build system prompt with lessons learned
        system_prompt = self._build_system_prompt()
        
        # Call the LLM (uses Specialist if available)
        # Handle o3-mini differently (uses reasoning_effort instead of temperature)
        is_reasoning_model = "o3" in self.active_model or "o1" in self.active_model
        
        if is_reasoning_model:
            # o3-mini uses reasoning_effort and max_completion_tokens
            response = await self.openai_client.chat.completions.create(
                model=self.active_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                reasoning_effort="medium",  # low/medium/high
                max_completion_tokens=self.config.max_tokens,
            )
        else:
            # Standard models use temperature
            response = await self.openai_client.chat.completions.create(
                model=self.active_model,  # May be base or fine-tuned Specialist
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
        
        # Track token usage for cost analytics
        # Note: o3-mini may return usage data in a different format
        if response.usage:
            try:
                from engine.weave_analytics import track_token_usage
                # Handle different token field formats (o3-mini uses different fields)
                input_tokens = getattr(response.usage, 'prompt_tokens', 0) or 0
                output_tokens = getattr(response.usage, 'completion_tokens', 0) or 0
                
                # Ensure we have integers, not lists or None
                if isinstance(input_tokens, (list, tuple)):
                    input_tokens = sum(input_tokens) if input_tokens else 0
                if isinstance(output_tokens, (list, tuple)):
                    output_tokens = sum(output_tokens) if output_tokens else 0
                
                if input_tokens > 0 or output_tokens > 0:
                    track_token_usage(
                        session_id=self.session_id,
                        model=self.active_model,
                        input_tokens=int(input_tokens),
                        output_tokens=int(output_tokens),
                    )
            except Exception:
                pass  # Analytics are optional
        
        # Parse the response
        content = response.choices[0].message.content or ""
        return self._parse_react_response(content)
    
    def _parse_react_response(self, content: str) -> Tuple[str, str, str]:
        """
        Parse the ReAct-formatted response from the LLM.
        
        Returns:
            Tuple of (thought, action, action_input)
        """
        thought = ""
        action = ""
        action_input = ""
        
        lines = content.strip().split("\n")
        
        for line in lines:
            line = line.strip()
            if line.lower().startswith("thought:"):
                thought = line[8:].strip()
            elif line.lower().startswith("action:"):
                action = line[7:].strip()
            elif line.lower().startswith("action input:"):
                action_input = line[13:].strip()
        
        # Handle multi-line thoughts/action inputs
        current_section = None
        for line in lines:
            line_lower = line.strip().lower()
            if line_lower.startswith("thought:"):
                current_section = "thought"
            elif line_lower.startswith("action:"):
                current_section = "action"
            elif line_lower.startswith("action input:"):
                current_section = "action_input"
            elif current_section and line.strip():
                if current_section == "thought" and not thought:
                    thought = line.strip()
                elif current_section == "action_input":
                    if action_input:
                        action_input += " " + line.strip()
        
        # Handle parsing failures more gracefully
        if not action:
            # Try to extract any action-like word from the content
            action_keywords = ["click", "type", "navigate", "extract", "scroll", "wait", "done"]
            content_lower = content.lower()
            for keyword in action_keywords:
                if keyword in content_lower:
                    action = keyword
                    # Try to get context around the keyword
                    idx = content_lower.find(keyword)
                    action_input = content[idx:idx+100] if idx >= 0 else "Inferred from response"
                    break
            
            # If still no action, use a safe default that won't exit prematurely
            if not action:
                action = "wait"  # Safe default - wait and retry
                action_input = "Parsing failed - waiting for page to stabilize"
                thought = f"[PARSE ERROR] Original response: {content[:200]}..."
        
        return thought, action, action_input
    
    @weave.op()
    async def _stagehand_act(self, instruction: str, step_num: int) -> str:
        """
        Execute a Stagehand act() call with tracing.
        
        Wraps the act primitive for fine-grained Weave traces.
        """
        start_time = datetime.now()
        action = StagehandAction(
            action_type="act",
            instruction=instruction,
            step_number=step_num,
        )
        
        try:
            response = await self.stagehand.sessions.act(
                id=self.session_id,
                input=instruction
            )
            
            action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            action.success = True
            action.result = f"Executed: {instruction[:100]}"
            self.action_history.append(action)
            
            return action.result
            
        except Exception as e:
            action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            action.success = False
            action.error = str(e)
            self.action_history.append(action)
            raise
    
    @weave.op()
    async def _stagehand_observe(self, instruction: str, step_num: int) -> List[Any]:
        """
        Execute a Stagehand observe() call with tracing.
        
        Wraps the observe primitive for fine-grained Weave traces.
        """
        start_time = datetime.now()
        action = StagehandAction(
            action_type="observe",
            instruction=instruction,
            step_number=step_num,
        )
        
        try:
            response = await self.stagehand.sessions.observe(
                id=self.session_id,
                instruction=instruction
            )
            
            elements = []
            if response and hasattr(response, 'data') and response.data:
                if hasattr(response.data, 'result'):
                    elements = response.data.result
                elif isinstance(response.data, list):
                    elements = response.data
            
            action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            action.success = True
            action.result = f"Found {len(elements)} elements"
            self.action_history.append(action)
            
            return elements
            
        except Exception as e:
            action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            action.success = False
            action.error = str(e)
            self.action_history.append(action)
            raise
    
    @weave.op()
    async def _stagehand_extract(self, instruction: str, schema: Dict[str, Any], step_num: int) -> Any:
        """
        Execute a Stagehand extract() call with tracing.
        
        Wraps the extract primitive for fine-grained Weave traces.
        """
        start_time = datetime.now()
        action = StagehandAction(
            action_type="extract",
            instruction=instruction,
            step_number=step_num,
        )
        
        try:
            response = await self.stagehand.sessions.extract(
                id=self.session_id,
                instruction=instruction,
                schema=schema
            )
            
            result = response.data.result if hasattr(response, 'data') and response.data else {}
            
            action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            action.success = True
            action.result = str(result)[:200]
            self.action_history.append(action)
            
            return result
            
        except Exception as e:
            action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            action.success = False
            action.error = str(e)
            self.action_history.append(action)
            raise
    
    async def _execute_action(self, action: str, action_input: str, step_num: int = 0) -> str:
        """
        Execute an action via Stagehand primitives.
        
        All Stagehand calls are wrapped in weave.op for fine-grained tracing.
        Action history is recorded for Teacher analysis on failure.
        
        Returns:
            Observation string describing the result
        """
        action_lower = action.lower()
        
        try:
            if action_lower == "click":
                result = await self._stagehand_act(
                    f"Click on: {action_input}",
                    step_num
                )
                return f"Clicked on {action_input}"
            
            elif action_lower == "type":
                result = await self._stagehand_act(
                    f"Type: {action_input}",
                    step_num
                )
                return f"Typed: {action_input}"
            
            elif action_lower == "navigate":
                start_time = datetime.now()
                nav_action = StagehandAction(
                    action_type="navigate",
                    instruction=action_input,
                    step_number=step_num,
                )
                
                try:
                    await self.stagehand.sessions.navigate(id=self.session_id, url=action_input)
                    self.current_url = action_input
                    
                    nav_action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
                    nav_action.success = True
                    nav_action.result = f"Navigated to {action_input}"
                    self.action_history.append(nav_action)
                    
                    return nav_action.result
                except Exception as e:
                    nav_action.duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
                    nav_action.success = False
                    nav_action.error = str(e)
                    self.action_history.append(nav_action)
                    raise
            
            elif action_lower == "extract":
                result = await self._stagehand_extract(
                    action_input,
                    {"type": "object", "properties": {"result": {"type": "string"}}},
                    step_num
                )
                return f"Extracted: {result}"
            
            elif action_lower == "scroll":
                result = await self._stagehand_act(
                    f"Scroll {action_input}",
                    step_num
                )
                return f"Scrolled {action_input}"
            
            elif action_lower == "wait":
                # Simple wait with tracking
                wait_action = StagehandAction(
                    action_type="wait",
                    instruction=action_input,
                    step_number=step_num,
                )
                await asyncio.sleep(2)
                wait_action.success = True
                wait_action.result = f"Waited for: {action_input}"
                wait_action.duration_ms = 2000
                self.action_history.append(wait_action)
                return wait_action.result
            
            else:
                # Generic action via Stagehand act
                result = await self._stagehand_act(action_input, step_num)
                return f"Executed: {action_input}"
                
        except Exception as e:
            # Emit detailed reasoning to UI before raising
            await emit_error(
                self.session_id,
                f"Stagehand {action} failed: {str(e)[:80]}",
                action=action,
                action_input=action_input[:50],
                step=step_num
            )
            
            raise StagehandActionError(
                action=action,
                instruction=action_input,
                original_error=str(e),
            )
    
    def get_execution_trace(self) -> List[Dict[str, Any]]:
        """Get the full execution trace for debugging."""
        return [step.to_dict() for step in self.steps]
    
    def get_dom_snapshot(self) -> str:
        """Get the current DOM snapshot."""
        return self.current_dom
