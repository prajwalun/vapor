"""
Vapor Session Cache - Redis Integration

Provides:
1. Session State Caching - Survives server restarts
2. Cross-Session Lesson Broadcasting - Real-time lesson sharing
3. DOM Snapshot Caching - Reduce redundant extractions

Uses Redis Cloud for high-speed ephemeral storage.
"""

import os
import json
import asyncio
from typing import Optional, List, Dict, Any
from datetime import datetime
from dataclasses import dataclass, asdict

import redis
from redis import Redis


# ============================================================================
# Configuration
# ============================================================================

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")

# TTL (Time To Live) settings
SESSION_TTL = 3600  # 1 hour - session state expires after inactivity
LESSON_TTL = 86400  # 24 hours - lessons persist for a day
DOM_CACHE_TTL = 300  # 5 minutes - DOM snapshots are short-lived

# Key prefixes
SESSION_PREFIX = "vapor:session:"
LESSON_PREFIX = "vapor:lessons:"
DOM_PREFIX = "vapor:dom:"
GLOBAL_LESSONS_KEY = "vapor:global_lessons"


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class SessionState:
    """Cached session state for an active distillation."""
    session_id: str
    url: str
    goal: str
    domain: str
    current_step: int
    lessons_learned: List[str]
    action_history: List[Dict[str, Any]]
    started_at: str
    last_active: str
    status: str  # 'active', 'completed', 'failed'
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SessionState":
        return cls(**data)


@dataclass
class CachedLesson:
    """A lesson learned from Teacher intervention."""
    lesson: str
    domain: str
    url: str
    created_at: str
    source_session: str
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CachedLesson":
        return cls(**data)


# ============================================================================
# Redis Client Singleton
# ============================================================================

_redis_client: Optional[Redis] = None


def get_redis_client() -> Optional[Redis]:
    """
    Get or create the Redis client singleton.
    
    Returns None if Redis is not configured or unavailable.
    """
    global _redis_client
    
    if _redis_client is not None:
        return _redis_client
    
    # Check if Redis is configured
    if not REDIS_HOST or REDIS_HOST == "localhost" and not REDIS_PASSWORD:
        print("   ℹ️ Redis not configured - session caching disabled")
        return None
    
    try:
        _redis_client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=True,
            socket_timeout=5,
            socket_connect_timeout=5,
        )
        
        # Test connection
        _redis_client.ping()
        print(f"   ✓ Redis connected: {REDIS_HOST}:{REDIS_PORT}")
        return _redis_client
        
    except Exception as e:
        print(f"   ⚠️ Redis connection failed: {e}")
        _redis_client = None
        return None


def is_redis_available() -> bool:
    """Check if Redis is available."""
    client = get_redis_client()
    if not client:
        return False
    try:
        client.ping()
        return True
    except:
        return False


# ============================================================================
# Session State Cache
# ============================================================================

def cache_session_state(state: SessionState) -> bool:
    """
    Cache the current session state in Redis.
    
    Called periodically during execution to persist state.
    """
    client = get_redis_client()
    if not client:
        return False
    
    try:
        key = f"{SESSION_PREFIX}{state.session_id}"
        state.last_active = datetime.now().isoformat()
        client.setex(key, SESSION_TTL, json.dumps(state.to_dict()))
        return True
    except Exception as e:
        print(f"   ⚠️ Failed to cache session state: {e}")
        return False


def get_cached_session(session_id: str) -> Optional[SessionState]:
    """
    Retrieve cached session state from Redis.
    
    Used on server restart to resume sessions.
    """
    client = get_redis_client()
    if not client:
        return None
    
    try:
        key = f"{SESSION_PREFIX}{session_id}"
        data = client.get(key)
        if data:
            return SessionState.from_dict(json.loads(data))
        return None
    except Exception as e:
        print(f"   ⚠️ Failed to get cached session: {e}")
        return None


def update_session_lessons(session_id: str, lessons: List[str]) -> bool:
    """Update just the lessons for a session."""
    client = get_redis_client()
    if not client:
        return False
    
    try:
        key = f"{SESSION_PREFIX}{session_id}"
        data = client.get(key)
        if data:
            state_dict = json.loads(data)
            state_dict["lessons_learned"] = lessons
            state_dict["last_active"] = datetime.now().isoformat()
            client.setex(key, SESSION_TTL, json.dumps(state_dict))
            return True
        return False
    except Exception as e:
        print(f"   ⚠️ Failed to update session lessons: {e}")
        return False


def clear_session_cache(session_id: str) -> bool:
    """Clear a session from cache (on completion)."""
    client = get_redis_client()
    if not client:
        return False
    
    try:
        key = f"{SESSION_PREFIX}{session_id}"
        client.delete(key)
        return True
    except Exception as e:
        print(f"   ⚠️ Failed to clear session cache: {e}")
        return False


def get_active_sessions() -> List[str]:
    """Get list of active session IDs."""
    client = get_redis_client()
    if not client:
        return []
    
    try:
        keys = client.keys(f"{SESSION_PREFIX}*")
        return [k.replace(SESSION_PREFIX, "") for k in keys]
    except Exception as e:
        print(f"   ⚠️ Failed to get active sessions: {e}")
        return []


# ============================================================================
# Cross-Session Lesson Broadcasting
# ============================================================================

def broadcast_lesson(lesson: CachedLesson) -> bool:
    """
    Broadcast a new lesson to all sessions.
    
    Uses Redis LPUSH + LTRIM to maintain a rolling list of recent lessons.
    """
    client = get_redis_client()
    if not client:
        return False
    
    try:
        # Add to global lessons list (most recent first)
        client.lpush(GLOBAL_LESSONS_KEY, json.dumps(lesson.to_dict()))
        # Keep only last 100 lessons
        client.ltrim(GLOBAL_LESSONS_KEY, 0, 99)
        # Set TTL on the list
        client.expire(GLOBAL_LESSONS_KEY, LESSON_TTL)
        
        # Also add to domain-specific list for targeted learning
        domain_key = f"{LESSON_PREFIX}{lesson.domain}"
        client.lpush(domain_key, json.dumps(lesson.to_dict()))
        client.ltrim(domain_key, 0, 49)  # Keep 50 per domain
        client.expire(domain_key, LESSON_TTL)
        
        return True
    except Exception as e:
        print(f"   ⚠️ Failed to broadcast lesson: {e}")
        return False


def get_recent_lessons(limit: int = 20) -> List[CachedLesson]:
    """Get most recent lessons from all sessions."""
    client = get_redis_client()
    if not client:
        return []
    
    try:
        data = client.lrange(GLOBAL_LESSONS_KEY, 0, limit - 1)
        return [CachedLesson.from_dict(json.loads(d)) for d in data]
    except Exception as e:
        print(f"   ⚠️ Failed to get recent lessons: {e}")
        return []


def get_domain_lessons(domain: str, limit: int = 10) -> List[CachedLesson]:
    """Get lessons specific to a domain."""
    client = get_redis_client()
    if not client:
        return []
    
    try:
        key = f"{LESSON_PREFIX}{domain}"
        data = client.lrange(key, 0, limit - 1)
        return [CachedLesson.from_dict(json.loads(d)) for d in data]
    except Exception as e:
        print(f"   ⚠️ Failed to get domain lessons: {e}")
        return []


def get_lessons_for_session(domain: str, exclude_session: str = "") -> List[str]:
    """
    Get lessons relevant to a session.
    
    Combines global lessons and domain-specific lessons,
    excluding lessons from the current session (to avoid duplicates).
    """
    lessons = set()
    
    # Get domain-specific lessons (higher priority)
    for cached in get_domain_lessons(domain, limit=5):
        if cached.source_session != exclude_session:
            lessons.add(cached.lesson)
    
    # Get global lessons
    for cached in get_recent_lessons(limit=10):
        if cached.source_session != exclude_session:
            lessons.add(cached.lesson)
    
    return list(lessons)


# ============================================================================
# DOM Snapshot Cache
# ============================================================================

def cache_dom_snapshot(url: str, snapshot: str) -> bool:
    """
    Cache a DOM snapshot for a URL.
    
    Reduces redundant page extractions for the same URL.
    """
    client = get_redis_client()
    if not client:
        return False
    
    try:
        # Use URL hash as key (URLs can be long)
        import hashlib
        url_hash = hashlib.md5(url.encode()).hexdigest()
        key = f"{DOM_PREFIX}{url_hash}"
        client.setex(key, DOM_CACHE_TTL, snapshot)
        return True
    except Exception as e:
        print(f"   ⚠️ Failed to cache DOM snapshot: {e}")
        return False


def get_cached_dom(url: str) -> Optional[str]:
    """Get cached DOM snapshot for a URL."""
    client = get_redis_client()
    if not client:
        return None
    
    try:
        import hashlib
        url_hash = hashlib.md5(url.encode()).hexdigest()
        key = f"{DOM_PREFIX}{url_hash}"
        return client.get(key)
    except Exception as e:
        print(f"   ⚠️ Failed to get cached DOM: {e}")
        return None


# ============================================================================
# Cache Statistics
# ============================================================================

def get_cache_stats() -> Dict[str, Any]:
    """Get statistics about the cache."""
    client = get_redis_client()
    if not client:
        return {
            "connected": False,
            "message": "Redis not configured or unavailable",
        }
    
    try:
        info = client.info()
        active_sessions = len(get_active_sessions())
        global_lessons = client.llen(GLOBAL_LESSONS_KEY)
        
        return {
            "connected": True,
            "host": REDIS_HOST,
            "port": REDIS_PORT,
            "used_memory": info.get("used_memory_human", "unknown"),
            "connected_clients": info.get("connected_clients", 0),
            "active_sessions": active_sessions,
            "cached_lessons": global_lessons,
        }
    except Exception as e:
        return {
            "connected": False,
            "error": str(e),
        }


# ============================================================================
# Initialization
# ============================================================================

def init_redis() -> bool:
    """
    Initialize Redis connection on startup.
    
    Returns True if Redis is available, False otherwise.
    System still works without Redis (graceful degradation).
    """
    client = get_redis_client()
    if client:
        print(f"   ✓ Session cache ready (Redis Cloud)")
        return True
    else:
        print(f"   ℹ️ Session cache disabled (Redis not available)")
        return False
