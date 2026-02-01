"""
Vapor Weave Analytics - Deep Integration with W&B Weave

Provides:
1. Cost Tracking - Actual token costs from traces
2. Performance Analytics - Success rates, latency, step counts
3. Training Data Mining - Extract patterns from successful traces
4. Efficiency Insights - Compare Operator vs Optimizer interventions

Uses the Weave API to query and analyze trace data.
"""

import os
import weave
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
import json


# ============================================================================
# Configuration
# ============================================================================

# Cost per 1M tokens (approximate, based on OpenAI pricing)
COST_PER_1M_TOKENS = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o-mini-2024-07-18": {"input": 0.15, "output": 0.60},
    "o3-mini": {"input": 1.10, "output": 4.40},  # Approximate
    "ft:gpt-4o-mini": {"input": 0.30, "output": 1.20},  # Fine-tuned pricing
}

# Default to gpt-4o-mini pricing if model not found
DEFAULT_PRICING = {"input": 0.15, "output": 0.60}

WEAVE_PROJECT = "vapor-factory"


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class CostMetrics:
    """Token and cost metrics from traces."""
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    operator_cost_usd: float = 0.0  # gpt-4o-mini costs
    optimizer_cost_usd: float = 0.0  # o3-mini costs
    specialist_cost_usd: float = 0.0  # Fine-tuned model costs
    projected_savings_usd: float = 0.0  # If all were specialists
    savings_percentage: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PerformanceMetrics:
    """Performance analytics from traces."""
    total_tasks: int = 0
    successful_tasks: int = 0
    failed_tasks: int = 0
    success_rate: float = 0.0
    avg_steps_per_task: float = 0.0
    avg_latency_ms: float = 0.0
    optimizer_interventions: int = 0
    healing_success_rate: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TraceInsight:
    """Insight extracted from a trace for training."""
    trace_id: str
    task_goal: str
    url: str
    domain: str
    success: bool
    steps: List[Dict[str, Any]]
    optimizer_helped: bool
    lessons_applied: List[str]
    total_tokens: int
    cost_usd: float
    latency_ms: int
    created_at: str
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================================
# Cost Calculation
# ============================================================================

def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Calculate cost in USD for token usage."""
    # Find matching pricing
    pricing = DEFAULT_PRICING
    for model_prefix, model_pricing in COST_PER_1M_TOKENS.items():
        if model.startswith(model_prefix) or model_prefix in model:
            pricing = model_pricing
            break
    
    input_cost = (input_tokens / 1_000_000) * pricing["input"]
    output_cost = (output_tokens / 1_000_000) * pricing["output"]
    
    return round(input_cost + output_cost, 6)


def get_model_type(model: str) -> str:
    """Categorize model as operator, optimizer, or specialist."""
    if model.startswith("ft:"):
        return "specialist"
    elif "o3" in model or "o1" in model:
        return "optimizer"
    else:
        return "operator"


# ============================================================================
# Weave Client & Queries
# ============================================================================

_weave_client = None


def get_weave_client():
    """Get the Weave client for API queries."""
    global _weave_client
    if _weave_client is None:
        try:
            _weave_client = weave.init(WEAVE_PROJECT)
        except Exception as e:
            print(f"   ⚠️ Weave client initialization failed: {e}")
            return None
    return _weave_client


def query_recent_calls(
    hours: int = 24,
    op_name: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """
    Query recent Weave calls.
    
    Args:
        hours: Look back this many hours
        op_name: Filter by operation name (e.g., "execute", "reflect_and_heal")
        limit: Maximum calls to return
        
    Returns:
        List of call data dictionaries
    """
    try:
        client = get_weave_client()
        if not client:
            return []
        
        # Use weave's call query API
        # Note: This depends on the Weave SDK version
        calls = []
        
        # Try to get calls from the project
        # The exact API depends on weave version
        try:
            from weave.trace.weave_client import WeaveClient
            if hasattr(client, 'calls'):
                # Query calls
                call_iterator = client.calls(
                    filter={
                        "op_name": op_name if op_name else None,
                    },
                    limit=limit,
                )
                for call in call_iterator:
                    calls.append(_parse_call(call))
        except Exception as e:
            print(f"   ⚠️ Weave call query failed: {e}")
        
        return calls
        
    except Exception as e:
        print(f"   ⚠️ Weave query error: {e}")
        return []


def _parse_call(call) -> Dict[str, Any]:
    """Parse a Weave call object into a dictionary."""
    try:
        return {
            "id": getattr(call, 'id', str(call)),
            "op_name": getattr(call, 'op_name', 'unknown'),
            "started_at": str(getattr(call, 'started_at', '')),
            "ended_at": str(getattr(call, 'ended_at', '')),
            "inputs": getattr(call, 'inputs', {}),
            "output": getattr(call, 'output', None),
            "exception": getattr(call, 'exception', None),
            "summary": getattr(call, 'summary', {}),
        }
    except:
        return {"id": str(call), "op_name": "unknown"}


# ============================================================================
# Cost Analytics
# ============================================================================

# In-memory cost tracking (updated by @weave.op functions)
_session_costs: Dict[str, CostMetrics] = {}
_global_costs = CostMetrics()


def track_token_usage(
    session_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    """
    Track token usage for cost analytics.
    
    Called after each LLM call to accumulate costs.
    """
    global _global_costs
    
    cost = calculate_cost(model, input_tokens, output_tokens)
    model_type = get_model_type(model)
    
    # Update global costs
    _global_costs.total_input_tokens += input_tokens
    _global_costs.total_output_tokens += output_tokens
    _global_costs.total_cost_usd += cost
    
    if model_type == "operator":
        _global_costs.operator_cost_usd += cost
    elif model_type == "optimizer":
        _global_costs.optimizer_cost_usd += cost
    else:
        _global_costs.specialist_cost_usd += cost
    
    # Update session costs
    if session_id not in _session_costs:
        _session_costs[session_id] = CostMetrics()
    
    session = _session_costs[session_id]
    session.total_input_tokens += input_tokens
    session.total_output_tokens += output_tokens
    session.total_cost_usd += cost
    
    if model_type == "operator":
        session.operator_cost_usd += cost
    elif model_type == "optimizer":
        session.optimizer_cost_usd += cost
    else:
        session.specialist_cost_usd += cost


def get_cost_metrics(session_id: Optional[str] = None) -> CostMetrics:
    """Get cost metrics for a session or globally."""
    if session_id and session_id in _session_costs:
        metrics = _session_costs[session_id]
    else:
        metrics = _global_costs
    
    # Calculate projected savings
    # If all operator tasks used specialists instead
    total_tasks_cost = metrics.operator_cost_usd + metrics.optimizer_cost_usd
    if total_tasks_cost > 0:
        # Specialist would be ~10x cheaper than operator+optimizer combined
        specialist_equivalent = total_tasks_cost * 0.1
        metrics.projected_savings_usd = total_tasks_cost - specialist_equivalent
        metrics.savings_percentage = (metrics.projected_savings_usd / total_tasks_cost) * 100
    
    return metrics


def get_cost_comparison() -> Dict[str, Any]:
    """
    Get cost comparison between current approach and fully-optimized approach.
    
    Returns breakdown showing potential savings with specialists.
    """
    metrics = get_cost_metrics()
    
    # Current costs
    current_total = metrics.total_cost_usd
    
    # If we had specialists for everything
    # Specialists cost ~$0.02/task vs ~$4.50/task for o3-mini
    # Estimate based on token usage
    total_tokens = metrics.total_input_tokens + metrics.total_output_tokens
    specialist_cost_estimate = (total_tokens / 1_000_000) * 0.30  # ~$0.30/1M tokens
    
    savings = current_total - specialist_cost_estimate
    savings_pct = (savings / current_total * 100) if current_total > 0 else 0
    
    return {
        "current_approach": {
            "operator_cost": round(metrics.operator_cost_usd, 4),
            "optimizer_cost": round(metrics.optimizer_cost_usd, 4),
            "specialist_cost": round(metrics.specialist_cost_usd, 4),
            "total_cost": round(current_total, 4),
        },
        "with_specialists": {
            "estimated_cost": round(specialist_cost_estimate, 4),
            "savings_usd": round(savings, 4),
            "savings_percentage": round(savings_pct, 1),
        },
        "token_usage": {
            "input_tokens": metrics.total_input_tokens,
            "output_tokens": metrics.total_output_tokens,
            "total_tokens": total_tokens,
        },
    }


# ============================================================================
# Performance Analytics
# ============================================================================

# In-memory performance tracking
_performance_data: Dict[str, Any] = {
    "total_tasks": 0,
    "successful_tasks": 0,
    "failed_tasks": 0,
    "optimizer_interventions": 0,
    "healing_successes": 0,
    "total_steps": 0,
    "total_latency_ms": 0,
}


def track_task_completion(
    session_id: str,
    success: bool,
    steps: int,
    latency_ms: int,
    optimizer_helped: bool = False,
) -> None:
    """Track task completion for performance analytics."""
    _performance_data["total_tasks"] += 1
    _performance_data["total_steps"] += steps
    _performance_data["total_latency_ms"] += latency_ms
    
    if success:
        _performance_data["successful_tasks"] += 1
        if optimizer_helped:
            _performance_data["healing_successes"] += 1
    else:
        _performance_data["failed_tasks"] += 1
    
    if optimizer_helped:
        _performance_data["optimizer_interventions"] += 1


def get_performance_metrics() -> PerformanceMetrics:
    """Get aggregated performance metrics."""
    total = _performance_data["total_tasks"]
    
    if total == 0:
        return PerformanceMetrics()
    
    interventions = _performance_data["optimizer_interventions"]
    healing_successes = _performance_data["healing_successes"]
    
    return PerformanceMetrics(
        total_tasks=total,
        successful_tasks=_performance_data["successful_tasks"],
        failed_tasks=_performance_data["failed_tasks"],
        success_rate=(_performance_data["successful_tasks"] / total) * 100,
        avg_steps_per_task=_performance_data["total_steps"] / total,
        avg_latency_ms=_performance_data["total_latency_ms"] / total,
        optimizer_interventions=interventions,
        healing_success_rate=(healing_successes / interventions * 100) if interventions > 0 else 0,
    )


# ============================================================================
# Training Data Mining
# ============================================================================

def extract_successful_patterns(limit: int = 50) -> List[Dict[str, Any]]:
    """
    Extract patterns from successful traces for training.
    
    Looks for:
    - Tasks that succeeded after optimizer intervention
    - Efficient execution patterns
    - Common action sequences for domains
    """
    patterns = []
    
    # Query successful execution traces
    calls = query_recent_calls(hours=168, op_name="execute", limit=limit)  # Last week
    
    for call in calls:
        try:
            # Check if successful
            output = call.get("output", {})
            if not output or not output.get("success"):
                continue
            
            # Extract pattern
            inputs = call.get("inputs", {})
            summary = call.get("summary", {})
            
            pattern = {
                "goal": inputs.get("goal", ""),
                "steps_taken": len(output.get("steps", [])),
                "execution_time_ms": output.get("execution_time_ms", 0),
                "action_sequence": [s.get("action") for s in output.get("steps", [])],
                "reasoning_pattern": [s.get("thought", "")[:100] for s in output.get("steps", [])],
            }
            
            patterns.append(pattern)
            
        except Exception as e:
            continue
    
    return patterns


def get_optimizer_insights() -> Dict[str, Any]:
    """
    Get insights about Optimizer interventions for improving the system.
    
    Analyzes:
    - Common failure types
    - Most effective healing instructions
    - Domains that need more training
    """
    insights = {
        "common_failures": [],
        "effective_healings": [],
        "domains_needing_training": [],
    }
    
    # Query optimizer intervention traces
    calls = query_recent_calls(hours=168, op_name="reflect_and_heal", limit=100)
    
    failure_counts: Dict[str, int] = {}
    healing_successes: Dict[str, int] = {}
    domain_failures: Dict[str, int] = {}
    
    for call in calls:
        try:
            output = call.get("output", {})
            if not output:
                continue
            
            # Track failure types
            critique = output.get("critique", "")
            if critique:
                # Extract failure category
                failure_type = _categorize_failure(critique)
                failure_counts[failure_type] = failure_counts.get(failure_type, 0) + 1
            
            # Track healing effectiveness
            # (Would need to correlate with subsequent success)
            
        except Exception as e:
            continue
    
    # Sort and format insights
    insights["common_failures"] = sorted(
        [{"type": k, "count": v} for k, v in failure_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )[:10]
    
    return insights


def _categorize_failure(critique: str) -> str:
    """Categorize a failure based on critique text."""
    critique_lower = critique.lower()
    
    if "element not found" in critique_lower or "selector" in critique_lower:
        return "element_not_found"
    elif "timeout" in critique_lower or "loading" in critique_lower:
        return "timing_issue"
    elif "wrong element" in critique_lower or "incorrect" in critique_lower:
        return "wrong_target"
    elif "navigation" in critique_lower or "url" in critique_lower:
        return "navigation_error"
    elif "input" in critique_lower or "type" in critique_lower:
        return "input_error"
    else:
        return "other"


# ============================================================================
# API for Dashboard
# ============================================================================

def get_analytics_summary() -> Dict[str, Any]:
    """
    Get complete analytics summary for the dashboard.
    
    Combines cost, performance, and insight data.
    """
    cost_metrics = get_cost_metrics()
    perf_metrics = get_performance_metrics()
    cost_comparison = get_cost_comparison()
    
    return {
        "cost": cost_metrics.to_dict(),
        "performance": perf_metrics.to_dict(),
        "comparison": cost_comparison,
        "insights": {
            "optimizer_interventions": perf_metrics.optimizer_interventions,
            "healing_success_rate": perf_metrics.healing_success_rate,
        },
    }


# ============================================================================
# Initialization
# ============================================================================

def init_weave_analytics() -> bool:
    """Initialize Weave analytics on startup."""
    try:
        client = get_weave_client()
        if client:
            print("   ✓ Weave analytics initialized")
            return True
        return False
    except Exception as e:
        print(f"   ⚠️ Weave analytics init failed: {e}")
        return False
