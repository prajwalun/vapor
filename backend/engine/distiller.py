"""
Distiller Module for Vapor

Exports Golden Pairs to OpenAI JSONL format for fine-tuning.
Handles data transformation and file generation.
"""

import os
import json
import tempfile
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

import weave

# Import database functions
from db.storage import (
    get_golden_pairs,
    get_unexported_pairs,
    get_golden_pairs_count,
    mark_pairs_exported,
)


# System prompt for the fine-tuned model
# This prompt teaches the model to use Chain-of-Thought reasoning
FINE_TUNE_SYSTEM_PROMPT = """You are a web automation assistant that follows the ReAct pattern.
Given a goal and the current page state, you must:
1. Think step-by-step about what action to take
2. Consider potential pitfalls and common mistakes
3. Provide a specific, precise action instruction

Format your response as:
Thought: [Your reasoning about what to do, including what to avoid]
Action: [One of: click, type, navigate, extract, scroll, wait, done]
Action Input: [The specific instruction for the action]

Important guidelines:
- Be precise and specific in your action inputs
- Focus on the exact element to interact with
- Wait for dynamic content to load before interacting
- Verify elements are visible before clicking
- Use unique identifiers when available (data-testid, aria-label, specific text)"""


def golden_pair_to_training_example(pair: Dict[str, Any]) -> Dict[str, Any]:
    """
    Convert a Golden Pair to OpenAI fine-tuning format using Chain-of-Thought.
    
    The assistant message includes BOTH the critique (why it failed)
    and the correction (what to do instead). This teaches the model
    not just WHAT to do, but WHY the previous approach was wrong.
    
    Format:
    {
        "messages": [
            {"role": "system", "content": "..."},
            {"role": "user", "content": "..."},
            {"role": "assistant", "content": "Thought: [Critique + Reasoning]. Action: ..."}
        ]
    }
    
    Args:
        pair: Golden Pair dictionary from database
        
    Returns:
        OpenAI fine-tuning message format with Chain-of-Thought
    """
    # Truncate DOM to reasonable size for training
    dom_snapshot = pair.get('student_fail_dom', '')
    if len(dom_snapshot) > 3000:
        dom_snapshot = dom_snapshot[:3000] + "\n... [truncated]"
    
    # Get critique and healing info
    teacher_critique = pair.get('teacher_critique', '')
    teacher_healing = pair.get('teacher_healing_instruction', '')
    teacher_reasoning = pair.get('teacher_reasoning', '')
    teacher_fix = pair.get('teacher_fix', '')
    student_reasoning = pair.get('student_reasoning', '')
    
    # Build user message (the "State")
    # Include what the student was trying to do for context
    user_content = f"""Goal: {pair.get('task_goal', '')}

Current URL: {pair.get('url', '')}
Page Title: {pair.get('page_title', '')}

Available elements on the page:
{dom_snapshot}

What action should I take to achieve this goal?"""
    
    # Parse the teacher fix to extract action and action input
    if ':' in teacher_fix:
        parts = teacher_fix.split(':', 1)
        action = parts[0].strip()
        action_input = parts[1].strip()
    else:
        action = "click"
        action_input = teacher_fix
    
    # Build Chain-of-Thought assistant message
    # This teaches the model WHY previous approaches fail
    thought_parts = []
    
    # Include the critique if available (teaches what NOT to do)
    if teacher_critique:
        thought_parts.append(f"The previous approach failed because: {teacher_critique}")
    
    # Include the reasoning (teaches the correct mental model)
    if teacher_healing:
        thought_parts.append(f"To fix this: {teacher_healing}")
    elif teacher_reasoning:
        thought_parts.append(teacher_reasoning)
    else:
        thought_parts.append(f"Based on the goal and page state, I need to {teacher_fix}")
    
    thought = " ".join(thought_parts)
    
    assistant_content = f"""Thought: {thought}
Action: {action}
Action Input: {action_input}"""
    
    return {
        "messages": [
            {"role": "system", "content": FINE_TUNE_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": assistant_content},
        ]
    }


def pairs_to_jsonl(pairs: List[Dict[str, Any]]) -> str:
    """
    Convert a list of Golden Pairs to JSONL format.
    
    Args:
        pairs: List of Golden Pair dictionaries
        
    Returns:
        JSONL string (one JSON object per line)
    """
    lines = []
    for pair in pairs:
        example = golden_pair_to_training_example(pair)
        lines.append(json.dumps(example))
    return '\n'.join(lines)


@weave.op()
def export_training_data(
    domain: Optional[str] = None,
    min_pairs: int = 10,
    max_pairs: int = 100,
) -> Tuple[str, List[str], int]:
    """
    Export Golden Pairs as JSONL training data.
    
    Args:
        domain: Optional domain filter for domain-specific Specialist
        min_pairs: Minimum pairs required for export
        max_pairs: Maximum pairs to include
        
    Returns:
        Tuple of (jsonl_content, pair_ids, count)
        
    Raises:
        ValueError: If not enough pairs available
    """
    # Get unexported pairs
    pairs = get_unexported_pairs(limit=max_pairs)
    
    # Filter by domain if specified
    if domain:
        pairs = [p for p in pairs if p.get('domain') == domain]
    
    # Check minimum threshold
    if len(pairs) < min_pairs:
        raise ValueError(
            f"Not enough Golden Pairs for training. "
            f"Have {len(pairs)}, need at least {min_pairs}."
        )
    
    # Convert to JSONL
    jsonl_content = pairs_to_jsonl(pairs)
    pair_ids = [p['id'] for p in pairs]
    
    print(f"📦 Exported {len(pairs)} Golden Pairs to JSONL format")
    
    return jsonl_content, pair_ids, len(pairs)


def save_training_file(
    jsonl_content: str,
    filename: Optional[str] = None,
) -> Path:
    """
    Save JSONL training data to a file.
    
    Args:
        jsonl_content: The JSONL string content
        filename: Optional custom filename
        
    Returns:
        Path to the saved file
    """
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"vapor_training_{timestamp}.jsonl"
    
    # Save to a training_data directory
    output_dir = Path(__file__).parent.parent / "training_data"
    output_dir.mkdir(exist_ok=True)
    
    output_path = output_dir / filename
    with open(output_path, 'w') as f:
        f.write(jsonl_content)
    
    print(f"💾 Saved training data to {output_path}")
    
    return output_path


def create_temp_training_file(jsonl_content: str) -> str:
    """
    Create a temporary file with training data for upload.
    
    Args:
        jsonl_content: The JSONL string content
        
    Returns:
        Path to the temporary file
    """
    with tempfile.NamedTemporaryFile(
        mode='w',
        suffix='.jsonl',
        delete=False,
    ) as f:
        f.write(jsonl_content)
        return f.name


def validate_training_data(jsonl_content: str) -> Tuple[bool, List[str]]:
    """
    Validate JSONL training data format.
    
    Args:
        jsonl_content: The JSONL string content
        
    Returns:
        Tuple of (is_valid, list of error messages)
    """
    errors = []
    
    lines = jsonl_content.strip().split('\n')
    
    if len(lines) < 10:
        errors.append(f"Too few examples ({len(lines)}). OpenAI recommends at least 10.")
    
    for i, line in enumerate(lines):
        try:
            data = json.loads(line)
            
            # Check structure
            if 'messages' not in data:
                errors.append(f"Line {i+1}: Missing 'messages' key")
                continue
            
            messages = data['messages']
            
            # Check for required roles
            roles = [m.get('role') for m in messages]
            if 'system' not in roles:
                errors.append(f"Line {i+1}: Missing system message")
            if 'user' not in roles:
                errors.append(f"Line {i+1}: Missing user message")
            if 'assistant' not in roles:
                errors.append(f"Line {i+1}: Missing assistant message")
            
            # Check for empty content
            for j, msg in enumerate(messages):
                if not msg.get('content', '').strip():
                    errors.append(f"Line {i+1}, message {j+1}: Empty content")
                    
        except json.JSONDecodeError as e:
            errors.append(f"Line {i+1}: Invalid JSON - {str(e)}")
    
    is_valid = len(errors) == 0
    
    if is_valid:
        print(f"✓ Training data valid: {len(lines)} examples")
    else:
        print(f"⚠️ Training data has {len(errors)} issues")
    
    return is_valid, errors


def estimate_training_cost(num_examples: int, avg_tokens_per_example: int = 500) -> float:
    """
    Estimate fine-tuning cost.
    
    OpenAI charges ~$0.008 per 1K tokens for fine-tuning gpt-4o-mini.
    
    Args:
        num_examples: Number of training examples
        avg_tokens_per_example: Average tokens per example
        
    Returns:
        Estimated cost in USD
    """
    total_tokens = num_examples * avg_tokens_per_example
    # Fine-tuning cost: ~$0.008 per 1K tokens (3 epochs default)
    epochs = 3
    cost_per_1k = 0.008
    cost = (total_tokens / 1000) * cost_per_1k * epochs
    
    return round(cost, 2)


def get_training_stats() -> Dict[str, Any]:
    """
    Get statistics about available training data.
    
    Returns:
        Dictionary with training data statistics
    """
    total_pairs = get_golden_pairs_count()
    unexported_pairs = get_golden_pairs_count(unexported_only=True)
    
    # Get domain breakdown
    pairs = get_golden_pairs(limit=1000)
    domains = {}
    for pair in pairs:
        domain = pair.get('domain', 'unknown')
        domains[domain] = domains.get(domain, 0) + 1
    
    # Sort domains by count
    domain_counts = sorted(domains.items(), key=lambda x: x[1], reverse=True)
    
    return {
        'total_pairs': total_pairs,
        'unexported_pairs': unexported_pairs,
        'exported_pairs': total_pairs - unexported_pairs,
        'domains': dict(domain_counts[:10]),  # Top 10 domains
        'ready_for_training': unexported_pairs >= 25,
        'estimated_cost': estimate_training_cost(unexported_pairs),
    }
