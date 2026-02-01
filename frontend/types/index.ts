/**
 * Vapor TypeScript Types
 * 
 * These interfaces mirror the backend Pydantic models in backend/models/
 * for type safety across the full stack.
 */

// ============================================================================
// Enums
// ============================================================================

export type ActionType = 'click' | 'type' | 'navigate' | 'extract' | 'scroll' | 'wait' | 'custom';

export type TraceEventType = 'student' | 'teacher' | 'optimizer' | 'system' | 'error' | 'success' | 'critique' | 'healing' | 'router' | 'optimization';

export type SpecialistStatus = 'training' | 'ready' | 'deprecated' | 'failed';

export type FineTuneJobStatus = 'pending' | 'running' | 'succeeded' | 'failed' | 'cancelled';

// ============================================================================
// Neural Trace Types
// ============================================================================

export interface TraceEventMetadata {
  // Common fields
  step?: number;
  action?: string;
  action_input?: string;
  
  // Teacher-specific
  confidence?: number;
  error_category?: string;
  lesson_learned?: string;
  flawed_step_number?: number;
  
  // Golden Pair
  pair_id?: string;
  verified?: boolean;
  
  // Model info
  model?: string;
  
  // Error info
  failed?: boolean;
  
  // Allow additional fields
  [key: string]: unknown;
}

export interface TraceEvent {
  id: string;
  type: TraceEventType;
  message: string;
  timestamp: string;
  session_id: string;
  metadata?: TraceEventMetadata;
}

// ============================================================================
// ReAct Step
// ============================================================================

export interface ReActStep {
  step_number: number;
  reasoning: string;
  action: string;
  action_input: string;
  observation?: string;
  success: boolean;
  timestamp: string;
}

// ============================================================================
// Golden Pair Types
// ============================================================================

export interface GoldenPair {
  id: string;
  url: string;
  goal: string;
  dom_snapshot: string;
  page_title: string;
  
  // Incorrect action (what the student tried)
  incorrect_reasoning: string;
  incorrect_action: string;
  incorrect_action_input: string;
  
  // Correct action (from teacher)
  correct_reasoning: string;
  correct_action: string;
  correct_action_input: string;
  
  // Teacher's analysis
  critique: string;
  healing_instruction: string;
  
  // Metadata
  session_id: string;
  created_at: string;
  source: string;
  domain: string;
}

// Database version of GoldenPair
export interface GoldenPairDB {
  id: string;
  task_goal: string;
  url: string;
  domain?: string;
  page_title?: string;
  student_fail_dom: string;
  student_reasoning?: string;
  student_action?: string;
  student_action_input?: string;
  teacher_fix: string;
  teacher_critique?: string;
  teacher_healing_instruction?: string;
  teacher_reasoning?: string;
  teacher_confidence?: number;
  session_id?: string;
  step_number?: number;
  exported_for_training: number;
  included_in_job?: string;
  created_at: string;
  updated_at: string;
}

// ============================================================================
// Specialist Types
// ============================================================================

export interface Specialist {
  id: number;
  model_id: string;
  base_model: string;
  domain?: string;
  task_type?: string;
  description?: string;
  training_pairs_count: number;
  training_job_id?: string;
  training_file_id?: string;
  success_rate: number;
  avg_steps: number;
  total_uses: number;
  status: SpecialistStatus;
  created_at: string;
  ready_at?: string;
  updated_at: string;
}

export interface SpecialistsResponse {
  total: number;
  ready: number;
  training: number;
  specialists: Specialist[];
}

// ============================================================================
// Fine-Tune Job Types
// ============================================================================

export interface FineTuneJob {
  id: number;
  job_id: string;
  file_id?: string;
  base_model: string;
  suffix?: string;
  training_pairs_count: number;
  golden_pair_ids?: string;
  status: FineTuneJobStatus;
  error_message?: string;
  fine_tuned_model?: string;
  created_at: string;
  started_at?: string;
  finished_at?: string;
  updated_at: string;
}

// ============================================================================
// API Response Types
// ============================================================================

export interface DistillRequest {
  url: string;
  goal: string;
  model?: 'gpt-4o-mini' | 'gpt-4o';  // Model selection: Operator vs Optimizer
  use_specialist?: boolean;  // Whether to route to fine-tuned specialists
}

export interface DistillResponse {
  session_id: string;
  status: 'started' | 'error';
  message: string;
  debug_url?: string;  // Browserbase live debug URL for iframe embedding
}

export interface StatsResponse {
  golden_pairs_total: number;
  golden_pairs_ready: number;
  golden_pairs_exported: number;
  fine_tuning_threshold: number;
  progress_percentage: number;
  ready_for_fine_tuning: boolean;
  ready_specialists: number;
  training_in_progress: boolean;
  active_training_jobs: number;
  total_tasks_completed: number;
  overall_success_rate: number;
  estimated_training_cost: number;
  
  // Cost analytics from Weave traces
  total_cost_usd?: number;
  operator_cost_usd?: number;
  optimizer_cost_usd?: number;
  specialist_cost_usd?: number;
  projected_savings_usd?: number;
  savings_percentage?: number;
  optimizer_interventions?: number;
  healing_success_rate?: number;
}

export interface HealthResponse {
  status: 'healthy' | 'degraded';
  checks: {
    browserbase_api_key: boolean;
    browserbase_project_id: boolean;
    openai_api_key: boolean;
    weave_initialized: boolean;
  };
}

export interface GoldenPairsResponse {
  count: number;
  total: number;
  pairs: GoldenPairDB[];
}

export interface ExportResponse {
  count?: number;
  format?: string;
  pair_ids?: string[];
  data?: string;
  error?: string;
  total_pairs?: number;
  unexported_pairs?: number;
}

export interface TriggerFineTuneResponse {
  triggered: boolean;
  job_id?: string;
  message?: string;
  error?: string;
  status?: {
    golden_pairs_ready: number;
    threshold: number;
  };
}

export interface BroadcasterStats {
  active_sessions: number;
  global_subscribers: number;
  sessions: Record<string, {
    subscribers: number;
    events: number;
  }>;
}

// ============================================================================
// Error Types
// ============================================================================

export interface ApiError {
  detail?: string;
  message?: string;
  error?: string;
}

// ============================================================================
// Prompt Version Types
// ============================================================================

export interface PromptVersion {
  version: number;
  created_at: string;
  rules: string[];
  source_critiques: string[];
  accuracy: number;
  total_tasks: number;
  successful_tasks: number;
}

export interface PromptVersionsResponse {
  current_version: number;
  total_versions: number;
  versions: PromptVersion[];
}

export interface CurrentPromptResponse {
  version: number;
  rules: string[];
  rules_count: number;
  accuracy: number;
  prompt_preview: string;
}

export interface CritiqueAnalysisResponse {
  total_pairs: number;
  analyzed_critiques: number;
  error_categories: Record<string, number>;
  action_types: Record<string, number>;
  domain_patterns: Record<string, {
    count: number;
    error_categories: Record<string, number>;
    top_critiques: string[];
  }>;
  suggested_rules: string[];
}
