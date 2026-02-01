"""
Vapor Database Module

Persistence layer for Golden Pairs and Specialist Registry.
"""

from db.storage import (
    init_database,
    save_golden_pair,
    get_golden_pairs,
    get_golden_pairs_count,
    get_unexported_pairs,
    mark_pairs_exported,
    get_specialist_for_domain,
    save_specialist,
    update_specialist_status,
    save_fine_tune_job,
    update_fine_tune_job,
    get_pending_jobs,
)

__all__ = [
    "init_database",
    "save_golden_pair",
    "get_golden_pairs",
    "get_golden_pairs_count",
    "get_unexported_pairs",
    "mark_pairs_exported",
    "get_specialist_for_domain",
    "save_specialist",
    "update_specialist_status",
    "save_fine_tune_job",
    "update_fine_tune_job",
    "get_pending_jobs",
]
