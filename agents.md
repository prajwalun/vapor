# Product Requirements Document: Vapor

## Objective
A system that "compiles" expensive reasoning (o3) into cheap, specialized execution (fine-tuned gpt-4o-mini) via automated web-action distillation.

## Core Features
1. **Shadow Mode**: gpt-4o-mini attempts a Stagehand task.
2. **Teacher Intervention**: If the Student fails, o3-mini analyzes the Browserbase session and provides the correct action.
3. **Distillation Engine**: Logs "Golden Pairs" (State + Action) to W&B Weave.
4. **Auto-Tune**: Trigger OpenAI Fine-tuning once 25 pairs are reached.
5. **Specialist Lab**: A Marimo dashboard showing live traces and the "ROI Ticker."

## Key Workflows
- `src/engine/apprentice.py`: Logic for the student execution.
- `src/engine/teacher.py`: Logic for o3-mini intervention and "Golden Pair" generation.
- `src/api/routes.py`: FastAPI endpoints for the Marimo frontend.