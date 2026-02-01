"""
Golden Pair Models for Vapor

Defines the data structures for capturing (State + Action) training pairs
that will be used to fine-tune specialist models.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
import json
import hashlib


class ActionType(Enum):
    """Types of actions that can be performed."""
    CLICK = "click"
    TYPE = "type"
    NAVIGATE = "navigate"
    EXTRACT = "extract"
    SCROLL = "scroll"
    WAIT = "wait"
    CUSTOM = "custom"


@dataclass
class ReActStep:
    """
    A single step in the ReAct (Reason + Act) chain.
    
    Captures the explicit reasoning before an action,
    following the ReAct pattern for interpretability.
    """
    
    step_number: int
    reasoning: str  # The "Thought" - why this action is being taken
    action: str     # The "Action" - what action to perform
    action_input: str  # The specific instruction or selector
    observation: Optional[str] = None  # The result of the action
    success: bool = True
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_number": self.step_number,
            "reasoning": self.reasoning,
            "action": self.action,
            "action_input": self.action_input,
            "observation": self.observation,
            "success": self.success,
            "timestamp": self.timestamp.isoformat(),
        }
    
    def to_react_format(self) -> str:
        """Format as ReAct-style text for prompt construction."""
        parts = [
            f"Thought: {self.reasoning}",
            f"Action: {self.action}",
            f"Action Input: {self.action_input}",
        ]
        if self.observation:
            parts.append(f"Observation: {self.observation}")
        return "\n".join(parts)


@dataclass
class ErrorContext:
    """
    Context about an error that occurred during task execution.
    
    Used by the Teacher to understand what went wrong and
    generate corrective instructions.
    """
    
    goal: str
    last_reasoning: str
    error_message: str
    dom_snapshot: str
    attempted_action: Optional[str] = None
    step_number: int = 0
    url: str = ""
    reasoning_trace: List[ReActStep] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "last_reasoning": self.last_reasoning,
            "error_message": self.error_message,
            "dom_snapshot": self.dom_snapshot,
            "attempted_action": self.attempted_action,
            "step_number": self.step_number,
            "url": self.url,
            "reasoning_trace": [step.to_dict() for step in self.reasoning_trace],
        }
    
    @classmethod
    def from_apprentice_error(cls, error) -> "ErrorContext":
        """
        Create ErrorContext from an ApprenticeError.
        
        Args:
            error: An ApprenticeError instance (imported dynamically to avoid circular imports)
        """
        reasoning_trace = []
        for i, step_data in enumerate(error.reasoning_trace):
            reasoning_trace.append(ReActStep(
                step_number=step_data.get("step_number", i),
                reasoning=step_data.get("reasoning", ""),
                action=step_data.get("action", ""),
                action_input=step_data.get("action_input", ""),
                observation=step_data.get("observation"),
                success=step_data.get("success", True),
            ))
        
        return cls(
            goal=error.goal,
            last_reasoning=error.last_reasoning,
            error_message=error.error_message,
            dom_snapshot=error.dom_snapshot,
            attempted_action=error.attempted_action,
            step_number=error.step_number,
            url=error.url,
            reasoning_trace=reasoning_trace,
        )


@dataclass
class TeacherReflection:
    """
    The Teacher's analysis of what went wrong and how to fix it.
    
    Uses Chain-of-Thought format with explicit thought and action fields:
    - Thought (Critique): Why the student failed
    - Action (Healing): The corrected action to take
    - Lesson Learned: A permanent rule to prevent future mistakes
    
    This structure is used directly in the fine-tuning JSONL to teach
    the Student model not just WHAT to do, but WHY the previous approach failed.
    """
    
    critique: str  # Why did the student fail? (The "Thought")
    healing_instruction: str  # Natural language instruction to fix the error
    corrected_action: str  # The correct action that should have been taken
    corrected_action_input: str  # The correct input/selector
    reasoning: str  # The Teacher's full reasoning process
    confidence: float = 0.0  # 0.0 to 1.0
    error_category: str = ""  # Category: timing, selector, visibility, etc.
    lesson_learned: str = ""  # Permanent rule for the Student's system prompt
    flawed_step_number: int = 0  # Which step in the action history failed
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "critique": self.critique,
            "healing_instruction": self.healing_instruction,
            "corrected_action": self.corrected_action,
            "corrected_action_input": self.corrected_action_input,
            "reasoning": self.reasoning,
            "confidence": self.confidence,
            "error_category": self.error_category,
            "lesson_learned": self.lesson_learned,
            "flawed_step_number": self.flawed_step_number,
        }
    
    def to_chain_of_thought(self) -> str:
        """
        Format as Chain-of-Thought for fine-tuning.
        
        Returns a string that teaches the model WHY the previous approach
        failed and WHAT the correct action is.
        """
        thought = (
            f"The previous approach failed because: {self.critique} "
            f"To fix this, I should: {self.healing_instruction}"
        )
        lesson = f" Remember: {self.lesson_learned}" if self.lesson_learned else ""
        return (
            f"Thought: {thought}{lesson}\n"
            f"Action: {self.corrected_action}\n"
            f"Action Input: {self.corrected_action_input}"
        )


@dataclass
class GoldenPair:
    """
    A Golden Pair for fine-tuning: the (State, Action) training example.
    
    Captures:
    - State: The DOM/page state + goal + context
    - Action: The correct action (from Teacher's correction)
    
    These pairs are logged to Weave and accumulated until the
    fine-tuning threshold (25 pairs) is reached.
    """
    
    # Unique identifier
    id: str = field(default_factory=lambda: "")
    
    # State information
    url: str = ""
    goal: str = ""
    dom_snapshot: str = ""
    page_title: str = ""
    
    # The incorrect action (for learning what NOT to do)
    incorrect_reasoning: str = ""
    incorrect_action: str = ""
    incorrect_action_input: str = ""
    
    # The correct action (for learning what TO do)
    correct_reasoning: str = ""
    correct_action: str = ""
    correct_action_input: str = ""
    
    # Teacher's analysis
    critique: str = ""
    healing_instruction: str = ""
    
    # Metadata
    session_id: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    source: str = "teacher_correction"  # Could be "teacher_correction", "human_annotation", etc.
    domain: str = ""  # e.g., "login", "checkout", "search"
    
    def __post_init__(self):
        if not self.id:
            # Generate a unique ID based on content hash
            content = f"{self.url}{self.goal}{self.correct_action}{self.correct_action_input}"
            self.id = hashlib.sha256(content.encode()).hexdigest()[:16]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Weave logging and storage."""
        return {
            "id": self.id,
            "url": self.url,
            "goal": self.goal,
            "dom_snapshot": self.dom_snapshot,
            "page_title": self.page_title,
            "incorrect_reasoning": self.incorrect_reasoning,
            "incorrect_action": self.incorrect_action,
            "incorrect_action_input": self.incorrect_action_input,
            "correct_reasoning": self.correct_reasoning,
            "correct_action": self.correct_action,
            "correct_action_input": self.correct_action_input,
            "critique": self.critique,
            "healing_instruction": self.healing_instruction,
            "session_id": self.session_id,
            "created_at": self.created_at.isoformat(),
            "source": self.source,
            "domain": self.domain,
        }
    
    def to_training_example(self) -> Dict[str, str]:
        """
        Convert to OpenAI fine-tuning format.
        
        Returns a messages array for fine-tuning gpt-4o-mini.
        """
        system_prompt = (
            "You are a web automation assistant that follows the ReAct pattern. "
            "Given a goal and the current page state, reason about what action to take, "
            "then specify the action clearly."
        )
        
        # Truncate DOM for training (keep it focused)
        dom_preview = self.dom_snapshot[:3000] if len(self.dom_snapshot) > 3000 else self.dom_snapshot
        
        user_message = (
            f"Goal: {self.goal}\n\n"
            f"Current URL: {self.url}\n"
            f"Page Title: {self.page_title}\n\n"
            f"DOM State:\n{dom_preview}\n\n"
            f"What action should I take to achieve this goal?"
        )
        
        assistant_message = (
            f"Thought: {self.correct_reasoning}\n"
            f"Action: {self.correct_action}\n"
            f"Action Input: {self.correct_action_input}"
        )
        
        return {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": assistant_message},
            ]
        }
    
    def to_jsonl_line(self) -> str:
        """Convert to JSONL format for OpenAI fine-tuning."""
        return json.dumps(self.to_training_example())
    
    def is_valid(self) -> tuple[bool, str]:
        """
        Validate that this Golden Pair is clean and complete for training.
        
        A valid Golden Pair must have:
        1. DOM state (at least 100 chars to be meaningful)
        2. The failed action that was attempted
        3. The Teacher's correction
        4. The goal
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        errors = []
        
        # Must have DOM state
        if not self.dom_snapshot or len(self.dom_snapshot) < 100:
            errors.append("DOM snapshot missing or too short (min 100 chars)")
        
        # Must have goal
        if not self.goal or len(self.goal) < 5:
            errors.append("Goal missing or too short")
        
        # Must have the failed action
        if not self.incorrect_action:
            errors.append("Failed action not recorded")
        
        # Must have Teacher's correction
        if not self.correct_action or not self.correct_action_input:
            errors.append("Teacher correction incomplete")
        
        # Must have critique (explains why it failed)
        if not self.critique or len(self.critique) < 10:
            errors.append("Critique missing or too short")
        
        if errors:
            return False, "; ".join(errors)
        
        return True, ""
    
    def get_quality_score(self) -> float:
        """
        Calculate a quality score for this Golden Pair (0.0 to 1.0).
        
        Higher scores indicate better training examples.
        """
        score = 0.0
        
        # DOM quality (0-0.25)
        if self.dom_snapshot:
            dom_len = len(self.dom_snapshot)
            if dom_len >= 500:
                score += 0.25
            elif dom_len >= 200:
                score += 0.15
            elif dom_len >= 100:
                score += 0.10
        
        # Goal clarity (0-0.15)
        if self.goal and len(self.goal) >= 10:
            score += 0.15
        
        # Critique quality (0-0.2)
        if self.critique:
            if len(self.critique) >= 50:
                score += 0.2
            elif len(self.critique) >= 20:
                score += 0.1
        
        # Correction completeness (0-0.25)
        if self.correct_action and self.correct_action_input:
            score += 0.15
            if len(self.correct_action_input) >= 10:
                score += 0.1
        
        # Has healing instruction (0-0.15)
        if self.healing_instruction and len(self.healing_instruction) >= 10:
            score += 0.15
        
        return min(1.0, score)
    
    @classmethod
    def from_error_and_reflection(
        cls,
        error_context: ErrorContext,
        reflection: TeacherReflection,
        session_id: str = "",
        page_title: str = "",
    ) -> "GoldenPair":
        """
        Create a GoldenPair from an error context and teacher reflection.
        
        This is the main factory method used during the distillation process.
        """
        return cls(
            url=error_context.url,
            goal=error_context.goal,
            dom_snapshot=error_context.dom_snapshot,
            page_title=page_title,
            incorrect_reasoning=error_context.last_reasoning,
            incorrect_action=error_context.attempted_action or "",
            incorrect_action_input="",  # Could be extracted from the trace
            correct_reasoning=reflection.reasoning,
            correct_action=reflection.corrected_action,
            correct_action_input=reflection.corrected_action_input,
            critique=reflection.critique,
            healing_instruction=reflection.healing_instruction,
            session_id=session_id,
            source="teacher_correction",
        )
