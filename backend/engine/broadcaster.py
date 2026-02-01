"""
Broadcaster Module for Vapor

Real-time event broadcasting system for Neural Trace SSE streaming.
Allows Apprentice, Teacher, and System components to push status
messages that are streamed to the frontend.
"""

import asyncio
import json
from typing import Dict, List, Optional, AsyncGenerator, Callable, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
import uuid


class TraceEventType(str, Enum):
    """Types of trace events for the Neural Trace sidebar."""
    STUDENT = "student"        # Operator (gpt-4o-mini) actions - displayed in amber
    TEACHER = "teacher"        # Optimizer interventions (healing) - displayed in cyan
    OPTIMIZER = "optimizer"    # Optimizer (gpt-4o) direct actions - displayed in cyan
    SYSTEM = "system"
    ERROR = "error"
    SUCCESS = "success"
    CRITIQUE = "critique"      # Optimizer critiques - displayed in red
    HEALING = "healing"        # Optimizer healing instructions - displayed in cyan
    ROUTER = "router"          # Specialist routing decisions - displayed in purple
    OPTIMIZATION = "optimization"  # Efficiency analysis results - displayed in blue


@dataclass
class TraceEvent:
    """A single trace event for the Neural Trace feed."""
    id: str
    type: TraceEventType
    message: str
    timestamp: str
    session_id: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    @classmethod
    def create(
        cls,
        event_type: TraceEventType,
        message: str,
        session_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> "TraceEvent":
        """Factory method to create a new trace event."""
        return cls(
            id=str(uuid.uuid4())[:8],
            type=event_type,
            message=message,
            timestamp=datetime.now().isoformat(),
            session_id=session_id,
            metadata=metadata or {},
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "type": self.type.value,
            "message": self.message,
            "timestamp": self.timestamp,
            "session_id": self.session_id,
            "metadata": self.metadata,
        }
    
    def to_sse(self) -> str:
        """Format as Server-Sent Event."""
        data = json.dumps(self.to_dict())
        return f"data: {data}\n\n"


class SessionBroadcaster:
    """
    Broadcaster for a single session.
    
    Manages a queue of events and allows multiple subscribers
    to receive real-time updates via SSE.
    """
    
    def __init__(self, session_id: str, max_history: int = 100):
        self.session_id = session_id
        self.max_history = max_history
        self._subscribers: List[asyncio.Queue] = []
        self._history: List[TraceEvent] = []
        self._lock = asyncio.Lock()
    
    async def subscribe(self) -> AsyncGenerator[TraceEvent, None]:
        """
        Subscribe to events for this session.
        
        Yields:
            TraceEvent objects as they arrive
        """
        queue: asyncio.Queue = asyncio.Queue()
        
        async with self._lock:
            self._subscribers.append(queue)
            
            # Send history to new subscriber
            for event in self._history:
                await queue.put(event)
        
        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            async with self._lock:
                self._subscribers.remove(queue)
    
    async def emit(
        self,
        event_type: TraceEventType,
        message: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TraceEvent:
        """
        Emit an event to all subscribers.
        
        Args:
            event_type: Type of event (student, teacher, system, etc.)
            message: The event message
            metadata: Optional additional data
            
        Returns:
            The created TraceEvent
        """
        event = TraceEvent.create(
            event_type=event_type,
            message=message,
            session_id=self.session_id,
            metadata=metadata,
        )
        
        async with self._lock:
            # Add to history
            self._history.append(event)
            if len(self._history) > self.max_history:
                self._history = self._history[-self.max_history:]
            
            # Broadcast to all subscribers
            for queue in self._subscribers:
                await queue.put(event)
        
        return event
    
    @property
    def subscriber_count(self) -> int:
        """Number of active subscribers."""
        return len(self._subscribers)
    
    @property
    def event_count(self) -> int:
        """Number of events in history."""
        return len(self._history)


class TraceBroadcaster:
    """
    Global broadcaster manager for all sessions.
    
    Manages per-session broadcasters and provides a global event stream.
    
    Usage:
        # Get the global broadcaster
        broadcaster = get_broadcaster()
        
        # Emit an event for a session
        await broadcaster.emit(
            session_id="abc-123",
            event_type=TraceEventType.STUDENT,
            message="Analyzing DOM structure"
        )
        
        # Subscribe to a session's events
        async for event in broadcaster.subscribe("abc-123"):
            print(f"[{event.type}] {event.message}")
    """
    
    def __init__(self):
        self._sessions: Dict[str, SessionBroadcaster] = {}
        self._global_subscribers: List[asyncio.Queue] = []
        self._lock = asyncio.Lock()
    
    async def get_or_create_session(self, session_id: str) -> SessionBroadcaster:
        """Get or create a broadcaster for a session."""
        async with self._lock:
            if session_id not in self._sessions:
                self._sessions[session_id] = SessionBroadcaster(session_id)
            return self._sessions[session_id]
    
    async def emit(
        self,
        session_id: str,
        event_type: TraceEventType,
        message: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> TraceEvent:
        """
        Emit an event for a specific session.
        
        Args:
            session_id: The session to emit to
            event_type: Type of event
            message: The event message
            metadata: Optional additional data
            
        Returns:
            The created TraceEvent
        """
        session = await self.get_or_create_session(session_id)
        event = await session.emit(event_type, message, metadata)
        
        # Also emit to global subscribers
        async with self._lock:
            for queue in self._global_subscribers:
                await queue.put(event)
        
        return event
    
    async def subscribe(self, session_id: str) -> AsyncGenerator[TraceEvent, None]:
        """
        Subscribe to events for a specific session.
        
        Args:
            session_id: The session to subscribe to
            
        Yields:
            TraceEvent objects as they arrive
        """
        session = await self.get_or_create_session(session_id)
        async for event in session.subscribe():
            yield event
    
    async def subscribe_all(self) -> AsyncGenerator[TraceEvent, None]:
        """
        Subscribe to events from all sessions.
        
        Yields:
            TraceEvent objects from any session
        """
        queue: asyncio.Queue = asyncio.Queue()
        
        async with self._lock:
            self._global_subscribers.append(queue)
        
        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            async with self._lock:
                self._global_subscribers.remove(queue)
    
    async def cleanup_session(self, session_id: str) -> None:
        """Remove a session's broadcaster when done."""
        async with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get broadcaster statistics."""
        return {
            "active_sessions": len(self._sessions),
            "global_subscribers": len(self._global_subscribers),
            "sessions": {
                sid: {
                    "subscribers": session.subscriber_count,
                    "events": session.event_count,
                }
                for sid, session in self._sessions.items()
            },
        }


# Global broadcaster instance
_broadcaster: Optional[TraceBroadcaster] = None


def get_broadcaster() -> TraceBroadcaster:
    """Get the global TraceBroadcaster instance."""
    global _broadcaster
    if _broadcaster is None:
        _broadcaster = TraceBroadcaster()
    return _broadcaster


# Convenience functions for emitting events
async def emit_student(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit an operator (student) event - gpt-4o-mini actions."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.STUDENT,
        message=message,
        metadata=metadata,
    )


async def emit_optimizer(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit an optimizer event - gpt-4o direct actions."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.OPTIMIZER,
        message=message,
        metadata=metadata,
    )


async def emit_teacher(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit a teacher event (optimizer intervention/healing)."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.TEACHER,
        message=message,
        metadata=metadata,
    )


async def emit_system(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit a system event."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.SYSTEM,
        message=message,
        metadata=metadata,
    )


async def emit_error(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit an error event."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.ERROR,
        message=message,
        metadata=metadata,
    )


async def emit_success(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit a success event."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.SUCCESS,
        message=message,
        metadata=metadata,
    )


async def emit_critique(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit a Teacher critique event (displayed in red)."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.CRITIQUE,
        message=message,
        metadata=metadata,
    )


async def emit_healing(session_id: str, message: str, **metadata) -> TraceEvent:
    """Emit a Teacher healing event (displayed in cyan)."""
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.HEALING,
        message=message,
        metadata=metadata,
    )


async def emit_router(session_id: str, message: str, **metadata) -> TraceEvent:
    """
    Emit a Specialist Router event (displayed in purple).
    
    Used when the router makes decisions about which model to use:
    - Specialist found: "Activating Zillow specialist (ft:gpt-4o-mini:...)"
    - New domain: "New domain detected. Initiating distillation protocol."
    """
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.ROUTER,
        message=message,
        metadata=metadata,
    )


async def emit_optimization(session_id: str, message: str, **metadata) -> TraceEvent:
    """
    Emit an Optimization Analysis event (displayed in blue).
    
    Used when the Teacher analyzes a successful execution for efficiency:
    - Efficient execution: "Efficiency OK: 95% efficient (3 steps)"
    - Needs improvement: "Optimization opportunity: 8 steps could be 4 steps (50% efficient)"
    - Optimization pair: "Generated optimization training pair"
    """
    return await get_broadcaster().emit(
        session_id=session_id,
        event_type=TraceEventType.OPTIMIZATION,
        message=message,
        metadata=metadata,
    )
