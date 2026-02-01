"""
Export Golden Pairs to JSONL for OpenAI Fine-tuning

Converts golden pairs from the database into the JSONL format required
for OpenAI fine-tuning jobs.

Format:
{"messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}
"""

import sys
import os
import json
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.storage import get_golden_pairs_by_domain, get_golden_pairs, mark_pairs_as_exported

# Export directory
EXPORT_DIR = Path(__file__).parent.parent / "exports"
EXPORT_DIR.mkdir(exist_ok=True)


# System prompt for fine-tuned model
SPECIALIST_SYSTEM_PROMPT = """You are a web automation specialist trained to navigate and extract information from websites efficiently.

When given a goal and page state:
1. Analyze the current page elements
2. Determine the best action to achieve the goal
3. Respond with a specific action in JSON format

Actions you can take:
- {"action": "click", "target": "description of element to click"}
- {"action": "type", "target": "description of input field", "text": "text to type"}
- {"action": "extract", "target": "description of what to extract"}
- {"action": "done", "result": "the extracted information or confirmation"}

Be precise with your actions and learn from previous mistakes."""


def format_pair_for_training(pair: dict) -> dict:
    """Convert a golden pair to OpenAI fine-tuning format."""
    
    # Build user message with context
    user_content = f"""Goal: {pair.get('task_goal', '')}

Current Page:
- URL: {pair.get('url', '')}
- Title: {pair.get('page_title', '')}

Previous attempt failed because: {pair.get('teacher_critique', '')}

What action should I take to achieve the goal?"""

    # Build assistant response (the correct action)
    assistant_content = pair.get('teacher_fix', '')
    
    # If we have structured healing instruction, use it
    if pair.get('teacher_healing_instruction'):
        assistant_content = pair['teacher_healing_instruction']
    
    # Add lesson if available
    if pair.get('lesson_learned'):
        assistant_content += f"\n\nKey insight: {pair['lesson_learned']}"

    return {
        "messages": [
            {"role": "system", "content": SPECIALIST_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": assistant_content},
        ]
    }


def export_for_domain(domain: str, mark_exported: bool = False) -> str:
    """
    Export golden pairs for a specific domain to JSONL.
    
    Args:
        domain: The domain to export pairs for
        mark_exported: Whether to mark pairs as exported in database
        
    Returns:
        Path to the exported JSONL file, or None if no pairs
    """
    pairs = get_golden_pairs_by_domain(domain)
    
    if not pairs:
        print(f"No pairs found for domain: {domain}")
        return None
    
    # Convert to training format
    training_data = [format_pair_for_training(p) for p in pairs]
    
    # Generate filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_domain = domain.replace(".", "_").replace("/", "_")
    filename = f"{safe_domain}_{len(training_data)}pairs_{timestamp}.jsonl"
    filepath = EXPORT_DIR / filename
    
    # Write JSONL
    with open(filepath, "w") as f:
        for item in training_data:
            f.write(json.dumps(item) + "\n")
    
    print(f"✅ Exported {len(training_data)} pairs to {filepath}")
    
    # Mark as exported if requested
    if mark_exported:
        pair_ids = [p["id"] for p in pairs]
        mark_pairs_as_exported(pair_ids)
        print(f"   Marked {len(pair_ids)} pairs as exported")
    
    return str(filepath)


def export_all_unexported(mark_exported: bool = True) -> list:
    """Export all unexported pairs, grouped by domain."""
    pairs = get_golden_pairs(unexported_only=True)
    
    if not pairs:
        print("No unexported pairs found")
        return []
    
    # Group by domain
    by_domain = {}
    for pair in pairs:
        domain = pair.get("domain", "unknown")
        if domain not in by_domain:
            by_domain[domain] = []
        by_domain[domain].append(pair)
    
    exported_files = []
    for domain, domain_pairs in by_domain.items():
        if len(domain_pairs) >= 10:  # Only export if enough pairs
            filepath = export_for_domain(domain, mark_exported)
            if filepath:
                exported_files.append(filepath)
    
    return exported_files


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Export golden pairs for fine-tuning")
    parser.add_argument("--domain", help="Export pairs for specific domain")
    parser.add_argument("--all", action="store_true", help="Export all unexported pairs")
    parser.add_argument("--mark", action="store_true", help="Mark pairs as exported")
    
    args = parser.parse_args()
    
    if args.domain:
        export_for_domain(args.domain, args.mark)
    elif args.all:
        export_all_unexported(args.mark)
    else:
        print("Usage: python export_golden_pairs.py --domain <domain> [--mark]")
        print("       python export_golden_pairs.py --all [--mark]")
