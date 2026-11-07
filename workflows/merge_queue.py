"""Scheduled and webhook entry, and the naturally batched land workflow."""

from workflows.merge_queue.engine import handler

WORKFLOW_NAME = "merge_queue"
WORKFLOW_PRINCIPAL = True
SCHEDULE = {"type": "cron", "cron": "*/30 * * * *", "timezone": "UTC", "input": {}}


def _is(source, key, value):
    return {"source": source, "key": key, "op": "equals", "value": value}


ENTRY_EVENTS = {
    "all": [
        _is("body", "repository.full_name", "mimukodik/agent-native"),
        {
            "any": [
                {
                    "all": [
                        _is("header", "x-github-event", "workflow_run"),
                        _is("body", "action", "completed"),
                        {
                            "source": "body",
                            "key": "workflow_run.conclusion",
                            "op": "in",
                            "values": ["success", "neutral", "skipped"],
                        },
                    ]
                },
                {
                    "all": [
                        _is("header", "x-github-event", "pull_request"),
                        _is("body", "action", "ready_for_review"),
                    ]
                },
                {
                    "all": [
                        _is("header", "x-github-event", "pull_request"),
                        _is("body", "action", "unlabeled"),
                        _is("body", "label.name", "hold"),
                    ]
                },
                {
                    "all": [
                        _is("header", "x-github-event", "pull_request"),
                        _is("body", "action", "edited"),
                        {"source": "body", "key": "changes.base", "op": "exists"},
                    ]
                },
            ]
        },
    ]
}

WEBHOOKS = [
    {
        "slug": "merge-queue",
        "provider": "github",
        "auth": {"type": "github", "secret_ref": "MERGE_QUEUE_WEBHOOK_SECRET"},
        "trigger_key": {"type": "header", "header": "X-GitHub-Delivery"},
        "allowed_methods": ["POST"],
        "allowed_content_types": ["application/json"],
        "filter": ENTRY_EVENTS,
    }
]
