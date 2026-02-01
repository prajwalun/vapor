"""
Optimizer (Teacher) Agent for Vapor

The Optimizer uses gpt-4o to analyze Operator failures and provide
corrective guidance. It serves as the "Validator/Reflector" in the
Evaluator-Optimizer pattern.

GPT-4O is used because:
- Fast response times (2-3s vs 15-30s for o3-mini)
- Excellent instruction-following for browser automation
- Same API format as gpt-4o-mini for easy distillation
- No timeout issues with Browserbase sessions

The Optimizer produces:
1. Critique: Why the operator failed
2. Healing Instruction: A revised prompt to fix the error
3. Golden Pair: A (State, Action) training example for fine-tuning
"""

import os
import json
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
from datetime import datetime

import weave
from openai import AsyncOpenAI

from models.errors import ApprenticeError, TeacherInterventionError
from models.golden_pair import (
    GoldenPair,
    TeacherReflection,
    ErrorContext,
)
from engine.broadcaster import emit_teacher, emit_system, emit_critique, emit_healing


# Teacher system prompt for reflection and healing
TEACHER_SYSTEM_PROMPT = """You are an expert web automation optimizer analyzing a failed automation attempt.

Your job is to:
1. UNDERSTAND what the operator was trying to do
2. ANALYZE why the action failed
3. PROVIDE a corrected action that will succeed

You have deep knowledge of:
- Web DOM structures and common UI patterns
- CSS selectors and element identification
- Common automation pitfalls (wrong element, timing issues, dynamic content)
- How to write clear, specific action instructions

Be precise and actionable in your corrections. The operator needs concrete guidance."""


TEACHER_REFLECTION_PROMPT = """The Operator was trying to accomplish this goal but failed.

## Goal
{goal}

## Current Page URL
{url}

## Operator's Last Reasoning
{last_reasoning}

## Action Attempted
{attempted_action}

## Error That Occurred
{error_message}

## Stagehand Action History (Trace of Web Interactions)
{action_history}

## Flawed Action (The Exact Step That Failed)
{flawed_action}

## DOM Snapshot (Available Elements)
{dom_snapshot}

## Operator's Full Reasoning Trace
{reasoning_trace}

---

Analyze this failure using the Stagehand action history to identify the EXACT flawed step.

Provide your response in the following JSON format:

```json
{{
    "critique": "Explain specifically why the operator's action failed. Reference the exact flawed step from the action history.",
    "root_cause": "The underlying reason for the failure (e.g., 'wrong element targeted', 'element not visible', 'timing issue', 'ambiguous instruction')",
    "flawed_step_number": 3,
    "corrected_reasoning": "The correct thought process the operator should have followed",
    "corrected_action": "The type of action to take (click, type, navigate, etc.)",
    "corrected_action_input": "The specific, precise instruction that will work (be very specific about which element)",
    "healing_instruction": "A natural language instruction the operator can follow to succeed. This should be a clear, revised prompt.",
    "lesson_learned": "A concise rule the operator should remember to avoid this mistake in the future (e.g., 'Always wait for loading overlays to disappear before clicking')",
    "confidence": 0.95,
    "additional_context": "Any other observations that might help"
}}
```

IMPORTANT: The "lesson_learned" field should be a permanent rule the operator can add to its system prompt.

Respond ONLY with the JSON object, no other text."""


# Efficiency analysis prompt for successful but potentially inefficient executions
EFFICIENCY_ANALYSIS_PROMPT = """You are an expert web automation analyst. The Operator successfully completed a task, but you need to evaluate if it was done efficiently.

## Goal
{goal}

## URL
{url}

## Operator's Execution (Steps Taken)
{execution_steps}

## Total Steps: {step_count}
## Execution Time: {execution_time_ms}ms

---

Analyze this execution for efficiency. Consider:
1. Were there unnecessary steps? (e.g., clicking then waiting when a direct action would work)
2. Could multiple actions be combined?
3. Was there redundant navigation or backtracking?
4. Were there better/shorter CSS selectors or element targeting strategies?

Provide your response in the following JSON format:

```json
{{
    "is_efficient": true/false,
    "current_steps": {step_count},
    "optimal_steps": <your estimate of minimum steps needed>,
    "efficiency_score": 0.0-1.0,
    "inefficiencies": [
        "Description of inefficiency 1",
        "Description of inefficiency 2"
    ],
    "optimal_approach": "Describe the most efficient way to accomplish this task",
    "optimization_tips": [
        "Specific tip 1 to make this faster",
        "Specific tip 2"
    ],
    "should_generate_training_pair": true/false
}}
```

Rules:
- If the operator took less than or equal to the optimal number of steps, set is_efficient=true
- Only set should_generate_training_pair=true if there's a clear opportunity for improvement (efficiency_score < 0.7)
- Be generous - small inefficiencies (1-2 extra steps) are acceptable

Respond ONLY with the JSON object, no other text."""


@dataclass
class TeacherConfig:
    """Configuration for the Optimizer agent."""
    
    model: str = "gpt-4o"  # Use gpt-4o for fast, capable reasoning
    temperature: float = 0.3  # Lower temperature for more focused responses
    max_tokens: int = 4096
    verbose: bool = True


class Teacher:
    """
    The Teacher (Oracle) agent using o3-mini with high reasoning.
    
    Analyzes Student failures and provides:
    1. Critique: Detailed analysis of why the action failed
    2. Healing Instruction: A revised natural language prompt
    3. Golden Pair: A training example for fine-tuning
    
    The Teacher's corrections serve as "soft targets" for future training,
    capturing expert knowledge in a format suitable for distillation.
    
    Usage:
        teacher = Teacher()
        
        try:
            result = await apprentice.execute(goal)
        except ApprenticeError as error:
            reflection = await teacher.reflect_and_heal(error)
            golden_pair = teacher.create_golden_pair(error, reflection)
            
            # Log to Weave for fine-tuning
            weave.log({"golden_pair": golden_pair.to_dict()})
    """
    
    def __init__(self, config: Optional[TeacherConfig] = None):
        """
        Initialize the Teacher agent.
        
        Args:
            config: Optional configuration for the agent
        """
        self.config = config or TeacherConfig()
        
        # Initialize OpenAI client
        self.openai_client = AsyncOpenAI(
            api_key=os.getenv("OPENAI_API_KEY")
        )
        
        # Track corrections for analytics
        self.correction_count = 0
        self.golden_pairs_generated = 0
        
        if self.config.verbose:
            print(f"🧑‍🏫 Optimizer initialized with {self.config.model} (temperature: {self.config.temperature})")
    
    @weave.op()
    async def reflect_and_heal(
        self,
        error: ApprenticeError,
        session_id: str = "",
    ) -> Tuple[TeacherReflection, GoldenPair]:
        """
        Analyze a Student failure and produce a correction with Golden Pair.
        
        This is the main entry point for Teacher intervention. It:
        1. Analyzes why the Student failed
        2. Generates a corrective instruction
        3. Creates a Golden Pair for fine-tuning
        
        Args:
            error: The ApprenticeError from the failed Student attempt
            session_id: Optional session ID for tracking
            
        Returns:
            Tuple of (TeacherReflection, GoldenPair)
            
        Raises:
            TeacherInterventionError: If the Teacher cannot provide a correction
        """
        if self.config.verbose:
            print(f"\n🧑‍🏫 Teacher analyzing failure...")
            print(f"   Goal: {error.goal}")
            print(f"   Error: {error.error_message[:100]}...")
        
        # Emit Teacher intervention event
        await emit_teacher(
            session_id,
            f"Analyzing failure at step {error.step_number}...",
            error_type=error.error_message[:50]
        )
        
        try:
            # Emit reasoning event
            await emit_teacher(session_id, "Applying high-reasoning analysis...")
            
            # Get the Teacher's reflection
            reflection = await self._generate_reflection(error)
            
            # Emit the critique in RED (special event type)
            await emit_critique(
                session_id,
                f"CRITIQUE: {reflection.critique}",
                confidence=reflection.confidence,
                error_category=reflection.error_category
            )
            
            if self.config.verbose:
                print(f"\n📋 Teacher's Analysis:")
                print(f"   Critique: {reflection.critique[:100]}...")
                print(f"   Correction: {reflection.corrected_action}: {reflection.corrected_action_input[:50]}...")
                print(f"   Confidence: {reflection.confidence:.2f}")
            
            # Emit healing instruction in CYAN (special event type)
            await emit_healing(
                session_id,
                f"HEALING: {reflection.healing_instruction}",
                action=reflection.corrected_action,
                action_input=reflection.corrected_action_input
            )
            
            # Create the Golden Pair
            error_context = ErrorContext.from_apprentice_error(error)
            golden_pair = GoldenPair.from_error_and_reflection(
                error_context=error_context,
                reflection=reflection,
                session_id=session_id,
            )
            
            # Update counters
            self.correction_count += 1
            self.golden_pairs_generated += 1
            
            # Emit Golden Pair event
            await emit_system(
                session_id,
                f"Golden Pair captured (Total: {self.golden_pairs_generated})",
                pair_id=golden_pair.id
            )
            
            if self.config.verbose:
                print(f"\n💎 Golden Pair created (ID: {golden_pair.id})")
                print(f"   Total pairs generated: {self.golden_pairs_generated}")
            
            return reflection, golden_pair
            
        except Exception as e:
            raise TeacherInterventionError(
                original_apprentice_error=error,
                teacher_error_message=str(e),
            )
    
    @weave.op()
    async def _generate_reflection(self, error: ApprenticeError) -> TeacherReflection:
        """
        Generate the Teacher's reflection using o3-mini.
        
        Uses high reasoning effort for thorough analysis.
        Includes Stagehand action history for precise failure identification.
        """
        # Get compact context (truncated DOM + action history)
        compact_context = error.get_compact_context(max_dom_length=4000)
        
        # Format the reasoning trace
        reasoning_trace = ""
        for i, step in enumerate(error.reasoning_trace):
            reasoning_trace += f"\nStep {i+1}:\n"
            reasoning_trace += f"  Thought: {step.get('reasoning', 'N/A')}\n"
            reasoning_trace += f"  Action: {step.get('action', 'N/A')}\n"
            reasoning_trace += f"  Input: {step.get('action_input', 'N/A')}\n"
            reasoning_trace += f"  Result: {step.get('observation', 'N/A')}\n"
        
        if not reasoning_trace:
            reasoning_trace = "No previous steps recorded."
        
        # Get formatted action history and flawed action
        action_history = compact_context.get("action_history", "No Stagehand actions recorded.")
        flawed_action = compact_context.get("flawed_action")
        flawed_action_str = str(flawed_action) if flawed_action else "Could not identify specific flawed action."
        
        # Build the reflection prompt
        user_message = TEACHER_REFLECTION_PROMPT.format(
            goal=compact_context["goal"],
            url=compact_context["url"],
            last_reasoning=compact_context["last_reasoning"],
            attempted_action=compact_context["attempted_action"] or "Unknown",
            error_message=compact_context["error_message"],
            action_history=action_history,
            flawed_action=flawed_action_str,
            dom_snapshot=compact_context["dom_snapshot"],
            reasoning_trace=reasoning_trace,
        )
        
        # Call gpt-4o for fast, high-quality analysis
        response = await self.openai_client.chat.completions.create(
            model=self.config.model,
            messages=[
                {"role": "system", "content": TEACHER_SYSTEM_PROMPT},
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
                input_tokens = getattr(response.usage, 'prompt_tokens', 0) or 0
                output_tokens = getattr(response.usage, 'completion_tokens', 0) or 0
                if isinstance(input_tokens, (list, tuple)):
                    input_tokens = sum(input_tokens) if input_tokens else 0
                if isinstance(output_tokens, (list, tuple)):
                    output_tokens = sum(output_tokens) if output_tokens else 0
                if input_tokens > 0 or output_tokens > 0:
                    track_token_usage(
                        session_id=self.session_id,
                        model=self.config.model,
                        input_tokens=int(input_tokens),
                        output_tokens=int(output_tokens),
                    )
            except Exception:
                pass  # Analytics are optional
        
        # Parse the response
        content = response.choices[0].message.content or ""
        return self._parse_reflection_response(content)
    
    def _parse_reflection_response(self, content: str) -> TeacherReflection:
        """
        Parse the JSON response from the Teacher.
        
        Handles markdown code blocks and raw JSON.
        Extracts lesson_learned for immediate retry improvement.
        """
        # Remove markdown code blocks if present
        content = content.strip()
        if content.startswith("```"):
            # Find the actual JSON content
            lines = content.split("\n")
            json_lines = []
            in_json = False
            for line in lines:
                if line.strip().startswith("```") and not in_json:
                    in_json = True
                    continue
                elif line.strip() == "```":
                    break
                elif in_json:
                    json_lines.append(line)
            content = "\n".join(json_lines)
        
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            # Try to extract JSON from the content
            import re
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                data = json.loads(json_match.group())
            else:
                # Return a default reflection if parsing fails
                return TeacherReflection(
                    critique="Could not parse Teacher response",
                    healing_instruction="Please retry the action more carefully",
                    corrected_action="click",
                    corrected_action_input="the target element",
                    reasoning="Parsing error occurred",
                    confidence=0.3,
                    lesson_learned="Be more careful and precise with element selection",
                )
        
        # Extract error category from root_cause if not explicitly provided
        root_cause = data.get("root_cause", "").lower()
        error_category = ""
        if "timing" in root_cause or "wait" in root_cause:
            error_category = "timing"
        elif "selector" in root_cause or "element" in root_cause or "wrong" in root_cause:
            error_category = "selector"
        elif "visible" in root_cause or "hidden" in root_cause:
            error_category = "visibility"
        elif "input" in root_cause or "type" in root_cause:
            error_category = "input"
        else:
            error_category = "other"
        
        return TeacherReflection(
            critique=data.get("critique", ""),
            healing_instruction=data.get("healing_instruction", ""),
            corrected_action=data.get("corrected_action", "click"),
            corrected_action_input=data.get("corrected_action_input", ""),
            reasoning=data.get("corrected_reasoning", ""),
            confidence=float(data.get("confidence", 0.8)),
            error_category=error_category,
            lesson_learned=data.get("lesson_learned", ""),
            flawed_step_number=int(data.get("flawed_step_number", 0)),
        )
    
    @weave.op()
    async def generate_healing_instruction(
        self,
        error: ApprenticeError,
    ) -> str:
        """
        Generate just a healing instruction for immediate retry.
        
        This is a lighter-weight operation when you don't need
        a full reflection or Golden Pair.
        
        Args:
            error: The ApprenticeError to heal
            
        Returns:
            A natural language instruction for the Student to retry
        """
        reflection, _ = await self.reflect_and_heal(error)
        return reflection.healing_instruction
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about Teacher interventions."""
        return {
            "correction_count": self.correction_count,
            "golden_pairs_generated": self.golden_pairs_generated,
            "model": self.config.model,
            "reasoning_effort": self.config.reasoning_effort,
        }
    
    @weave.op()
    async def analyze_efficiency(
        self,
        goal: str,
        url: str,
        execution_result: Any,
        session_id: str = "",
    ) -> Optional[Dict[str, Any]]:
        """
        Analyze a successful execution for efficiency.
        
        This is called AFTER a task succeeds to check if the Student
        could have done it more efficiently. If there's significant room
        for improvement, generates an optimization training pair.
        
        Args:
            goal: The task goal that was accomplished
            url: The URL where the task was performed
            execution_result: The ExecutionResult from the Apprentice
            session_id: For SSE broadcasting
            
        Returns:
            None if efficient, or an optimization analysis dict if improvements possible
        """
        if not hasattr(execution_result, 'steps') or not execution_result.steps:
            return None
        
        # Format execution steps for analysis
        execution_steps = []
        for i, step in enumerate(execution_result.steps, 1):
            step_desc = f"Step {i}: {step.thought[:100]}... -> {step.action}({step.action_input[:50]}...)"
            execution_steps.append(step_desc)
        
        execution_steps_text = "\n".join(execution_steps)
        step_count = len(execution_result.steps)
        execution_time = getattr(execution_result, 'execution_time_ms', 0)
        
        # Skip efficiency analysis for very simple tasks (≤2 steps)
        if step_count <= 2:
            if self.config.verbose:
                print(f"   ✓ Skipping efficiency analysis (only {step_count} steps)")
            return None
        
        # Build the prompt
        prompt = EFFICIENCY_ANALYSIS_PROMPT.format(
            goal=goal,
            url=url,
            execution_steps=execution_steps_text,
            step_count=step_count,
            execution_time_ms=execution_time,
        )
        
        try:
            if self.config.verbose:
                print(f"\n🔍 Analyzing execution efficiency ({step_count} steps)...")
            
            # Call gpt-4o for efficiency analysis
            response = await self.openai_client.chat.completions.create(
                model=self.config.model,
                messages=[
                    {"role": "system", "content": "You are an expert web automation efficiency analyst."},
                    {"role": "user", "content": prompt},
                ],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            
            # Track token usage for cost analytics
            if response.usage:
                try:
                    from engine.weave_analytics import track_token_usage
                    input_tokens = getattr(response.usage, 'prompt_tokens', 0) or 0
                    output_tokens = getattr(response.usage, 'completion_tokens', 0) or 0
                    if isinstance(input_tokens, (list, tuple)):
                        input_tokens = sum(input_tokens) if input_tokens else 0
                    if isinstance(output_tokens, (list, tuple)):
                        output_tokens = sum(output_tokens) if output_tokens else 0
                    if input_tokens > 0 or output_tokens > 0:
                        track_token_usage(
                            session_id=session_id,
                            model=self.config.model,
                            input_tokens=int(input_tokens),
                            output_tokens=int(output_tokens),
                        )
                except Exception:
                    pass  # Analytics are optional
            
            content = response.choices[0].message.content
            
            # Parse the response
            analysis = self._parse_efficiency_response(content)
            
            if analysis:
                efficiency_score = analysis.get("efficiency_score", 1.0)
                is_efficient = analysis.get("is_efficient", True)
                optimal_steps = analysis.get("optimal_steps", step_count)
                
                if self.config.verbose:
                    print(f"   📊 Efficiency Score: {efficiency_score:.0%}")
                    print(f"   📊 Steps: {step_count} actual vs {optimal_steps} optimal")
                
                # Emit efficiency analysis to UI
                if session_id:
                    from engine.broadcaster import emit_system
                    if not is_efficient and analysis.get("should_generate_training_pair"):
                        await emit_system(
                            session_id,
                            f"Efficiency analysis: {step_count} steps could be {optimal_steps} steps ({efficiency_score:.0%} efficient)",
                            efficiency_score=efficiency_score,
                            current_steps=step_count,
                            optimal_steps=optimal_steps,
                            optimization_tips=analysis.get("optimization_tips", []),
                            generating_optimization_pair=True,
                        )
                        print(f"   📝 Generating optimization training pair...")
                    else:
                        await emit_system(
                            session_id,
                            f"Efficiency OK: {efficiency_score:.0%} efficient ({step_count} steps)",
                            efficiency_score=efficiency_score,
                            is_efficient=True,
                        )
                
                return analysis if not is_efficient else None
                
        except Exception as e:
            if self.config.verbose:
                print(f"   ⚠️ Efficiency analysis failed: {e}")
            return None
        
        return None
    
    def _parse_efficiency_response(self, content: str) -> Optional[Dict[str, Any]]:
        """Parse the efficiency analysis JSON response."""
        try:
            # Extract JSON from response
            import re
            json_match = re.search(r'\{[\s\S]*\}', content)
            if json_match:
                return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass
        return None
    
    async def generate_optimization_pair(
        self,
        goal: str,
        url: str,
        student_steps: list,
        efficiency_analysis: Dict[str, Any],
        session_id: str = "",
    ) -> Optional[Dict[str, Any]]:
        """
        Generate an optimization training pair based on efficiency analysis.
        
        This creates a training example that teaches the Student
        to be more efficient, even though the original task succeeded.
        
        Args:
            goal: The task goal
            url: The URL
            student_steps: The steps the Student took
            efficiency_analysis: The analysis from analyze_efficiency
            session_id: For SSE broadcasting
            
        Returns:
            An optimization pair dict suitable for training
        """
        if not efficiency_analysis.get("should_generate_training_pair"):
            return None
        
        optimal_approach = efficiency_analysis.get("optimal_approach", "")
        optimization_tips = efficiency_analysis.get("optimization_tips", [])
        
        # Create an optimization training pair
        optimization_pair = {
            "id": f"opt_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "type": "optimization",  # Distinct from error-based "golden" pairs
            "goal": goal,
            "url": url,
            "student_steps_count": len(student_steps),
            "optimal_steps_count": efficiency_analysis.get("optimal_steps", len(student_steps)),
            "efficiency_score": efficiency_analysis.get("efficiency_score", 0.0),
            "optimal_approach": optimal_approach,
            "optimization_tips": optimization_tips,
            "inefficiencies": efficiency_analysis.get("inefficiencies", []),
            "created_at": datetime.now().isoformat(),
            # Training format
            "training_example": {
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an efficient web automation agent. Complete tasks in the minimum number of steps."
                    },
                    {
                        "role": "user", 
                        "content": f"Goal: {goal}\nURL: {url}\n\nComplete this task efficiently."
                    },
                    {
                        "role": "assistant",
                        "content": f"Thought: {optimal_approach}\n\nOptimization tips:\n" + "\n".join(f"- {tip}" for tip in optimization_tips)
                    }
                ]
            }
        }
        
        if self.config.verbose:
            print(f"   ✨ Generated optimization pair: {optimization_pair['id']}")
            print(f"      Potential improvement: {len(student_steps)} → {efficiency_analysis.get('optimal_steps', '?')} steps")
        
        # Emit to UI
        if session_id:
            from engine.broadcaster import emit_system
            await emit_system(
                session_id,
                f"Optimization pair generated: {len(student_steps)} → {efficiency_analysis.get('optimal_steps', '?')} steps",
                pair_id=optimization_pair["id"],
                pair_type="optimization",
                efficiency_gain=len(student_steps) - efficiency_analysis.get("optimal_steps", len(student_steps)),
            )
        
        return optimization_pair


# Convenience function for quick reflection
@weave.op()
async def reflect_on_error(error: ApprenticeError) -> Tuple[TeacherReflection, GoldenPair]:
    """
    Quick helper to get a Teacher reflection on an error.
    
    Creates a temporary Teacher instance and generates reflection.
    For production use, prefer creating a persistent Teacher instance.
    """
    teacher = Teacher()
    return await teacher.reflect_and_heal(error)
