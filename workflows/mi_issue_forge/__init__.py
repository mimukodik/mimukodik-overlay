"""mi-issue-forge: tracker-driven issue → plan → PR → review → merge, with Pixi as the agent.

The workflow entrypoint lives in `workflows/forge_workflow.py`. This
package holds the tracker-neutral engine and its adapters:

- `engine.py`: the durable state machine (phases, gates, loops).
- `tracker.py`: the issue-tracker contract; `linear_tracker.py` implements it.
- `github.py`, `ci.py`: GitHub REST access and CI evaluation.
- `risk.py`: hard risk rules, classifier merge, sampling.
- `prompts.py`, `messages.py`: agent prompts and tracker comment templates.
"""
