import os
import sys
import asyncio
from contextlib import asynccontextmanager
from typing import Optional, List, Dict, Set
from datetime import datetime

import weave
from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, HttpUrl
from browserbase import Browserbase
from dotenv import load_dotenv

# Add backend to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ============================================================================
# Task Cancellation Management (using asyncio.Task for immediate cancellation)
# ============================================================================
import asyncio

# Track running tasks - store the actual asyncio.Task for immediate cancellation
_running_tasks: Dict[str, asyncio.Task] = {}  # session_id -> asyncio.Task


def register_task(session_id: str, task: asyncio.Task) -> None:
    """Register an asyncio Task for a session."""
    _running_tasks[session_id] = task
    print(f"📋 Task registered for session {session_id}")


def unregister_task(session_id: str) -> None:
    """Unregister a task when complete."""
    _running_tasks.pop(session_id, None)


def cancel_task(session_id: str) -> bool:
    """
    Immediately cancel a running task.
    
    This uses asyncio's built-in cancellation which raises CancelledError
    at the next await point - much faster than polling a flag.
    """
    task = _running_tasks.get(session_id)
    if task and not task.done():
        task.cancel()
        print(f"🛑 Task cancelled immediately for session {session_id}")
        return True
    return False


def is_task_running(session_id: str) -> bool:
    """Check if a task is currently running."""
    task = _running_tasks.get(session_id)
    return task is not None and not task.done()

# Load environment variables
load_dotenv()

# Import broadcaster functions at top level
from engine.broadcaster import emit_system, emit_student, emit_error, emit_teacher

# Initialize Weave for observability
weave.init("vapor-factory")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    # Startup
    print("🚀 Vapor Backend Starting...")
    print(f"✓ Weave initialized: vapor-factory")
    
    # Initialize database
    from db.storage import init_database, get_database_stats
    init_database()
    stats = get_database_stats()
    print(f"✓ Database initialized: {stats['total_golden_pairs']} Golden Pairs")
    print(f"  - Ready Specialists: {stats['ready_specialists']}")
    print(f"  - Training in progress: {stats['active_jobs']} jobs")
    
    # Initialize Redis session cache
    from engine.session_cache import init_redis
    init_redis()
    
    # Initialize Weave analytics
    from engine.weave_analytics import init_weave_analytics
    init_weave_analytics()
    
    yield
    # Shutdown
    print("👋 Vapor Backend Shutting Down...")


# Initialize FastAPI app
app = FastAPI(
    title="Vapor API",
    description="Digital Apprenticeship Factory - Distilling gpt-4o into gpt-4o-mini",
    version="0.1.0",
    lifespan=lifespan
)

# CORS middleware for frontend integration
# Allow Next.js frontend on localhost:3000 and 3001
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Initialize Browserbase client
browserbase_client = Browserbase(api_key=os.getenv("BROWSERBASE_API_KEY"))


# Request/Response models
class DistillRequest(BaseModel):
    url: HttpUrl
    goal: str
    model: str = "gpt-4o-mini"  # Options: "gpt-4o-mini" (Operator), "gpt-4o" (Optimizer)
    use_specialist: bool = True  # Whether to use fine-tuned specialist if available


class DistillResponse(BaseModel):
    session_id: str
    status: str
    message: str
    debug_url: str = ""  # Browserbase live debug URL for iframe embedding


# Import engine components
from engine.apprentice import Apprentice, ApprenticeConfig
from engine.teacher import Teacher, TeacherConfig
from engine.factory import SpecialistFactory, check_and_trigger_fine_tune, get_training_status
from models.errors import ApprenticeError
from models.golden_pair import GoldenPair

# Import database functions
from db.storage import (
    save_golden_pair,
    get_golden_pairs,
    get_golden_pairs_count,
    get_database_stats,
    get_all_specialists,
)

# Fine-tuning configuration
FINE_TUNING_THRESHOLD = 20  # Number of learning pairs needed to trigger fine-tuning


# Background task for the Apprentice agent
@weave.op()
async def run_apprentice_task(session_id: str, url: str, goal: str, model: str = "gpt-4o-mini", use_specialist: bool = True):
    """
    Background task that runs the Apprentice agent workflow.
    
    This implements the Self-Improving Reflection Pattern:
    1. Operator (gpt-4o-mini) attempts the task with ReAct pattern
    2. On failure, Optimizer (gpt-4o) analyzes Stagehand action history
    3. Optimizer generates Neural Critique + Lesson Learned
    4. Lesson is appended to Operator's system prompt for immediate retry
    5. Learning Pairs are logged to Weave/SQLite for fine-tuning
    6. Track toward auto-tuning threshold (20 pairs)
    
    Key improvement: Lessons Learned are applied immediately to prevent
    the same mistake from happening on retry.
    
    Args:
        model: Which model to use - "gpt-4o-mini" (Operator) or "gpt-4o" (Optimizer/Demo mode)
    """
    is_optimizer_mode = model == "gpt-4o"
    model_label = "OPTIMIZER (gpt-4o)" if is_optimizer_mode else "OPERATOR (gpt-4o-mini)"
    
    print(f"\n{'='*60}")
    print(f"🎓 Starting Apprentice Task (Self-Improving Loop)")
    print(f"   Session: {session_id}")
    print(f"   URL: {url}")
    print(f"   Goal: {goal}")
    print(f"   Model: {model_label}")
    print(f"{'='*60}\n")
    
    # Initialize agents with selected model
    apprentice = Apprentice(
        session_id=session_id,
        config=ApprenticeConfig(
            model=model,
            max_steps=5,  # Reduced for faster Optimizer intervention
            verbose=True,
            include_lessons=True,  # Enable lesson appending
            max_tokens=1024,
            use_specialist=use_specialist,  # Whether to route to fine-tuned specialists
        )
    )
    
    # Emit which model is being used - use different event types for visual distinction
    if is_optimizer_mode:
        await emit_optimizer(session_id, f"⚡ OPTIMIZER MODE ACTIVATED - Using gpt-4o (no healing needed)", model=model)
        await emit_system(session_id, "Direct execution with most powerful model - faster, more accurate, but expensive!", model=model)
    else:
        await emit_student(session_id, f"Using model: {model_label}", model=model)
        await emit_system(session_id, "Learning mode active - will trigger healing if needed", model=model)
    
    teacher = Teacher(
        config=TeacherConfig(
            model="gpt-4o",
            temperature=0.3,
            verbose=True,
        )
    )
    
    # Preload lessons from Redis cache (cross-session learning)
    try:
        from engine.session_cache import get_lessons_for_session
        from db.storage import extract_domain
        domain = extract_domain(url)
        cached_lessons = get_lessons_for_session(domain, exclude_session=session_id)
        
        if cached_lessons:
            for lesson in cached_lessons[:5]:  # Max 5 preloaded lessons
                apprentice.add_lesson_learned(lesson)
            print(f"   📡 Preloaded {len(cached_lessons[:5])} lessons from session cache")
    except Exception as cache_error:
        pass  # Redis is optional
    
    # Determine if we should use the healing loop
    # When using Optimizer (gpt-4o) directly, skip healing since it's already the strongest model
    
    # Total attempts: 1 initial + healing retries (0 for optimizer, 3 for operator)
    max_healing_retries = 0 if is_optimizer_mode else 3
    total_attempts = 1 + max_healing_retries
    
    if is_optimizer_mode:
        print(f"   ⚡ OPTIMIZER MODE: Direct execution (no healing loop)")
        await emit_optimizer(session_id, "Optimizer running - expects first-try success!", model=model)
    
    current_goal = goal
    lessons_applied = []  # Track lessons for logging
    
    # GOLDEN VERIFICATION: Track pending pairs, only commit on success
    pending_golden_pairs = []  # [(golden_pair, reflection), ...]
    
    try:
        # Initialize Stagehand connection
        await apprentice.initialize()
        
        for attempt in range(total_attempts):
            attempt_label = "⚡ OPTIMIZER RUN" if is_optimizer_mode else f"Attempt {attempt + 1}/{total_attempts}"
            print(f"\n📍 {attempt_label}")
            
            # Emit clear indicator for Optimizer runs
            if is_optimizer_mode:
                await emit_optimizer(session_id, "Executing task with gpt-4o (most powerful model)...", step=attempt + 1)
            if lessons_applied:
                print(f"   📚 Lessons Applied: {len(lessons_applied)}")
            if pending_golden_pairs:
                print(f"   ⏳ Pending Golden Pairs: {len(pending_golden_pairs)} (awaiting verification)")
            
            try:
                # Student attempts the task
                result = await apprentice.execute(
                    goal=current_goal,
                    start_url=url if attempt == 0 else None,
                )
                
                if result.success:
                    success_msg = f"✅ SUCCESS: Goal achieved!"
                    if is_optimizer_mode:
                        success_msg = f"⚡ OPTIMIZER SUCCESS: Goal achieved with gpt-4o!"
                    
                    print(f"\n{success_msg}")
                    print(f"   Steps taken: {len(result.steps)}")
                    print(f"   Execution time: {result.execution_time_ms}ms")
                    print(f"   Final observation: {result.final_observation}")
                    if lessons_applied:
                        print(f"   Lessons that helped: {len(lessons_applied)}")
                    
                    # Emit success with model-specific message
                    if is_optimizer_mode:
                        await emit_success(
                            session_id,
                            f"⚡ Optimizer completed task successfully! (Fast & accurate, but ${len(result.steps) * 0.01:.3f} vs ${len(result.steps) * 0.001:.3f})",
                            steps=len(result.steps),
                            model="gpt-4o",
                            execution_time_ms=result.execution_time_ms,
                        )
                    else:
                        await emit_success(
                            session_id,
                            f"Task completed successfully!",
                            steps=len(result.steps),
                            model=model,
                            execution_time_ms=result.execution_time_ms,
                            lessons_applied=len(lessons_applied),
                        )
                    
                    # Track performance metrics for analytics
                    try:
                        from engine.weave_analytics import track_task_completion
                        track_task_completion(
                            session_id=session_id,
                            success=True,
                            steps=len(result.steps),
                            latency_ms=result.execution_time_ms,
                            optimizer_helped=len(lessons_applied) > 0,
                        )
                    except Exception:
                        pass  # Analytics are optional
                    
                    # GOLDEN VERIFICATION: Now commit all pending pairs as VERIFIED
                    if pending_golden_pairs:
                        print(f"\n✨ GOLDEN VERIFICATION: Validating {len(pending_golden_pairs)} pairs...")
                        
                        saved_count = 0
                        skipped_count = 0
                        saved_pair_ids = []
                        
                        for golden_pair, reflection in pending_golden_pairs:
                            # VALIDATION: Ensure the Golden Pair is clean before saving
                            is_valid, error_msg = golden_pair.is_valid()
                            
                            if not is_valid:
                                print(f"   ⚠️ Skipping invalid pair: {error_msg}")
                                skipped_count += 1
                                continue
                            
                            quality_score = golden_pair.get_quality_score()
                            
                            # Save the verified Golden Pair to database
                            pair_id = save_golden_pair(
                                task_goal=golden_pair.goal,
                                student_fail_dom=golden_pair.dom_snapshot,
                                teacher_fix=f"{golden_pair.correct_action}: {golden_pair.correct_action_input}",
                                url=golden_pair.url,
                                student_reasoning=golden_pair.incorrect_reasoning,
                                student_action=golden_pair.incorrect_action,
                                student_action_input=golden_pair.incorrect_action_input,
                                teacher_critique=golden_pair.critique,
                                teacher_healing_instruction=golden_pair.healing_instruction,
                                teacher_reasoning=reflection.reasoning,
                                teacher_confidence=reflection.confidence,
                                session_id=session_id,
                                page_title=golden_pair.page_title,
                                pair_id=golden_pair.id,
                                lesson_learned=reflection.lesson_learned,  # Persist the lesson
                            )
                            
                            saved_pair_ids.append(pair_id)
                            saved_count += 1
                            
                            # Log VERIFIED Golden Pair (Weave traces via @weave.op decorators)
                            print(f"   ✅ Verified Golden Pair logged: {pair_id}")
                            print(f"      Lesson: {reflection.lesson_learned[:50]}..." if reflection.lesson_learned else "      No lesson")
                            
                            if quality_score >= 0.8:
                                print(f"   💎 High-quality pair: {pair_id} (score: {quality_score:.2f})")
                        
                        # Get current count from database
                        total_pairs = get_golden_pairs_count()
                        unexported_pairs = get_golden_pairs_count(unexported_only=True)
                        
                        # Emit SUMMARY notification (not individual saves)
                        await emit_system(
                            session_id,
                            f"Factory Updated: +{saved_count} verified pairs added to training data",
                            pairs_added=saved_count,
                            pairs_skipped=skipped_count,
                            total_pairs=total_pairs,
                            ready_for_training=unexported_pairs,
                        )
                        
                        print(f"\n💎 FACTORY SUMMARY:")
                        print(f"   Pairs added: {saved_count}")
                        if skipped_count > 0:
                            print(f"   Pairs skipped (invalid): {skipped_count}")
                        print(f"   Total pairs in database: {total_pairs}")
                        print(f"   Ready for training: {unexported_pairs}/{FINE_TUNING_THRESHOLD}")
                        
                        # Check if we've reached the fine-tuning threshold
                        if unexported_pairs >= FINE_TUNING_THRESHOLD:
                            print(f"\n🚀 Fine-tuning threshold reached! ({FINE_TUNING_THRESHOLD} pairs)")
                            print("   Triggering auto-tuning pipeline...")
                            
                            await emit_system(
                                session_id,
                                f"Training threshold reached! Starting fine-tuning with {unexported_pairs} pairs",
                                training_started=True,
                            )
                            
                            try:
                                job_id = await check_and_trigger_fine_tune()
                                if job_id:
                                    print(f"   ✓ Fine-tuning job started: {job_id}")
                            except Exception as ft_error:
                                print(f"   ⚠️ Fine-tuning trigger failed: {ft_error}")
                    
                    # EFFICIENCY ANALYSIS: Check if the execution could be more efficient
                    # This runs in the background after success
                    try:
                        efficiency_analysis = await teacher.analyze_efficiency(
                            goal=goal,  # Original goal, not healed
                            url=url,
                            execution_result=result,
                            session_id=session_id,
                        )
                        
                        if efficiency_analysis and efficiency_analysis.get("should_generate_training_pair"):
                            # Generate an optimization training pair
                            optimization_pair = await teacher.generate_optimization_pair(
                                goal=goal,
                                url=url,
                                student_steps=result.steps,
                                efficiency_analysis=efficiency_analysis,
                                session_id=session_id,
                            )
                            
                            if optimization_pair:
                                # Save optimization pair to database (similar to golden pairs)
                                # For now, just log it - can be expanded to full persistence
                                print(f"\n🎯 OPTIMIZATION OPPORTUNITY DETECTED:")
                                print(f"   Current: {len(result.steps)} steps")
                                print(f"   Optimal: {efficiency_analysis.get('optimal_steps', '?')} steps")
                                print(f"   Efficiency: {efficiency_analysis.get('efficiency_score', 0):.0%}")
                                for tip in efficiency_analysis.get("optimization_tips", []):
                                    print(f"   💡 {tip}")
                    except Exception as eff_error:
                        # Don't fail the task if efficiency analysis fails
                        print(f"   ⚠️ Efficiency analysis skipped: {eff_error}")
                    
                    return
                    
            except ApprenticeError as error:
                print(f"\n❌ Student failed at step {error.step_number}")
                print(f"   Error: {error.error_message}")
                print(f"   Action History: {len(error.action_history)} actions traced")
                
                # Show the flawed action
                flawed = error.get_flawed_action()
                if flawed:
                    print(f"   Flawed Action: {flawed.get('action_type')}: {flawed.get('instruction', '')[:50]}...")
                
                # Only trigger healing if we have retries left (not in optimizer mode)
                if not is_optimizer_mode and attempt < total_attempts - 1:
                    # Teacher intervenes with Neural Critique
                    print(f"\n🧑‍🏫 Teacher intervention (Neural Critique)...")
                    
                    reflection, golden_pair = await teacher.reflect_and_heal(
                        error=error,
                        session_id=session_id,
                    )
                    
                    # SELF-IMPROVEMENT: Add lesson to Operator's system prompt
                    if reflection.lesson_learned:
                        apprentice.add_lesson_learned(reflection.lesson_learned)
                        lessons_applied.append(reflection.lesson_learned)
                        print(f"\n📚 LESSON LEARNED: {reflection.lesson_learned}")
                        
                        # Broadcast lesson to Redis for cross-session learning
                        try:
                            from engine.session_cache import broadcast_lesson, CachedLesson
                            from db.storage import extract_domain
                            cached_lesson = CachedLesson(
                                lesson=reflection.lesson_learned,
                                domain=extract_domain(url),
                                url=url,
                                created_at=datetime.now().isoformat(),
                                source_session=session_id,
                            )
                            broadcast_lesson(cached_lesson)
                            print(f"   📡 Lesson broadcast to session cache")
                        except Exception as cache_error:
                            pass  # Redis is optional, don't fail on cache errors
                    
                    # Clear execution state but keep lessons
                    apprentice.clear_history()
                    
                    # GOLDEN VERIFICATION: Queue pair for verification (don't save yet!)
                    pending_golden_pairs.append((golden_pair, reflection))
                    print(f"\n⏳ Golden Pair queued for verification (will commit on success)")
                    print(f"   Pending pairs: {len(pending_golden_pairs)}")
                    
                    # Use the healing instruction for next attempt
                    current_goal = reflection.healing_instruction
                    print(f"\n🔄 Retrying with healed instruction:")
                    print(f"   {current_goal}")
                else:
                    # Max attempts reached - discard pending pairs (Teacher's fixes didn't work)
                    if pending_golden_pairs:
                        print(f"\n⚠️ Discarding {len(pending_golden_pairs)} unverified pairs (fixes didn't work)")
                    print(f"\n⚠️ Max healing attempts reached. Task failed.")
                    raise error
                    
    except asyncio.CancelledError:
        # Task was cancelled by user - this is immediate cancellation
        print(f"\n🛑 Task cancelled by user (immediate)")
        try:
            await emit_system(session_id, "Session stopped by user", cancelled=True)
        except:
            pass
        
    except Exception as e:
        print(f"\n❌ Fatal error in Apprentice task: {str(e)}")
        import traceback
        traceback.print_exc()
        
    finally:
        # Clean up
        unregister_task(session_id)  # Remove from running tasks
        await apprentice.close()
        
        # Get final stats from database
        stats = get_database_stats()
        
        print(f"\n{'='*60}")
        print(f"🏁 Apprentice Task Complete")
        print(f"   Golden Pairs Generated This Session: {teacher.golden_pairs_generated}")
        print(f"   Lessons Applied This Session: {len(lessons_applied)}")
        if lessons_applied:
            for i, lesson in enumerate(lessons_applied, 1):
                print(f"      {i}. {lesson[:60]}...")
        print(f"   Total Pairs in Database: {stats['total_golden_pairs']}")
        print(f"   Ready for Training: {stats['unexported_pairs']}")
        print(f"   Active Specialists: {stats['ready_specialists']}")
        print(f"   Model Used: {apprentice.active_model}")
        print(f"{'='*60}\n")


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "Vapor API",
        "version": "0.1.0"
    }


@app.post("/distill", response_model=DistillResponse)
@weave.op()
async def distill(
    request: DistillRequest,
    background_tasks: BackgroundTasks
):
    """
    Distillation endpoint: Creates a Browserbase session and starts the Apprentice workflow.
    
    Flow:
    1. Initialize Browserbase session
    2. Return session_id immediately (for live iFrame in frontend)
    3. Start background task for Apprentice agent
    
    Args:
        request: Contains URL and goal for the distillation task
        background_tasks: FastAPI background task manager
    
    Returns:
        DistillResponse with session_id and status
    """
    try:
        # Create a new Browserbase session with extended keepalive
        project_id = os.getenv("BROWSERBASE_PROJECT_ID")
        
        # Try to create session with keepalive enabled (if supported)
        try:
            session = browserbase_client.sessions.create(
                project_id=project_id,
                keep_alive=True,  # Request extended session lifetime
            )
        except TypeError:
            # Fallback if keep_alive not supported in this SDK version
            session = browserbase_client.sessions.create(project_id=project_id)
        
        session_id = session.id
        
        print(f"🌐 Created Browserbase session: {session_id}")
        print(f"   Target URL: {request.url}")
        print(f"   Goal: {request.goal}")
        
        # Fetch the live debug URL from Browserbase API
        debug_url = ""
        try:
            import httpx
            api_key = os.getenv("BROWSERBASE_API_KEY")
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"https://api.browserbase.com/v1/sessions/{session_id}/debug",
                    headers={"X-BB-API-Key": api_key}
                )
                if response.status_code == 200:
                    debug_data = response.json()
                    # Try different URL options in order of preference for embedding
                    # 1. debuggerUrl (often embeddable)
                    # 2. wsUrl converted to viewer URL
                    # 3. Construct viewer URL manually
                    debug_url = debug_data.get("debuggerUrl", "")
                    
                    if not debug_url:
                        # Fallback: construct the viewer URL
                        debug_url = f"https://www.browserbase.com/sessions/{session_id}/viewer"
                    
                    print(f"   Debug URL: {debug_url[:70]}...")
                else:
                    # Fallback: construct viewer URL manually
                    debug_url = f"https://www.browserbase.com/sessions/{session_id}/viewer"
                    print(f"   Using fallback viewer URL: {debug_url}")
        except Exception as debug_error:
            # Fallback: construct viewer URL manually
            debug_url = f"https://www.browserbase.com/sessions/{session_id}/viewer"
            print(f"   ⚠️ Error fetching debug URL (using fallback): {debug_error}")
        
        # Start the Apprentice agent as an asyncio Task (allows immediate cancellation)
        task = asyncio.create_task(
            run_apprentice_task(
                session_id=session_id,
                url=str(request.url),
                goal=request.goal,
                model=request.model,
                use_specialist=request.use_specialist,
            )
        )
        
        # Register the task for cancellation support
        register_task(session_id, task)
        
        return DistillResponse(
            session_id=session_id,
            status="started",
            message="Browserbase session created. Apprentice agent started in background.",
            debug_url=debug_url,
        )
        
    except Exception as e:
        print(f"❌ Error in distill endpoint: {str(e)}")
        return DistillResponse(
            session_id="",
            status="error",
            message=f"Failed to create session: {str(e)}"
        )


class StopRequest(BaseModel):
    session_id: str


class StopResponse(BaseModel):
    success: bool
    message: str


@app.post("/stop", response_model=StopResponse)
async def stop_session(request: StopRequest):
    """
    Immediately stop a running distillation session.
    
    Uses asyncio Task cancellation for immediate effect - the task
    stops at the next await point (typically within milliseconds).
    """
    session_id = request.session_id
    
    if cancel_task(session_id):
        # Emit a system event so the frontend knows
        try:
            await emit_system(session_id, "Session stopped by user", cancelled=True)
        except:
            pass
        
        return StopResponse(
            success=True,
            message=f"Session {session_id} cancelled immediately"
        )
    else:
        return StopResponse(
            success=False,
            message=f"Session {session_id} not found or already stopped"
        )


@app.get("/health")
async def health_check():
    """Detailed health check with environment validation."""
    checks = {
        "browserbase_api_key": bool(os.getenv("BROWSERBASE_API_KEY")),
        "browserbase_project_id": bool(os.getenv("BROWSERBASE_PROJECT_ID")),
        "openai_api_key": bool(os.getenv("OPENAI_API_KEY")),
        "weave_initialized": True,
    }
    
    all_healthy = all(checks.values())
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "checks": checks
    }


@app.get("/session-status/{session_id}")
async def get_session_status(session_id: str):
    """
    Check the status of a Browserbase session.
    
    Returns whether the session is still active or has timed out.
    Useful for the frontend to detect dead sessions and offer restart.
    """
    try:
        import httpx
        api_key = os.getenv("BROWSERBASE_API_KEY")
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.browserbase.com/v1/sessions/{session_id}",
                headers={"X-BB-API-Key": api_key}
            )
            
            if response.status_code == 200:
                session_data = response.json()
                status = session_data.get("status", "unknown")
                
                return {
                    "session_id": session_id,
                    "status": status,
                    "is_alive": status in ["RUNNING", "CREATED", "STARTING"],
                    "can_reconnect": status == "RUNNING",
                    "details": {
                        "started_at": session_data.get("createdAt"),
                        "ended_at": session_data.get("endedAt"),
                    }
                }
            elif response.status_code == 404:
                return {
                    "session_id": session_id,
                    "status": "NOT_FOUND",
                    "is_alive": False,
                    "can_reconnect": False,
                }
            else:
                return {
                    "session_id": session_id,
                    "status": "ERROR",
                    "is_alive": False,
                    "can_reconnect": False,
                    "error": f"API returned {response.status_code}",
                }
                
    except Exception as e:
        return {
            "session_id": session_id,
            "status": "ERROR",
            "is_alive": False,
            "can_reconnect": False,
            "error": str(e),
        }


@app.get("/stats")
async def get_stats():
    """Get current distillation statistics including Specialist status and cost analytics."""
    from db.storage import get_golden_pairs, get_all_specialists
    
    db_stats = get_database_stats()
    training_status = get_training_status()
    
    # Get per-domain progress
    all_pairs = get_golden_pairs(limit=10000)
    domain_counts = {}
    for pair in all_pairs:
        domain = pair.get("domain", "unknown")
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
    
    # Find the domain closest to graduation (highest count < 25)
    domains_in_progress = {d: c for d, c in domain_counts.items() if c < FINE_TUNING_THRESHOLD}
    closest_domain = max(domains_in_progress.items(), key=lambda x: x[1]) if domains_in_progress else None
    
    # Get specialists info
    all_specialists = get_all_specialists()
    training_specialists = [s for s in all_specialists if s.get("status") == "training"]
    ready_specialists = [s for s in all_specialists if s.get("status") == "ready"]
    
    # Get cost analytics from Weave
    cost_data = {}
    try:
        from engine.weave_analytics import get_cost_metrics, get_performance_metrics
        cost_metrics = get_cost_metrics()
        perf_metrics = get_performance_metrics()
        
        cost_data = {
            "total_cost_usd": round(cost_metrics.total_cost_usd, 4),
            "operator_cost_usd": round(cost_metrics.operator_cost_usd, 4),
            "optimizer_cost_usd": round(cost_metrics.optimizer_cost_usd, 4),
            "specialist_cost_usd": round(cost_metrics.specialist_cost_usd, 4),
            "projected_savings_usd": round(cost_metrics.projected_savings_usd, 4),
            "savings_percentage": round(cost_metrics.savings_percentage, 1),
            "optimizer_interventions": perf_metrics.optimizer_interventions,
            "healing_success_rate": round(perf_metrics.healing_success_rate, 1),
        }
    except Exception:
        pass  # Analytics are optional
    
    return {
        "golden_pairs_total": db_stats['total_golden_pairs'],
        "golden_pairs_ready": db_stats['unexported_pairs'],
        "golden_pairs_exported": db_stats['total_golden_pairs'] - db_stats['unexported_pairs'],
        "fine_tuning_threshold": FINE_TUNING_THRESHOLD,
        "progress_percentage": training_status['progress_percentage'],
        "ready_for_fine_tuning": training_status['ready_for_training'],
        "ready_specialists": len(ready_specialists),
        "training_specialists": len(training_specialists),
        "training_in_progress": len(training_specialists) > 0,
        "active_training_jobs": len(training_specialists),
        "total_tasks_completed": db_stats['total_tasks'],
        "overall_success_rate": db_stats['overall_success_rate'],
        "estimated_training_cost": training_status['estimated_cost'],
        # Per-domain progress
        "domain_progress": domain_counts,
        "closest_to_graduation": {
            "domain": closest_domain[0] if closest_domain else None,
            "pairs": closest_domain[1] if closest_domain else 0,
            "remaining": FINE_TUNING_THRESHOLD - closest_domain[1] if closest_domain else FINE_TUNING_THRESHOLD,
        },
        **cost_data,  # Include cost analytics
    }


@app.get("/golden-pairs")
async def get_golden_pairs_endpoint(limit: int = 10, domain: str = None):
    """Get recent golden pairs from the database for inspection."""
    pairs = get_golden_pairs(limit=limit, domain=domain)
    total = get_golden_pairs_count()
    
    return {
        "count": len(pairs),
        "total": total,
        "pairs": pairs,
    }


@app.get("/golden-pairs/export")
async def export_golden_pairs_endpoint():
    """Export all golden pairs in JSONL format for fine-tuning."""
    from engine.distiller import export_training_data, get_training_stats
    
    stats = get_training_stats()
    
    if stats['unexported_pairs'] == 0:
        return {
            "error": "No unexported golden pairs available",
            "total_pairs": stats['total_pairs'],
            "unexported_pairs": 0,
            "data": ""
        }
    
    try:
        jsonl_content, pair_ids, count = export_training_data(min_pairs=1)
        return {
            "count": count,
            "format": "jsonl",
            "pair_ids": pair_ids,
            "data": jsonl_content,
        }
    except ValueError as e:
        return {"error": str(e), "data": ""}


@app.get("/specialists")
async def list_specialists():
    """List all Specialist models."""
    specialists = get_all_specialists()
    ready = [s for s in specialists if s['status'] == 'ready']
    training = [s for s in specialists if s['status'] == 'training']
    
    return {
        "total": len(specialists),
        "ready": len(ready),
        "training": len(training),
        "specialists": specialists,
    }


@app.post("/trigger-fine-tune")
async def trigger_fine_tune_endpoint(domain: str = None):
    """Manually trigger fine-tuning if enough Golden Pairs are available."""
    factory = SpecialistFactory()
    
    if not factory.should_trigger_fine_tune(domain):
        status = factory.get_training_status()
        return {
            "triggered": False,
            "message": f"Not enough Learning Pairs. Have {status['golden_pairs_ready']}, need {FINE_TUNING_THRESHOLD}.",
            "status": status,
        }
    
    try:
        job_id = await factory.start_fine_tune(domain=domain)
        return {
            "triggered": True,
            "job_id": job_id,
            "message": "Fine-tuning job started successfully!",
        }
    except Exception as e:
        return {
            "triggered": False,
            "error": str(e),
        }


# ============================================================================
# SSE Streaming Endpoints for Neural Trace
# ============================================================================

from engine.broadcaster import get_broadcaster, emit_system


async def event_generator(session_id: str):
    """
    Generator that yields SSE events for a session.
    
    Streams real-time trace events to the frontend Neural Trace sidebar.
    """
    broadcaster = get_broadcaster()
    
    # Send initial connection event
    await emit_system(session_id, "Connected to trace stream")
    
    try:
        async for event in broadcaster.subscribe(session_id):
            yield event.to_sse()
    except asyncio.CancelledError:
        # Client disconnected
        pass


@app.get("/stream-trace/{session_id}")
async def stream_trace(session_id: str):
    """
    Server-Sent Events (SSE) endpoint for real-time Neural Trace.
    
    The frontend connects to this endpoint to receive live updates
    about what the Apprentice and Teacher are doing.
    
    Args:
        session_id: The Browserbase session ID to stream events for
        
    Returns:
        StreamingResponse with SSE content type
    """
    return StreamingResponse(
        event_generator(session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@app.get("/stream-trace-all")
async def stream_trace_all():
    """
    SSE endpoint for all sessions (global trace).
    
    Useful for dashboard overview showing all active sessions.
    """
    broadcaster = get_broadcaster()
    
    async def global_generator():
        try:
            async for event in broadcaster.subscribe_all():
                yield event.to_sse()
        except asyncio.CancelledError:
            pass
    
    return StreamingResponse(
        global_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/broadcaster-stats")
async def broadcaster_stats():
    """Get statistics about the broadcaster system."""
    broadcaster = get_broadcaster()
    return broadcaster.get_stats()


@app.get("/cache-stats")
async def cache_stats():
    """Get Redis session cache statistics."""
    from engine.session_cache import get_cache_stats, get_recent_lessons
    stats = get_cache_stats()
    
    # Add recent lessons preview
    recent_lessons = get_recent_lessons(limit=5)
    stats["recent_lessons"] = [l.lesson[:100] for l in recent_lessons]
    
    return stats


@app.get("/analytics")
async def get_analytics():
    """
    Get comprehensive analytics from Weave traces.
    
    Returns:
    - Cost breakdown (Operator vs Optimizer vs Specialist)
    - Performance metrics (success rate, latency, steps)
    - Savings projection
    - Optimizer insights
    """
    from engine.weave_analytics import get_analytics_summary, get_optimizer_insights
    
    summary = get_analytics_summary()
    insights = get_optimizer_insights()
    
    return {
        **summary,
        "optimizer_insights": insights,
    }


@app.get("/cost-comparison")
async def get_cost_comparison_endpoint():
    """
    Get detailed cost comparison showing potential savings.
    
    Compares current approach (Operator + Optimizer) vs Specialist-only approach.
    """
    from engine.weave_analytics import get_cost_comparison
    return get_cost_comparison()


# ============================================================================
# Prompt Version Endpoints
# ============================================================================

@app.get("/prompt-versions")
async def get_prompt_versions():
    """Get all prompt versions with their performance metrics."""
    from scripts.eval_suite import load_prompt_versions, get_current_prompt_version
    
    versions = load_prompt_versions()
    current = get_current_prompt_version()
    
    return {
        "current_version": current,
        "total_versions": len(versions),
        "versions": [v.to_dict() for v in versions],
    }


@app.get("/prompt-versions/current")
async def get_current_prompt():
    """Get the current active prompt version details."""
    from scripts.eval_suite import load_prompt_versions, generate_refined_prompt
    
    versions = load_prompt_versions()
    if not versions:
        return {
            "version": 0,
            "rules": [],
            "prompt": "Base prompt (no learned rules)",
        }
    
    latest = versions[-1]
    prompt = generate_refined_prompt(latest.rules, latest.version)
    
    return {
        "version": latest.version,
        "rules": latest.rules,
        "rules_count": len(latest.rules),
        "accuracy": latest.accuracy,
        "prompt_preview": prompt[:500] + "..." if len(prompt) > 500 else prompt,
    }


@app.post("/prompt-versions/generate")
async def generate_new_prompt(force: bool = False):
    """Analyze critiques and generate a new prompt version."""
    from scripts.eval_suite import create_new_prompt_version, analyze_golden_pairs
    
    # First get analysis
    analysis = analyze_golden_pairs()
    
    if analysis["total_pairs"] < 5 and not force:
        return {
            "generated": False,
            "message": f"Not enough golden pairs for analysis. Have {analysis['total_pairs']}, need at least 5.",
            "analysis": {
                "total_pairs": analysis["total_pairs"],
                "error_categories": analysis["error_categories"],
            },
        }
    
    version = create_new_prompt_version(force=force)
    
    if version:
        return {
            "generated": True,
            "version": version.version,
            "rules": version.rules,
            "rules_count": len(version.rules),
        }
    else:
        return {
            "generated": False,
            "message": "No new rules to add",
            "analysis": {
                "total_pairs": analysis["total_pairs"],
                "suggested_rules": analysis["suggested_rules"],
            },
        }


@app.get("/analysis/critiques")
async def get_critique_analysis():
    """Get analysis of all critiques for debugging and insights."""
    from scripts.eval_suite import analyze_golden_pairs
    
    analysis = analyze_golden_pairs()
    
    return {
        "total_pairs": analysis["total_pairs"],
        "analyzed_critiques": analysis["analyzed_critiques"],
        "error_categories": analysis["error_categories"],
        "action_types": analysis["action_types"],
        "domain_patterns": analysis["domain_patterns"],
        "suggested_rules": analysis["suggested_rules"],
    }


# ============================================================================
# Demo Control Endpoints
# ============================================================================

@app.post("/demo/seed")
async def seed_demo_data():
    """
    Seed demo data for all three use cases.
    
    - Wikipedia: 20 pairs (ready for fine-tuning)
    - Hacker News: 19 pairs (one away from trigger)
    - GitHub: 0 pairs (fresh for learning demo)
    """
    from demo_seed import seed_all_demo_data
    
    try:
        seed_all_demo_data()
        
        return {
            "success": True,
            "message": "Demo data seeded successfully",
            "domains": {
                "en.wikipedia.org": {"pairs": 20, "status": "ready_for_finetune"},
                "news.ycombinator.com": {"pairs": 19, "status": "one_away"},
                "github.com": {"pairs": 0, "status": "fresh"},
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/demo/trigger-finetune/{domain}")
async def trigger_domain_finetune(domain: str, background_tasks: BackgroundTasks):
    """
    Add final pair(s) to reach threshold and trigger fine-tuning for a domain.
    """
    from demo_seed import add_one_pair_to_domain
    from db.storage import get_golden_pairs_by_domain
    
    try:
        # Add pairs until we hit threshold
        while True:
            pairs = get_golden_pairs_by_domain(domain)
            if len(pairs) >= FINE_TUNING_THRESHOLD:
                break
            hit_threshold = add_one_pair_to_domain(domain)
            if hit_threshold:
                break
        
        # Check final count
        final_pairs = get_golden_pairs_by_domain(domain)
        
        if len(final_pairs) >= FINE_TUNING_THRESHOLD:
            # Trigger fine-tuning in background
            background_tasks.add_task(trigger_fine_tuning, domain)
            
            return {
                "success": True,
                "domain": domain,
                "pairs_count": len(final_pairs),
                "fine_tuning_triggered": True,
                "message": f"Reached {FINE_TUNING_THRESHOLD} learning pairs! Fine-tuning started for {domain}",
            }
        else:
            return {
                "success": True,
                "domain": domain,
                "pairs_count": len(final_pairs),
                "fine_tuning_triggered": False,
                "message": f"Added learning pairs, now at {len(final_pairs)}/{FINE_TUNING_THRESHOLD}",
            }
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.post("/demo/reset")
async def reset_demo_data():
    """Clear and reseed all demo data."""
    from demo_seed import reset_demo_data
    
    try:
        reset_demo_data()
        return {
            "success": True,
            "message": "Demo data reset successfully",
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@app.get("/demo/status")
async def get_demo_status():
    """Get the current status of all demo domains."""
    from db.storage import get_golden_pairs_by_domain, get_specialist_for_domain, get_all_specialists
    
    domains = ["en.wikipedia.org", "news.ycombinator.com", "github.com"]
    status = {}
    
    # Get all specialists (including training ones)
    all_specialists = get_all_specialists()
    specialists_by_domain = {s["domain"]: s for s in all_specialists}
    
    for domain in domains:
        pairs = get_golden_pairs_by_domain(domain)
        ready_specialist = get_specialist_for_domain(domain)  # Only ready ones
        any_specialist = specialists_by_domain.get(domain)  # Including training
        
        status[domain] = {
            "pairs_count": len(pairs),
            "target": FINE_TUNING_THRESHOLD,
            "progress_percent": min(100, int(len(pairs) / FINE_TUNING_THRESHOLD * 100)),
            "ready_for_finetune": len(pairs) >= FINE_TUNING_THRESHOLD,
            "has_specialist": ready_specialist is not None,
            "specialist_model": ready_specialist.get("model_id") if ready_specialist else None,
            "training_in_progress": any_specialist is not None and any_specialist.get("status") == "training",
            "training_job_id": any_specialist.get("training_job_id") if any_specialist else None,
        }
    
    return {
        "domains": status,
        "total_pairs": sum(s["pairs_count"] for s in status.values()),
        "specialists_ready": sum(1 for s in status.values() if s["has_specialist"]),
        "specialists_training": sum(1 for s in status.values() if s.get("training_in_progress")),
    }


@app.post("/sync-training-status")
async def sync_training_status():
    """
    Check OpenAI for fine-tuning job status and update local database.
    
    This should be called periodically or when user wants to refresh.
    """
    from db.storage import get_all_specialists, update_specialist_status
    from openai import OpenAI
    from datetime import datetime
    
    client = OpenAI()
    updated = []
    
    # Get all specialists with training status
    specialists = get_all_specialists(status="training")
    
    for spec in specialists:
        job_id = spec.get("training_job_id")
        if not job_id:
            continue
        
        try:
            # Check job status with OpenAI
            job = client.fine_tuning.jobs.retrieve(job_id)
            
            if job.status == "succeeded":
                # Job completed! Update with actual model ID
                update_specialist_status(
                    model_id=spec["model_id"],
                    status="ready",
                    ready_at=datetime.now(),
                    new_model_id=job.fine_tuned_model,
                )
                updated.append({
                    "domain": spec["domain"],
                    "job_id": job_id,
                    "new_model_id": job.fine_tuned_model,
                    "status": "ready",
                })
                print(f"✅ Fine-tuning complete for {spec['domain']}: {job.fine_tuned_model}")
                
            elif job.status == "failed":
                update_specialist_status(
                    model_id=spec["model_id"],
                    status="failed",
                )
                updated.append({
                    "domain": spec["domain"],
                    "job_id": job_id,
                    "status": "failed",
                    "error": job.error.message if job.error else "Unknown error",
                })
                print(f"❌ Fine-tuning failed for {spec['domain']}")
                
        except Exception as e:
            print(f"⚠️ Error checking job {job_id}: {str(e)}")
    
    return {
        "checked": len(specialists),
        "updated": updated,
    }


async def trigger_fine_tuning(domain: str):
    """Background task to trigger fine-tuning for a domain."""
    from scripts.export_golden_pairs import export_for_domain
    from db.storage import save_specialist
    
    try:
        print(f"\n🎯 Triggering fine-tuning for {domain}...")
        
        # Export training data
        export_path = export_for_domain(domain)
        if not export_path:
            print(f"   ❌ No training data exported for {domain}")
            return
        
        print(f"   📄 Training data exported to {export_path}")
        
        # Start fine-tuning job
        from openai import OpenAI
        client = OpenAI()
        
        # Upload training file
        with open(export_path, "rb") as f:
            upload_response = client.files.create(file=f, purpose="fine-tune")
        
        print(f"   📤 File uploaded: {upload_response.id}")
        
        # Create fine-tuning job
        job = client.fine_tuning.jobs.create(
            training_file=upload_response.id,
            model="gpt-4o-mini-2024-07-18",
            suffix=f"vapor-{domain.replace('.', '-')[:20]}",
        )
        
        print(f"   🚀 Fine-tuning job started: {job.id}")
        print(f"   📊 Status: {job.status}")
        
        # Register pending specialist
        save_specialist(
            model_id=f"pending:{job.id}",
            domain=domain,
            training_job_id=job.id,
            training_file_id=upload_response.id,
            training_pairs_count=FINE_TUNING_THRESHOLD,
            base_model="gpt-4o-mini-2024-07-18",
            description=f"Specialist for {domain}",
            status="training",
        )
        
    except Exception as e:
        print(f"   ❌ Fine-tuning failed: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    import uvicorn
    
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True
    )
