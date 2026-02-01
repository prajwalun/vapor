-- Vapor Database Schema
-- SQLite schema for storing Golden Pairs and Specialist Registry

-- Golden Pairs Table
-- Stores (State + Action) training examples from Teacher corrections
CREATE TABLE IF NOT EXISTS golden_pairs (
    id TEXT PRIMARY KEY,
    
    -- Task context
    task_goal TEXT NOT NULL,
    url TEXT NOT NULL,
    domain TEXT,  -- e.g., 'zillow.com', 'linkedin.com'
    page_title TEXT,
    
    -- Student's failed attempt
    student_fail_dom TEXT NOT NULL,  -- DOM snapshot when failure occurred
    student_reasoning TEXT,
    student_action TEXT,
    student_action_input TEXT,
    
    -- Teacher's correction
    teacher_fix TEXT NOT NULL,  -- The correct action
    teacher_critique TEXT,
    teacher_healing_instruction TEXT,
    teacher_reasoning TEXT,
    teacher_confidence REAL DEFAULT 0.0,
    lesson_learned TEXT,  -- Permanent rule for avoiding this mistake
    
    -- Metadata
    session_id TEXT,
    step_number INTEGER DEFAULT 0,
    source TEXT DEFAULT 'teacher_correction',  -- 'teacher_correction', 'human_annotation'
    
    -- Training status
    exported_for_training INTEGER DEFAULT 0,  -- Boolean: has been exported to JSONL
    included_in_job TEXT,  -- Fine-tune job ID if included
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for efficient domain-based queries (for Specialist routing)
CREATE INDEX IF NOT EXISTS idx_golden_pairs_domain ON golden_pairs(domain);

-- Index for training status queries
CREATE INDEX IF NOT EXISTS idx_golden_pairs_exported ON golden_pairs(exported_for_training);

-- Index for session tracking
CREATE INDEX IF NOT EXISTS idx_golden_pairs_session ON golden_pairs(session_id);


-- Specialist Registry Table
-- Tracks fine-tuned models and their domains
CREATE TABLE IF NOT EXISTS specialists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- Model identification
    model_id TEXT NOT NULL UNIQUE,  -- e.g., 'ft:gpt-4o-mini:vapor:abc123'
    base_model TEXT DEFAULT 'gpt-4o-mini',
    
    -- Domain/task specialization
    domain TEXT,  -- e.g., 'zillow.com' or 'login' for task-type
    task_type TEXT,  -- e.g., 'navigation', 'form_fill', 'search'
    description TEXT,
    
    -- Training metadata
    training_pairs_count INTEGER DEFAULT 0,
    training_job_id TEXT,
    training_file_id TEXT,
    
    -- Performance metrics
    success_rate REAL DEFAULT 0.0,
    avg_steps REAL DEFAULT 0.0,
    total_uses INTEGER DEFAULT 0,
    
    -- Status
    status TEXT DEFAULT 'training',  -- 'training', 'ready', 'deprecated', 'failed'
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    ready_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for domain lookups (Specialist routing)
CREATE INDEX IF NOT EXISTS idx_specialists_domain ON specialists(domain);

-- Index for status queries
CREATE INDEX IF NOT EXISTS idx_specialists_status ON specialists(status);


-- Fine-Tune Jobs Table
-- Tracks OpenAI fine-tuning job status
CREATE TABLE IF NOT EXISTS fine_tune_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- OpenAI job info
    job_id TEXT NOT NULL UNIQUE,
    file_id TEXT,
    
    -- Configuration
    base_model TEXT DEFAULT 'gpt-4o-mini',
    suffix TEXT,  -- Custom suffix for the model name
    
    -- Training data
    training_pairs_count INTEGER DEFAULT 0,
    golden_pair_ids TEXT,  -- JSON array of included golden pair IDs
    
    -- Status tracking
    status TEXT DEFAULT 'pending',  -- 'pending', 'running', 'succeeded', 'failed', 'cancelled'
    error_message TEXT,
    
    -- Result
    fine_tuned_model TEXT,  -- The resulting model ID
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for status queries
CREATE INDEX IF NOT EXISTS idx_fine_tune_jobs_status ON fine_tune_jobs(status);


-- Usage Statistics Table
-- Tracks model usage for ROI calculation
CREATE TABLE IF NOT EXISTS usage_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- Model info
    model_id TEXT NOT NULL,
    is_specialist INTEGER DEFAULT 0,  -- Boolean: is this a fine-tuned model
    
    -- Task info
    session_id TEXT,
    goal TEXT,
    domain TEXT,
    
    -- Performance
    success INTEGER DEFAULT 0,  -- Boolean
    steps_taken INTEGER DEFAULT 0,
    execution_time_ms INTEGER DEFAULT 0,
    
    -- Cost tracking (in tokens)
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    estimated_cost_usd REAL DEFAULT 0.0,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for model performance queries
CREATE INDEX IF NOT EXISTS idx_usage_stats_model ON usage_stats(model_id);

-- Index for domain performance queries
CREATE INDEX IF NOT EXISTS idx_usage_stats_domain ON usage_stats(domain);


-- Prompt Versions Table
-- Tracks evolution of the Apprentice system prompt
CREATE TABLE IF NOT EXISTS prompt_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    
    -- Version info
    version INTEGER NOT NULL UNIQUE,
    
    -- Rules learned from critiques
    rules TEXT,  -- JSON array of learned rules
    source_critiques TEXT,  -- JSON array of critiques that led to rules
    
    -- Performance metrics
    accuracy REAL DEFAULT 0.0,
    total_tasks INTEGER DEFAULT 0,
    successful_tasks INTEGER DEFAULT 0,
    
    -- Status
    is_active INTEGER DEFAULT 0,  -- Boolean: is this the current version
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index for version lookups
CREATE INDEX IF NOT EXISTS idx_prompt_versions_version ON prompt_versions(version);
CREATE INDEX IF NOT EXISTS idx_prompt_versions_active ON prompt_versions(is_active);


-- View: ROI Summary
-- Calculates cost savings from using Specialists vs base model
CREATE VIEW IF NOT EXISTS roi_summary AS
SELECT 
    domain,
    COUNT(*) as total_tasks,
    SUM(CASE WHEN is_specialist = 1 THEN 1 ELSE 0 END) as specialist_tasks,
    SUM(CASE WHEN is_specialist = 0 THEN 1 ELSE 0 END) as base_model_tasks,
    AVG(CASE WHEN success = 1 THEN 1.0 ELSE 0.0 END) * 100 as success_rate,
    SUM(estimated_cost_usd) as total_cost,
    AVG(steps_taken) as avg_steps
FROM usage_stats
GROUP BY domain;
