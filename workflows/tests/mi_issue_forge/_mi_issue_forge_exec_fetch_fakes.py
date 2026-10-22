"""Builders of the fetch tests of mi-issue-forge stage 2: what ``execute.py`` reads from GitHub for a decision.

The leading underscore keeps this module out of host discovery and out of pytest collection. It serves
``execute.py``: new builders of the fetch tests (the pull request's conversation, the optional reads) go here, not into
``_mi_issue_forge_exec_fakes`` or ``_mi_issue_forge_github_fakes``. The shared fakes are frozen: new builders go into the
test's own module, like this one.
"""

from __future__ import annotations

from _mi_issue_forge_github_fakes import FakeGitHub, GhStore, ghc

from mi_issue_forge.github import GhComment, GitHubError

PIXI_LOGIN = "pixi-mimukodik"  # the shipped PIXI_GITHUB_LOGIN


def mention(author: str = "an-engineer", text: str = "please look again", login: str = PIXI_LOGIN) -> GhComment:
    """A pull request comment that mentions Pixi."""
    return ghc(author, f"@{login} {text}")


def store_with_conversation(*comments: GhComment, repo: str = "mi-bolt", number: int = 431) -> GhStore:
    """The happy pull request with a conversation (what ``FakeGitHub.pr_conversation`` returns)."""
    store = GhStore.real().happy(repo, number)
    store.conversations[(repo, number)] = list(comments)
    return store


class ConversationFailsGitHub(FakeGitHub):
    """A fake whose conversation read fails with ``status`` while every other read works (the optional conversation read)."""

    def __init__(self, store: GhStore, status: int = 502) -> None:
        super().__init__(store)
        self.status = status

    async def pr_conversation(self, repo: str, number: int) -> list[GhComment]:
        self.calls.append(("pr_conversation", repo, number))
        raise GitHubError(self.status, "boom")
