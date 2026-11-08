"""Scheduled and webhook entry, and the naturally batched land workflow."""

from workflows.merge_queue.engine import handler
from workflows.merge_queue.logic import ENTRY_WORKFLOWS

WORKFLOW_NAME = "merge_queue"
WORKFLOW_PRINCIPAL = True
SCHEDULE = {"type": "cron", "cron": "*/30 * * * *", "timezone": "UTC", "input": {}}


def _is(source, key, value):
    return {"source": source, "key": key, "op": "equals", "value": value}


def entry_events(workflows):
    return {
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
                            {
                                "source": "body",
                                "key": "workflow_run.path",
                                "op": "in",
                                "values": list(workflows),
                            },
                            {
                                "source": "body",
                                "key": "workflow_run.event",
                                "op": "in",
                                "values": ["pull_request", "workflow_dispatch"],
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


ENTRY_EVENTS = entry_events(ENTRY_WORKFLOWS)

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
