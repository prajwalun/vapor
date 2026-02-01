"""
Specialist Factory for Vapor

Manages the automatic fine-tuning pipeline:
1. Checks if enough Golden Pairs are available
2. Uploads training data to OpenAI
3. Starts fine-tuning job
4. Polls for completion
5. Registers the new Specialist

This closes the "Self-Improving" loop by actually training specialized models.
"""

import os
import json
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

import weave
from openai import AsyncOpenAI

from db.storage import (
    get_golden_pairs_count,
    get_unexported_pairs,
    mark_pairs_exported,
    save_specialist,
    update_specialist_status,
    save_fine_tune_job,
    update_fine_tune_job,
    get_pending_jobs,
    get_database_stats,
)
from engine.distiller import (
    export_training_data,
    create_temp_training_file,
    validate_training_data,
    estimate_training_cost,
)


# Fine-tuning threshold
FINE_TUNE_THRESHOLD = 25

# Specialist Registry file (for quick access without DB)
REGISTRY_PATH = Path(__file__).parent.parent / "specialist_registry.json"


class SpecialistFactory:
    """
    Factory for creating specialized fine-tuned models.
    
    Automates the entire fine-tuning pipeline:
    1. Monitor Golden Pairs count
    2. Export training data when threshold reached
    3. Upload to OpenAI
    4. Start fine-tuning job
    5. Poll for completion
    6. Register the new Specialist
    
    Usage:
        factory = SpecialistFactory()
        
        # Check if ready to train
        if factory.should_trigger_fine_tune():
            job_id = await factory.start_fine_tune()
            await factory.poll_until_complete(job_id)
    """
    
    def __init__(self, threshold: int = FINE_TUNE_THRESHOLD):
        """
        Initialize the Specialist Factory.
        
        Args:
            threshold: Minimum Golden Pairs needed to trigger fine-tuning
        """
        self.threshold = threshold
        self.openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
        # Ensure registry file exists
        self._ensure_registry_exists()
    
    def _ensure_registry_exists(self) -> None:
        """Ensure the specialist registry JSON file exists."""
        if not REGISTRY_PATH.exists():
            self._save_registry({
                "specialists": {},
                "default_model": "gpt-4o-mini",
                "pending_jobs": [],
                "last_updated": datetime.now().isoformat(),
            })
    
    def _load_registry(self) -> Dict[str, Any]:
        """Load the specialist registry."""
        with open(REGISTRY_PATH, 'r') as f:
            return json.load(f)
    
    def _save_registry(self, registry: Dict[str, Any]) -> None:
        """Save the specialist registry."""
        registry['last_updated'] = datetime.now().isoformat()
        with open(REGISTRY_PATH, 'w') as f:
            json.dump(registry, f, indent=2)
    
    def should_trigger_fine_tune(self, domain: Optional[str] = None) -> bool:
        """
        Check if fine-tuning should be triggered.
        
        Args:
            domain: Optional domain filter
            
        Returns:
            True if enough Golden Pairs are available
        """
        count = get_golden_pairs_count(domain=domain, unexported_only=True)
        return count >= self.threshold
    
    def get_training_status(self) -> Dict[str, Any]:
        """
        Get the current training pipeline status.
        
        Returns:
            Status dictionary with counts and readiness
        """
        stats = get_database_stats()
        
        return {
            "golden_pairs_total": stats['total_golden_pairs'],
            "golden_pairs_ready": stats['unexported_pairs'],
            "threshold": self.threshold,
            "ready_for_training": stats['unexported_pairs'] >= self.threshold,
            "progress_percentage": min(100, (stats['unexported_pairs'] / self.threshold) * 100),
            "ready_specialists": stats['ready_specialists'],
            "training_in_progress": stats['active_jobs'] > 0,
            "estimated_cost": estimate_training_cost(stats['unexported_pairs']),
        }
    
    @weave.op()
    async def start_fine_tune(
        self,
        domain: Optional[str] = None,
        suffix: Optional[str] = None,
    ) -> str:
        """
        Start a fine-tuning job.
        
        Args:
            domain: Optional domain filter for domain-specific Specialist
            suffix: Optional suffix for the model name
            
        Returns:
            The fine-tuning job ID
            
        Raises:
            ValueError: If not enough Golden Pairs available
        """
        print("\n" + "="*60)
        print("🏭 SPECIALIST FACTORY: Starting Fine-Tune Pipeline")
        print("="*60 + "\n")
        
        # Step 1: Export training data
        print("📦 Step 1: Exporting training data...")
        try:
            jsonl_content, pair_ids, count = export_training_data(
                domain=domain,
                min_pairs=self.threshold,
            )
        except ValueError as e:
            print(f"❌ Not enough data: {e}")
            raise
        
        # Step 2: Validate training data
        print("\n✓ Step 2: Validating training data...")
        is_valid, errors = validate_training_data(jsonl_content)
        if not is_valid:
            print(f"❌ Validation failed: {errors[:3]}")  # Show first 3 errors
            raise ValueError(f"Training data validation failed: {errors[0]}")
        
        # Step 3: Create temp file and upload to OpenAI
        print("\n📤 Step 3: Uploading to OpenAI...")
        temp_file_path = create_temp_training_file(jsonl_content)
        
        try:
            with open(temp_file_path, 'rb') as f:
                file_response = await self.openai_client.files.create(
                    file=f,
                    purpose="fine-tune",
                )
            file_id = file_response.id
            print(f"   ✓ File uploaded: {file_id}")
        finally:
            # Clean up temp file
            os.unlink(temp_file_path)
        
        # Step 4: Start fine-tuning job
        print("\n🚀 Step 4: Starting fine-tuning job...")
        
        model_suffix = suffix or f"vapor-{domain or 'general'}"
        
        job_response = await self.openai_client.fine_tuning.jobs.create(
            training_file=file_id,
            model="gpt-4o-mini-2024-07-18",
            suffix=model_suffix,
            hyperparameters={
                "n_epochs": 3,
            },
        )
        
        job_id = job_response.id
        print(f"   ✓ Job started: {job_id}")
        
        # Step 5: Save to database and registry
        print("\n💾 Step 5: Saving job record...")
        
        # Save to database
        save_fine_tune_job(
            job_id=job_id,
            file_id=file_id,
            training_pairs_count=count,
            golden_pair_ids=pair_ids,
            base_model="gpt-4o-mini-2024-07-18",
            suffix=model_suffix,
            status="pending",
        )
        
        # Mark pairs as exported
        mark_pairs_exported(pair_ids, job_id)
        
        # Update registry
        registry = self._load_registry()
        registry['pending_jobs'].append({
            "job_id": job_id,
            "file_id": file_id,
            "domain": domain,
            "pairs_count": count,
            "started_at": datetime.now().isoformat(),
        })
        self._save_registry(registry)
        
        print(f"\n✅ Fine-tuning job started successfully!")
        print(f"   Job ID: {job_id}")
        print(f"   Training pairs: {count}")
        print(f"   Estimated cost: ${estimate_training_cost(count):.2f}")
        print("\n" + "="*60 + "\n")
        
        return job_id
    
    @weave.op()
    async def poll_job_status(self, job_id: str) -> Dict[str, Any]:
        """
        Poll the status of a fine-tuning job.
        
        Args:
            job_id: The OpenAI fine-tuning job ID
            
        Returns:
            Job status dictionary
        """
        job = await self.openai_client.fine_tuning.jobs.retrieve(job_id)
        
        status = {
            "job_id": job_id,
            "status": job.status,
            "fine_tuned_model": job.fine_tuned_model,
            "error": job.error.message if job.error else None,
            "created_at": job.created_at,
            "finished_at": job.finished_at,
            "trained_tokens": job.trained_tokens,
        }
        
        # Update database
        update_fine_tune_job(
            job_id=job_id,
            status=job.status,
            fine_tuned_model=job.fine_tuned_model,
            error_message=job.error.message if job.error else None,
            finished_at=datetime.fromtimestamp(job.finished_at) if job.finished_at else None,
        )
        
        return status
    
    @weave.op()
    async def poll_until_complete(
        self,
        job_id: str,
        poll_interval: int = 60,
        max_polls: int = 120,  # 2 hours max
    ) -> Dict[str, Any]:
        """
        Poll a fine-tuning job until it completes.
        
        Args:
            job_id: The OpenAI fine-tuning job ID
            poll_interval: Seconds between polls
            max_polls: Maximum number of poll attempts
            
        Returns:
            Final job status
        """
        print(f"\n⏳ Polling job {job_id} (every {poll_interval}s)...")
        
        for i in range(max_polls):
            status = await self.poll_job_status(job_id)
            
            print(f"   [{i+1}/{max_polls}] Status: {status['status']}")
            
            if status['status'] == 'succeeded':
                print(f"\n🎉 Fine-tuning complete!")
                print(f"   Model ID: {status['fine_tuned_model']}")
                
                # Register the new Specialist
                await self._register_specialist(job_id, status)
                
                return status
            
            elif status['status'] == 'failed':
                print(f"\n❌ Fine-tuning failed: {status['error']}")
                return status
            
            elif status['status'] == 'cancelled':
                print(f"\n⚠️ Fine-tuning cancelled")
                return status
            
            # Wait before next poll
            await asyncio.sleep(poll_interval)
        
        print(f"\n⚠️ Max polls reached, job still in progress")
        return await self.poll_job_status(job_id)
    
    async def _register_specialist(
        self,
        job_id: str,
        status: Dict[str, Any],
    ) -> None:
        """
        Register a newly trained Specialist model.
        
        AUTOMATIC REGISTRATION:
        =======================
        Once an OpenAI fine-tuning job completes successfully, this method:
        1. Extracts the new model ID from the job status
        2. Saves to SQLite specialist_registry table (primary)
        3. Updates specialist_registry.json (backup for fast lookups)
        4. Emits SSE event so the UI knows a new specialist is ready
        
        The new specialist is immediately available for routing - the next
        task on this domain will automatically use the fine-tuned model.
        
        Args:
            job_id: The fine-tuning job ID
            status: The job status with the new model ID
        """
        from engine.broadcaster import emit_system
        
        model_id = status['fine_tuned_model']
        
        # Get job info from registry
        registry = self._load_registry()
        job_info = next(
            (j for j in registry['pending_jobs'] if j['job_id'] == job_id),
            {}
        )
        
        domain = job_info.get('domain', 'general')
        pairs_count = job_info.get('pairs_count', 0)
        
        # Save to SQLite database (PRIMARY storage)
        save_specialist(
            model_id=model_id,
            domain=domain,
            training_job_id=job_id,
            training_file_id=job_info.get('file_id', ''),
            training_pairs_count=pairs_count,
            description=f"Fine-tuned specialist for {domain}",
            status="ready",
        )
        
        # Update status with ready_at timestamp
        update_specialist_status(
            model_id=model_id,
            status="ready",
            ready_at=datetime.now(),
        )
        
        # Update JSON registry (BACKUP for fast lookups)
        registry['specialists'][domain] = {
            "model_id": model_id,
            "job_id": job_id,
            "pairs_count": pairs_count,
            "created_at": datetime.now().isoformat(),
            "status": "ready",
        }
        
        # Remove from pending
        registry['pending_jobs'] = [
            j for j in registry['pending_jobs'] if j['job_id'] != job_id
        ]
        
        self._save_registry(registry)
        
        # Emit SSE event for UI notification
        # Note: Using asyncio to emit in sync context
        asyncio.create_task(emit_system(
            session_id="global",
            message=f"Specialist graduated: {domain} specialist is now ready!",
            domain=domain,
            model_id=model_id,
            pairs_count=pairs_count,
            specialist_graduated=True,
        ))
        
        print(f"\n{'='*60}")
        print(f"🎓 SPECIALIST GRADUATED")
        print(f"{'='*60}")
        print(f"   Domain: {domain}")
        print(f"   Model: {model_id}")
        print(f"   Training Pairs: {pairs_count}")
        print(f"   Status: READY for routing")
        print(f"{'='*60}\n")
    
    def get_specialist_for_domain(self, domain: str) -> Optional[str]:
        """
        Get the Specialist model ID for a domain.
        
        Args:
            domain: The domain to look up (e.g., 'zillow.com')
            
        Returns:
            The fine-tuned model ID if available, None otherwise
        """
        registry = self._load_registry()
        
        specialist = registry['specialists'].get(domain)
        if specialist:
            return specialist['model_id']
        
        # Check for a general specialist
        general = registry['specialists'].get('general')
        if general:
            return general['model_id']
        
        return None
    
    def list_specialists(self) -> Dict[str, Any]:
        """List all registered Specialists."""
        registry = self._load_registry()
        return registry['specialists']
    
    async def check_and_trigger_fine_tune(
        self,
        domain: Optional[str] = None,
    ) -> Optional[str]:
        """
        Check if fine-tuning should be triggered and start if ready.
        
        This is the main entry point for automatic fine-tuning.
        
        Args:
            domain: Optional domain filter
            
        Returns:
            Job ID if fine-tuning was started, None otherwise
        """
        if self.should_trigger_fine_tune(domain):
            print(f"\n🔔 Fine-tuning threshold reached! Starting training...")
            job_id = await self.start_fine_tune(domain=domain)
            
            # Start polling in background (don't block)
            # In production, this would be a separate background task
            asyncio.create_task(self.poll_until_complete(job_id))
            
            return job_id
        
        return None


# ============================================================================
# Convenience Functions
# ============================================================================

async def check_and_trigger_fine_tune(domain: Optional[str] = None) -> Optional[str]:
    """
    Check if fine-tuning should be triggered and start if ready.
    
    Convenience function that creates a SpecialistFactory instance.
    
    Args:
        domain: Optional domain filter
        
    Returns:
        Job ID if fine-tuning was started, None otherwise
    """
    factory = SpecialistFactory()
    return await factory.check_and_trigger_fine_tune(domain)


def get_specialist_model(domain: str) -> Optional[str]:
    """
    Get the Specialist model for a domain.
    
    Quick lookup from the registry file.
    
    Args:
        domain: The domain to look up
        
    Returns:
        Model ID if available, None otherwise
    """
    factory = SpecialistFactory()
    return factory.get_specialist_for_domain(domain)


def get_training_status() -> Dict[str, Any]:
    """Get the current training pipeline status."""
    factory = SpecialistFactory()
    return factory.get_training_status()
