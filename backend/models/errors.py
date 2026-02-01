"""
Custom Error Types for Vapor

Defines specialized exceptions that capture rich context for the Teacher to analyze.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime


@dataclass
class ApprenticeError(Exception):
    """
    Exception raised when the Apprentice (Student) fails to complete a task.
    
    Contains rich context for the Teacher to analyze:
    - The goal that was attempted
    - The reasoning chain before failure
    - The specific error message
    - A DOM snapshot for debugging
    - The action that was attempted
    - Stagehand action history for tracing the exact failure point
    
    This error serves as the input for Teacher intervention and
    Golden Pair generation.
    """
    
    goal: str
    last_reasoning: str
    error_message: str
    dom_snapshot: str
    attempted_action: Optional[str] = None
    step_number: int = 0
    url: str = ""
    timestamp: datetime = field(default_factory=datetime.now)
    reasoning_trace: List[Dict[str, Any]] = field(default_factory=list)
    action_history: List[Dict[str, Any]] = field(default_factory=list)  # Stagehand trace
    
    def __post_init__(self):
        # Initialize the base Exception with the error message
        super().__init__(self.error_message)
    
    def __str__(self) -> str:
        return (
            f"ApprenticeError at step {self.step_number}:\n"
            f"  Goal: {self.goal}\n"
            f"  Last Reasoning: {self.last_reasoning}\n"
            f"  Error: {self.error_message}\n"
            f"  Attempted Action: {self.attempted_action or 'N/A'}\n"
            f"  URL: {self.url}\n"
            f"  Action History: {len(self.action_history)} actions traced"
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization and Weave logging."""
        return {
            "goal": self.goal,
            "last_reasoning": self.last_reasoning,
            "error_message": self.error_message,
            "dom_snapshot": self.dom_snapshot,
            "attempted_action": self.attempted_action,
            "step_number": self.step_number,
            "url": self.url,
            "timestamp": self.timestamp.isoformat(),
            "reasoning_trace": self.reasoning_trace,
            "action_history": self.action_history,
        }
    
    def get_flawed_action(self) -> Optional[Dict[str, Any]]:
        """Get the last failed action from history for Teacher analysis."""
        for action in reversed(self.action_history):
            if not action.get("success", True):
                return action
        return None
    
    def get_action_history_formatted(self) -> str:
        """Format action history for LLM input."""
        if not self.action_history:
            return "No Stagehand actions recorded."
        
        lines = []
        for i, action in enumerate(self.action_history, 1):
            status = "✓" if action.get("success", True) else "✗ FAILED"
            action_type = action.get("action_type", "unknown")
            instruction = action.get("instruction", "")[:80]
            error = action.get("error", "")
            
            line = f"{i}. [{status}] {action_type}: {instruction}"
            if error:
                line += f"\n   Error: {error}"
            lines.append(line)
        
        return "\n".join(lines)
    
    def get_compact_context(self, max_dom_length: int = 5000) -> Dict[str, Any]:
        """
        Get a compact version of the error context for LLM input.
        
        Truncates the DOM snapshot to avoid token limits while preserving
        the most relevant information.
        """
        truncated_dom = self.dom_snapshot
        if len(truncated_dom) > max_dom_length:
            truncated_dom = truncated_dom[:max_dom_length] + "\n... [DOM truncated]"
        
        return {
            "goal": self.goal,
            "last_reasoning": self.last_reasoning,
            "error_message": self.error_message,
            "dom_snapshot": truncated_dom,
            "attempted_action": self.attempted_action,
            "step_number": self.step_number,
            "url": self.url,
            "action_history": self.get_action_history_formatted(),
            "flawed_action": self.get_flawed_action(),
        }


@dataclass
class StagehandActionError(Exception):
    """
    Exception for Stagehand-specific action failures.
    
    Wraps Stagehand errors with additional context about
    what action was being attempted.
    """
    
    action: str
    instruction: str
    original_error: str
    selector: Optional[str] = None
    
    def __post_init__(self):
        super().__init__(f"Stagehand action failed: {self.action} - {self.original_error}")
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "instruction": self.instruction,
            "original_error": self.original_error,
            "selector": self.selector,
        }


@dataclass  
class TeacherInterventionError(Exception):
    """
    Exception raised when the Teacher fails to provide a healing instruction.
    
    This is a critical error as it means the self-healing loop cannot continue.
    """
    
    original_apprentice_error: ApprenticeError
    teacher_error_message: str
    
    def __post_init__(self):
        super().__init__(f"Teacher intervention failed: {self.teacher_error_message}")
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_error": self.original_apprentice_error.to_dict(),
            "teacher_error": self.teacher_error_message,
        }
