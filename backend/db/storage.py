"""
Vapor Storage Module

SQLite-based persistence for Golden Pairs and Specialist Registry.
Provides functions for saving, retrieving, and managing training data.
"""

import os
import sqlite3
import json
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime
from contextlib import contextmanager
from urllib.parse import urlparse

# Database file location
DB_DIR = Path(__file__).parent
DB_PATH = DB_DIR / "vapor.db"
SCHEMA_PATH = DB_DIR / "models.sql"


@contextmanager
def get_db_connection():
    """Context manager for database connections."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row  # Enable dict-like access
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def init_database() -> None:
    """
    Initialize the SQLite database with schema.
    
    Creates tables if they don't exist.
    Safe to call multiple times.
    """
    # Read schema file
    with open(SCHEMA_PATH, 'r') as f:
        schema = f.read()
    
    # Execute schema
    with get_db_connection() as conn:
        conn.executescript(schema)
        
        # Run migrations for existing databases
        _run_migrations(conn)
    
    print(f"✓ Database initialized at {DB_PATH}")


def _run_migrations(conn) -> None:
    """
    Run database migrations for schema updates.
    
    Adds new columns to existing tables if they don't exist.
    Safe to run multiple times.
    """
    # Get existing columns in golden_pairs table
    cursor = conn.execute("PRAGMA table_info(golden_pairs)")
    existing_columns = {row[1] for row in cursor.fetchall()}
    
    # Migration 1: Add lesson_learned column if missing
    if "lesson_learned" not in existing_columns:
        conn.execute("ALTER TABLE golden_pairs ADD COLUMN lesson_learned TEXT")
        print("   ✓ Migration: Added lesson_learned column to golden_pairs")


def extract_domain(url: str) -> str:
    """Extract domain from URL for Specialist routing."""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        # Remove 'www.' prefix if present
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain
    except Exception:
        return ""


def get_base_domain(domain: str) -> str:
    """
    Extract the base domain for matching.
    
    Examples:
        en.wikipedia.org -> wikipedia.org
        www.wikipedia.org -> wikipedia.org
        news.ycombinator.com -> ycombinator.com
        github.com -> github.com
    """
    parts = domain.split('.')
    if len(parts) >= 2:
        # Return last two parts (domain.tld)
        return '.'.join(parts[-2:])
    return domain


def find_specialist_domains(domain: str) -> List[str]:
    """
    Find all possible domain variations to check for specialists.
    
    Given 'www.wikipedia.org', returns:
    - wikipedia.org
    - en.wikipedia.org
    - www.wikipedia.org
    etc.
    """
    # Remove www prefix
    if domain.startswith('www.'):
        domain = domain[4:]
    
    base = get_base_domain(domain)
    
    # Common subdomains to check
    variations = [
        domain,
        base,
        f"en.{base}",
        f"www.{base}",
    ]
    
    return list(set(variations))


# ============================================================================
# Golden Pairs Operations
# ============================================================================

def save_golden_pair(
    task_goal: str,
    student_fail_dom: str,
    teacher_fix: str,
    url: str = "",
    student_reasoning: str = "",
    student_action: str = "",
    student_action_input: str = "",
    teacher_critique: str = "",
    teacher_healing_instruction: str = "",
    teacher_reasoning: str = "",
    teacher_confidence: float = 0.0,
    session_id: str = "",
    step_number: int = 0,
    page_title: str = "",
    pair_id: str = "",
    lesson_learned: str = "",
) -> str:
    """
    Save a Golden Pair to the database.
    
    Args:
        task_goal: The goal that was attempted
        student_fail_dom: DOM snapshot when failure occurred
        teacher_fix: The correct action from Teacher
        url: Page URL
        student_reasoning: Student's reasoning before failure
        student_action: Action the student tried
        student_action_input: Action input/selector
        teacher_critique: Why the student failed
        teacher_healing_instruction: How to fix the error
        teacher_reasoning: Teacher's reasoning process
        teacher_confidence: Confidence score (0-1)
        session_id: Browserbase session ID
        step_number: Step number when failure occurred
        page_title: Page title
        pair_id: Optional custom ID
        
    Returns:
        The ID of the saved Golden Pair
    """
    import hashlib
    
    # Generate ID if not provided
    if not pair_id:
        content = f"{url}{task_goal}{teacher_fix}{datetime.now().isoformat()}"
        pair_id = hashlib.sha256(content.encode()).hexdigest()[:16]
    
    # Extract domain for Specialist routing
    domain = extract_domain(url)
    
    with get_db_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO golden_pairs (
                id, task_goal, url, domain, page_title,
                student_fail_dom, student_reasoning, student_action, student_action_input,
                teacher_fix, teacher_critique, teacher_healing_instruction,
                teacher_reasoning, teacher_confidence,
                session_id, step_number, lesson_learned
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            pair_id, task_goal, url, domain, page_title,
            student_fail_dom, student_reasoning, student_action, student_action_input,
            teacher_fix, teacher_critique, teacher_healing_instruction,
            teacher_reasoning, teacher_confidence,
            session_id, step_number, lesson_learned
        ))
    
    return pair_id


def get_golden_pairs(
    limit: int = 100,
    domain: Optional[str] = None,
    unexported_only: bool = False,
) -> List[Dict[str, Any]]:
    """
    Retrieve Golden Pairs from the database.
    
    Args:
        limit: Maximum number of pairs to retrieve
        domain: Filter by domain (for Specialist training)
        unexported_only: Only get pairs not yet exported for training
        
    Returns:
        List of Golden Pair dictionaries
    """
    query = "SELECT * FROM golden_pairs WHERE 1=1"
    params = []
    
    if domain:
        query += " AND domain = ?"
        params.append(domain)
    
    if unexported_only:
        query += " AND exported_for_training = 0"
    
    query += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    
    with get_db_connection() as conn:
        cursor = conn.execute(query, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_golden_pairs_by_domain(domain: str, limit: int = 1000) -> List[Dict[str, Any]]:
    """
    Convenience function to get all golden pairs for a specific domain.
    
    Args:
        domain: The domain to filter by
        limit: Maximum pairs to retrieve (default 1000)
        
    Returns:
        List of Golden Pair dictionaries for this domain
    """
    return get_golden_pairs(limit=limit, domain=domain)


def get_golden_pairs_count(
    domain: Optional[str] = None,
    unexported_only: bool = False,
) -> int:
    """
    Get the count of Golden Pairs.
    
    Args:
        domain: Filter by domain
        unexported_only: Only count unexported pairs
        
    Returns:
        Number of matching Golden Pairs
    """
    query = "SELECT COUNT(*) FROM golden_pairs WHERE 1=1"
    params = []
    
    if domain:
        query += " AND domain = ?"
        params.append(domain)
    
    if unexported_only:
        query += " AND exported_for_training = 0"
    
    with get_db_connection() as conn:
        cursor = conn.execute(query, params)
        return cursor.fetchone()[0]


def get_unexported_pairs(limit: int = 100) -> List[Dict[str, Any]]:
    """Get Golden Pairs that haven't been exported for training."""
    return get_golden_pairs(limit=limit, unexported_only=True)


def mark_pairs_exported(pair_ids: List[str], job_id: str = "") -> None:
    """
    Mark Golden Pairs as exported for training.
    
    Args:
        pair_ids: List of pair IDs to mark
        job_id: The fine-tune job ID they were included in
    """
    with get_db_connection() as conn:
        placeholders = ','.join(['?' for _ in pair_ids])
        conn.execute(f"""
            UPDATE golden_pairs 
            SET exported_for_training = 1, 
                included_in_job = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id IN ({placeholders})
        """, [job_id] + pair_ids)


# Alias for convenience
mark_pairs_as_exported = mark_pairs_exported


# ============================================================================
# Specialist Registry Operations
# ============================================================================

def get_all_specialists() -> List[Dict[str, Any]]:
    """
    Get all specialists from the database (both ready and training).
    
    Returns:
        List of specialist info dicts
    """
    with get_db_connection() as conn:
        cursor = conn.execute("""
            SELECT * FROM specialists 
            ORDER BY created_at DESC
        """)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_specialist_for_domain(domain: str) -> Optional[Dict[str, Any]]:
    """
    Get a ready Specialist model for a domain.
    
    Checks multiple domain variations to find a match:
    - Exact match
    - Base domain (wikipedia.org)
    - Common subdomains (en.wikipedia.org, www.wikipedia.org)
    
    Args:
        domain: The domain to find a specialist for (e.g., 'wikipedia.org')
        
    Returns:
        Specialist info dict if found, None otherwise
    """
    # Get all possible domain variations
    variations = find_specialist_domains(domain)
    
    with get_db_connection() as conn:
        # Check each variation
        for variant in variations:
            cursor = conn.execute("""
                SELECT * FROM specialists 
                WHERE domain = ? AND status = 'ready'
                ORDER BY created_at DESC
                LIMIT 1
            """, (variant,))
            row = cursor.fetchone()
            if row:
                return dict(row)
        
        return None


def get_all_specialists(status: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Get all Specialist models.
    
    Args:
        status: Filter by status ('training', 'ready', 'deprecated', 'failed')
        
    Returns:
        List of Specialist dictionaries
    """
    query = "SELECT * FROM specialists"
    params = []
    
    if status:
        query += " WHERE status = ?"
        params.append(status)
    
    query += " ORDER BY created_at DESC"
    
    with get_db_connection() as conn:
        cursor = conn.execute(query, params)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def save_specialist(
    model_id: str,
    domain: str,
    training_job_id: str,
    training_file_id: str,
    training_pairs_count: int,
    base_model: str = "gpt-4o-mini",
    task_type: str = "",
    description: str = "",
    status: str = "training",
) -> int:
    """
    Save a new Specialist to the registry.
    
    Args:
        model_id: The fine-tuned model ID
        domain: Domain this specialist is for
        training_job_id: OpenAI fine-tune job ID
        training_file_id: Training file ID
        training_pairs_count: Number of training pairs used
        base_model: Base model that was fine-tuned
        task_type: Type of task (e.g., 'navigation', 'form_fill')
        description: Description of the specialist
        status: Current status
        
    Returns:
        The database ID of the new Specialist
    """
    with get_db_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO specialists (
                model_id, base_model, domain, task_type, description,
                training_pairs_count, training_job_id, training_file_id, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            model_id, base_model, domain, task_type, description,
            training_pairs_count, training_job_id, training_file_id, status
        ))
        return cursor.lastrowid


def update_specialist_status(
    model_id: str,
    status: str,
    ready_at: Optional[datetime] = None,
    new_model_id: Optional[str] = None,
) -> None:
    """
    Update a Specialist's status.
    
    Args:
        model_id: The current model ID (may be pending:job_id)
        status: New status
        ready_at: When the model became ready (if applicable)
        new_model_id: The actual fine-tuned model ID (replaces pending ID)
    """
    with get_db_connection() as conn:
        if new_model_id and ready_at:
            # Update with new model ID when fine-tuning completes
            conn.execute("""
                UPDATE specialists 
                SET model_id = ?, status = ?, ready_at = ?, updated_at = CURRENT_TIMESTAMP
                WHERE model_id = ?
            """, (new_model_id, status, ready_at.isoformat(), model_id))
        elif ready_at:
            conn.execute("""
                UPDATE specialists 
                SET status = ?, ready_at = ?, updated_at = CURRENT_TIMESTAMP
                WHERE model_id = ?
            """, (status, ready_at.isoformat(), model_id))
        else:
            conn.execute("""
                UPDATE specialists 
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE model_id = ?
            """, (status, model_id))


def increment_specialist_usage(model_id: str, success: bool) -> None:
    """
    Increment usage count for a Specialist and update success rate.
    
    Args:
        model_id: The fine-tuned model ID
        success: Whether the task succeeded
    """
    with get_db_connection() as conn:
        # Get current stats
        cursor = conn.execute("""
            SELECT total_uses, success_rate FROM specialists WHERE model_id = ?
        """, (model_id,))
        row = cursor.fetchone()
        
        if row:
            total_uses = row['total_uses'] + 1
            # Calculate new success rate
            old_successes = row['success_rate'] * row['total_uses'] / 100
            new_successes = old_successes + (1 if success else 0)
            new_success_rate = (new_successes / total_uses) * 100
            
            conn.execute("""
                UPDATE specialists 
                SET total_uses = ?, success_rate = ?, updated_at = CURRENT_TIMESTAMP
                WHERE model_id = ?
            """, (total_uses, new_success_rate, model_id))


# ============================================================================
# Fine-Tune Jobs Operations
# ============================================================================

def save_fine_tune_job(
    job_id: str,
    file_id: str,
    training_pairs_count: int,
    golden_pair_ids: List[str],
    base_model: str = "gpt-4o-mini",
    suffix: str = "",
    status: str = "pending",
) -> int:
    """
    Save a fine-tune job record.
    
    Args:
        job_id: OpenAI fine-tune job ID
        file_id: Training file ID
        training_pairs_count: Number of training pairs
        golden_pair_ids: List of Golden Pair IDs included
        base_model: Base model being fine-tuned
        suffix: Custom suffix for model name
        status: Job status
        
    Returns:
        Database ID of the job record
    """
    with get_db_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO fine_tune_jobs (
                job_id, file_id, base_model, suffix,
                training_pairs_count, golden_pair_ids, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            job_id, file_id, base_model, suffix,
            training_pairs_count, json.dumps(golden_pair_ids), status
        ))
        return cursor.lastrowid


def update_fine_tune_job(
    job_id: str,
    status: str,
    fine_tuned_model: Optional[str] = None,
    error_message: Optional[str] = None,
    started_at: Optional[datetime] = None,
    finished_at: Optional[datetime] = None,
) -> None:
    """
    Update a fine-tune job's status.
    
    Args:
        job_id: OpenAI fine-tune job ID
        status: New status
        fine_tuned_model: Resulting model ID (if succeeded)
        error_message: Error message (if failed)
        started_at: When training started
        finished_at: When training finished
    """
    with get_db_connection() as conn:
        updates = ["status = ?", "updated_at = CURRENT_TIMESTAMP"]
        params = [status]
        
        if fine_tuned_model:
            updates.append("fine_tuned_model = ?")
            params.append(fine_tuned_model)
        
        if error_message:
            updates.append("error_message = ?")
            params.append(error_message)
        
        if started_at:
            updates.append("started_at = ?")
            params.append(started_at.isoformat())
        
        if finished_at:
            updates.append("finished_at = ?")
            params.append(finished_at.isoformat())
        
        params.append(job_id)
        
        conn.execute(f"""
            UPDATE fine_tune_jobs 
            SET {', '.join(updates)}
            WHERE job_id = ?
        """, params)


def get_pending_jobs() -> List[Dict[str, Any]]:
    """Get all fine-tune jobs that are still in progress."""
    with get_db_connection() as conn:
        cursor = conn.execute("""
            SELECT * FROM fine_tune_jobs 
            WHERE status IN ('pending', 'running')
            ORDER BY created_at
        """)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_job_by_id(job_id: str) -> Optional[Dict[str, Any]]:
    """Get a fine-tune job by its OpenAI job ID."""
    with get_db_connection() as conn:
        cursor = conn.execute("""
            SELECT * FROM fine_tune_jobs WHERE job_id = ?
        """, (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ============================================================================
# Usage Statistics Operations
# ============================================================================

def log_usage(
    model_id: str,
    session_id: str,
    goal: str,
    domain: str,
    success: bool,
    steps_taken: int,
    execution_time_ms: int,
    input_tokens: int = 0,
    output_tokens: int = 0,
    is_specialist: bool = False,
) -> None:
    """
    Log model usage for ROI tracking.
    
    Args:
        model_id: Model used
        session_id: Browserbase session ID
        goal: Task goal
        domain: Domain of the task
        success: Whether task succeeded
        steps_taken: Number of steps
        execution_time_ms: Execution time
        input_tokens: Input tokens used
        output_tokens: Output tokens used
        is_specialist: Whether this was a fine-tuned model
    """
    # Estimate cost based on model and tokens
    if is_specialist:
        # Fine-tuned model: ~$0.30/1M tokens
        cost_per_token = 0.30 / 1_000_000
    else:
        # Base gpt-4o-mini: ~$0.15/1M tokens
        cost_per_token = 0.15 / 1_000_000
    
    estimated_cost = (input_tokens + output_tokens) * cost_per_token
    
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO usage_stats (
                model_id, is_specialist, session_id, goal, domain,
                success, steps_taken, execution_time_ms,
                input_tokens, output_tokens, estimated_cost_usd
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            model_id, 1 if is_specialist else 0, session_id, goal, domain,
            1 if success else 0, steps_taken, execution_time_ms,
            input_tokens, output_tokens, estimated_cost
        ))


def get_roi_summary() -> List[Dict[str, Any]]:
    """Get ROI summary by domain."""
    with get_db_connection() as conn:
        cursor = conn.execute("SELECT * FROM roi_summary")
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


# ============================================================================
# Utility Functions
# ============================================================================

def get_database_stats() -> Dict[str, Any]:
    """Get overall database statistics."""
    with get_db_connection() as conn:
        stats = {}
        
        # Golden Pairs
        cursor = conn.execute("SELECT COUNT(*) FROM golden_pairs")
        stats['total_golden_pairs'] = cursor.fetchone()[0]
        
        cursor = conn.execute("SELECT COUNT(*) FROM golden_pairs WHERE exported_for_training = 0")
        stats['unexported_pairs'] = cursor.fetchone()[0]
        
        # Specialists
        cursor = conn.execute("SELECT COUNT(*) FROM specialists WHERE status = 'ready'")
        stats['ready_specialists'] = cursor.fetchone()[0]
        
        cursor = conn.execute("SELECT COUNT(*) FROM specialists WHERE status = 'training'")
        stats['training_specialists'] = cursor.fetchone()[0]
        
        # Fine-tune jobs
        cursor = conn.execute("SELECT COUNT(*) FROM fine_tune_jobs WHERE status IN ('pending', 'running')")
        stats['active_jobs'] = cursor.fetchone()[0]
        
        # Usage stats
        cursor = conn.execute("SELECT COUNT(*) FROM usage_stats")
        stats['total_tasks'] = cursor.fetchone()[0]
        
        cursor = conn.execute("SELECT AVG(CASE WHEN success = 1 THEN 100.0 ELSE 0.0 END) FROM usage_stats")
        result = cursor.fetchone()[0]
        stats['overall_success_rate'] = round(result, 2) if result else 0.0
        
        return stats


# Initialize database on module import
if not DB_PATH.exists():
    init_database()
