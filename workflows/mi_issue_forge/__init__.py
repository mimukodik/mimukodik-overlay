"""mi-issue-forge: every file of the workflow lives in this folder.

``workflow.py`` is the entry the host discovers; the other modules are helpers
it imports as ``mi_issue_forge.<name>`` (the host puts ``workflows/`` on
``sys.path``), and ``data/`` holds the prompt and template files. This file
declares no ``WORKFLOW_NAME``, so discovery ignores it.
"""
