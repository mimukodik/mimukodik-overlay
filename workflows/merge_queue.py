"""Scheduled entry and single-member land workflow."""

from workflows.merge_queue.engine import handler

WORKFLOW_NAME = "merge_queue"
WORKFLOW_PRINCIPAL = True
SCHEDULE = {"type": "cron", "cron": "*/2 * * * *", "timezone": "UTC", "input": {}}
