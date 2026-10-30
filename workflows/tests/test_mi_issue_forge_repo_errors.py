"""Repository probe errors are included in planner questions."""

from _mi_issue_forge_fakes import answer, default_plan
from test_mi_issue_forge_engine import bodies, happy_world, run

from workflows.mi_issue_forge.github import GitHubError


def test_missing_repository_error_is_in_question():
    world = happy_world()
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/missing"]),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["input"] = [answer("Use acme/api.")]
    assert run(world)["status"] == "merged"
    assert (
        "I cannot reach repository acme/missing from the plan (GitHub API 404: Not Found). Which repository should I use?"
        in bodies(world)
    )
    assert world.roles().count("planner") == 2


def test_long_repository_error_is_in_question():
    world = happy_world()
    original_repo = world.github.repo

    def repo(name):
        if name == "acme/missing":
            raise GitHubError(403, "Resource not accessible by integration")
        return original_repo(name)

    world.github.repo = repo
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/missing"]),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["input"] = [answer("Use acme/api.")]
    run(world)
    assert (
        "I cannot reach repository acme/missing from the plan (GitHub API 403: Resource not accessible by integration). Which repository should I use?"
        in bodies(world)
    )


def test_two_unreachable_repositories_keep_their_own_errors():
    world = happy_world()
    original_repo = world.github.repo

    def repo(name):
        if name == "acme/private":
            raise GitHubError(403, "Resource not accessible by integration")
        return original_repo(name)

    world.github.repo = repo
    world.responses["planner"] = [
        lambda w, t, k: default_plan(["acme/missing", "acme/private"]),
        lambda w, t, k: default_plan(["acme/api"]),
    ]
    world.humans["input"] = [answer("Use acme/api.")]
    run(world)
    assert (
        "- I cannot reach repository acme/missing from the plan (GitHub API 404: Not Found). Which repository should I use?\n- I cannot reach repository acme/private from the plan (GitHub API 403: Resource not accessible by integration). Which repository should I use?"
        in bodies(world)
    )
