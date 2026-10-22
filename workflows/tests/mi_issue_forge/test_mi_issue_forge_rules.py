"""Decision-test traceability: every behaviour rule has a test that is marked with it.

The registry ``rules.json`` lists the rules of the documentation (stage-1 rows, stage-2 rows E1-E25 and their
variants, the merge conditions, the decisions D-n). Each test in this folder carries
``@pytest.mark.rule("E20", "D-<number>")`` with the rule(s) it protects, or ``@pytest.mark.no_rule("why")`` when it
protects no rule of the registry (plumbing, fakes, document hashes). This file reads the test sources (AST, so
the result does not depend on which tests pytest selected) and fails, naming every hit:

    D-<number> (E20, E19, E21): nincs teszt          a rule with no marked test
    ismeretlen szabály: E26 (…)               a marker names a rule the registry does not have
    jelöletlen teszt: …                       a test with neither marker
    a rule jelölés csak szöveg lehet: …       a marker argument that is not a string literal
    E20: a kódban nincs E20_MERGED            a reason / comment code of the registry that the code lacks

The overlay CI cannot see the documentation repository, so the registry lives here; the repository
mimukodik/mi-issue-forge (tools/rules_sync.py check) proves that it equals the rules listed in the docs.
"""

from __future__ import annotations

import ast
import json
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CODE_DIR = HERE.parents[1] / "mi_issue_forge"
REGISTRY = HERE / "rules.json"
KINDS = {"stage1_row", "stage2_row", "variant", "merge_condition", "decision"}

pytestmark = pytest.mark.no_rule("the guard of the rule registry itself")


# ---- reading the markers -------------------------------------------------------------------------------------


class Marks:
    """The rule / no_rule markers found on one test (or one class, or one module)."""

    def __init__(self) -> None:
        self.rules: list[str] = []
        self.no_rule: list[str] = []
        self.errors: list[str] = []
        self.counts_as_marked = False

    @property
    def marked(self) -> bool:
        return bool(self.rules or self.no_rule)

    def merge(self, other: "Marks") -> None:
        self.rules += other.rules
        self.no_rule += other.no_rule
        self.errors += other.errors


def _marker_name(node: ast.expr) -> str | None:
    """"rule" for ``pytest.mark.rule(...)``, "no_rule" for ``pytest.mark.no_rule(...)``, else None."""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr in ("rule", "no_rule")
        and isinstance(func.value, ast.Attribute)
        and func.value.attr == "mark"
    ):
        return func.attr
    return None


def _read_marker(node: ast.expr, where: str) -> Marks:
    marks = Marks()
    name = _marker_name(node)
    if name is None:
        return marks
    assert isinstance(node, ast.Call)
    args = node.args
    if node.keywords or not args or not all(
        isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value for a in args
    ):
        marks.errors.append(f"a rule jelölés csak szöveg lehet: {where}")
        return marks
    values = [a.value for a in args if isinstance(a, ast.Constant)]
    if name == "rule":
        marks.rules += values
    else:
        marks.no_rule += values
    return marks


def _read_marker_list(node: ast.expr, where: str) -> Marks:
    """A ``pytestmark`` value or a ``marks=`` value: one marker or a list of markers."""
    marks = Marks()
    items = node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node]
    for item in items:
        marks.merge(_read_marker(item, where))
    return marks


def _decorator_marks(decorators: list[ast.expr], where: str) -> tuple[Marks, Marks, bool]:
    """(own markers, markers of the parameters, whether every parameter of a parametrize carries a marker)."""
    own = Marks()
    params = Marks()
    every_param_marked = False
    for dec in decorators:
        own.merge(_read_marker(dec, where))
        if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr == "parametrize"):
            continue
        values = dec.args[1] if len(dec.args) > 1 else None
        if not isinstance(values, (ast.List, ast.Tuple)) or not values.elts:
            continue
        per_param = []
        for elt in values.elts:
            found = Marks()
            if isinstance(elt, ast.Call) and isinstance(elt.func, ast.Attribute) and elt.func.attr == "param":
                for kw in elt.keywords:
                    if kw.arg == "marks":
                        found.merge(_read_marker_list(kw.value, where))
            per_param.append(found)
            params.merge(found)
        if all(found.marked for found in per_param):
            every_param_marked = True
    return own, params, every_param_marked


def _module_marks(tree: ast.Module, where: str) -> Marks:
    marks = Marks()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets):
            marks.merge(_read_marker_list(node.value, where))
    return marks


def _class_marks(node: ast.ClassDef, where: str) -> Marks:
    marks = Marks()
    own, _params, _every = _decorator_marks(node.decorator_list, where)
    marks.merge(own)
    for stmt in node.body:
        if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets):
            marks.merge(_read_marker_list(stmt.value, where))
    return marks


def collect(tests_dir: Path) -> tuple[dict[str, Marks], list[str]]:
    """Every test function of ``test_*.py`` in the folder: ``{"file::name": Marks}``, plus the marker errors."""
    result: dict[str, Marks] = {}
    errors: list[str] = []
    for path in sorted(tests_dir.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module = _module_marks(tree, path.name)

        def visit(body: list[ast.stmt], inherited: Marks, prefix: str) -> None:
            for node in body:
                if isinstance(node, ast.ClassDef):
                    if node.name.startswith("Test"):
                        inner = Marks()
                        inner.merge(inherited)
                        inner.merge(_class_marks(node, f"{path.name}::{node.name}"))
                        visit(node.body, inner, f"{prefix}{node.name}::")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                    where = f"{path.name}::{prefix}{node.name}"
                    own, params, every_param_marked = _decorator_marks(node.decorator_list, where)
                    marks = Marks()
                    marks.merge(inherited)
                    marks.merge(own)
                    marks.merge(params)
                    marks.counts_as_marked = inherited.marked or own.marked or every_param_marked
                    result[where] = marks

        visit(tree.body, module, "")
    for marks in result.values():
        errors += marks.errors
    return result, sorted(set(errors))


# ---- the checks ----------------------------------------------------------------------------------------------


def _string_literals(code_dir: Path) -> dict[str, set[str]]:
    literals: dict[str, set[str]] = {}
    for path in sorted(code_dir.glob("*.py")):
        found: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.add(node.value)
        literals[path.name] = found
    return literals


def problems(registry: dict, tests_dir: Path, code_dir: Path) -> list[str]:
    """Every way the tests and the registry disagree, one line each (empty: all good)."""
    out: list[str] = []
    rules = registry["rules"]
    ids = [r["id"] for r in rules]
    known = set(ids)
    aliases: dict[str, str] = registry.get("aliases", {})

    # registry sanity
    for rid in sorted({i for i in ids if ids.count(i) > 1}):
        out.append(f"a registryben kétszer szerepel: {rid}")
    for rule in rules:
        if rule.get("kind") not in KINDS:
            out.append(f"{rule['id']}: ismeretlen fajta: {rule.get('kind')}")
        for rel in rule.get("related", []):
            if rel not in known:
                out.append(f"{rule['id']}: a related szabály nincs a registryben: {rel}")
    for alias, target in aliases.items():
        if target not in known:
            out.append(f"alias {alias}: a cél nincs a registryben: {target}")

    # the code has every reason / comment code and merge condition the registry names
    literals = _string_literals(code_dir)
    everything = set().union(*literals.values()) if literals else set()
    for rule in rules:
        for code in rule.get("codes", []):
            if code not in everything:
                out.append(f"{rule['id']}: a kódban nincs {code}")
        if rule.get("kind") == "merge_condition":
            if rule.get("name") not in literals.get("merge_gate.py", set()):
                out.append(f"{rule['id']}: a kódban nincs {rule.get('name')} nevű merge-feltétel")

    # the markers
    tests, marker_errors = collect(tests_dir)
    out += marker_errors
    covered: set[str] = set()
    for where, marks in tests.items():
        if not marks.counts_as_marked and not marks.errors:
            out.append(f"jelöletlen teszt: {where}")
        for rid in marks.rules:
            target = aliases.get(rid, rid)
            if target in known:
                covered.add(target)
            else:
                out.append(f"ismeretlen szabály: {rid} ({where})")
    for rule in rules:
        if rule["id"] not in covered:
            related = rule.get("related", [])
            suffix = f" ({', '.join(related)})" if related else ""
            out.append(f"{rule['id']}{suffix}: nincs teszt")
    return out


def _load_registry() -> dict:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


# ---- the tests -----------------------------------------------------------------------------------------------


def test_every_rule_has_a_marked_test_and_every_test_is_marked() -> None:
    found = problems(_load_registry(), HERE, CODE_DIR)
    assert not found, "\n" + "\n".join(found)


def _mini(tmp_path: Path, test_source: str, rules: list[dict], **extra) -> list[str]:
    tests = tmp_path / "tests"
    code = tmp_path / "code"
    tests.mkdir(exist_ok=True)
    code.mkdir(exist_ok=True)
    (tests / "test_mini.py").write_text(textwrap.dedent(test_source), encoding="utf-8")
    (code / "logic.py").write_text('REASON = "E20_MERGED"\n', encoding="utf-8")
    (code / "merge_gate.py").write_text('NAMES = ("risk",)\n', encoding="utf-8")
    registry = {"rules": rules, "aliases": extra.get("aliases", {})}
    return problems(registry, tests, code)


E20 = {"id": "E20", "kind": "stage2_row", "title": "t", "related": [], "codes": ["E20_MERGED"]}
D9 = {"id": "D-9", "kind": "decision", "title": "t", "related": ["E20", "E19"], "codes": []}
E19 = {"id": "E19", "kind": "stage2_row", "title": "t", "related": [], "codes": []}


def test_guard_names_the_rule_when_the_marked_test_is_removed(tmp_path: Path) -> None:
    source = """
        import pytest

        @pytest.mark.rule("E20")
        def test_merged():
            pass
    """
    assert _mini(tmp_path, source, [E20, D9, E19]) == [
        "D-9 (E20, E19): nincs teszt",
        "E19: nincs teszt",
    ]


def test_guard_passes_when_every_rule_is_marked(tmp_path: Path) -> None:
    source = """
        import pytest

        @pytest.mark.rule("E20", "D-9")
        def test_merged():
            pass

        @pytest.mark.rule("E19")
        def test_returning():
            pass

        @pytest.mark.no_rule("plumbing")
        def test_helper():
            pass
    """
    assert _mini(tmp_path, source, [E20, D9, E19]) == []


def test_guard_fails_when_a_marker_is_taken_off(tmp_path: Path) -> None:
    source = """
        import pytest

        def test_merged():
            pass

        @pytest.mark.rule("E19")
        def test_returning():
            pass
    """
    found = _mini(tmp_path, source, [E20, E19])
    assert "E20: nincs teszt" in found
    assert "jelöletlen teszt: test_mini.py::test_merged" in found


def test_guard_catches_an_unknown_rule_and_a_non_literal_argument(tmp_path: Path) -> None:
    source = """
        import pytest
        RULE = "E20"

        @pytest.mark.rule("E26")
        def test_unknown():
            pass

        @pytest.mark.rule(RULE)
        def test_variable():
            pass
    """
    found = _mini(tmp_path, source, [E20])
    assert "ismeretlen szabály: E26 (test_mini.py::test_unknown)" in found
    assert "a rule jelölés csak szöveg lehet: test_mini.py::test_variable" in found
    assert "E20: nincs teszt" in found


def test_guard_reads_module_class_and_parameter_marks(tmp_path: Path) -> None:
    source = """
        import pytest

        pytestmark = pytest.mark.rule("E20")

        class TestBox:
            @pytest.mark.rule("E19")
            def test_inside(self):
                pass

        @pytest.mark.parametrize(
            "x",
            [pytest.param(1, marks=pytest.mark.rule("D-9")), pytest.param(2, marks=pytest.mark.rule("D-9"))],
        )
        def test_params(x):
            pass
    """
    assert _mini(tmp_path, source, [E20, D9, E19]) == []


def test_guard_resolves_aliases_and_checks_the_codes(tmp_path: Path) -> None:
    source = """
        import pytest

        @pytest.mark.rule("E20_SHORT")
        def test_alias():
            pass
    """
    wrong_code = {**E20, "codes": ["E20_GONE"]}
    found = _mini(tmp_path, source, [wrong_code], aliases={"E20_SHORT": "E20"})
    assert found == ["E20: a kódban nincs E20_GONE"]


def test_guard_checks_the_merge_condition_names(tmp_path: Path) -> None:
    source = """
        import pytest

        @pytest.mark.rule("MF-4")
        def test_risk():
            pass
    """
    ok = {"id": "MF-4", "kind": "merge_condition", "title": "risk", "related": [], "codes": [], "name": "risk"}
    bad = {**ok, "name": "danger"}
    assert _mini(tmp_path, source, [ok]) == []
    assert _mini(tmp_path, source, [bad]) == ["MF-4: a kódban nincs danger nevű merge-feltétel"]


def test_registry_has_the_expected_shape() -> None:
    registry = _load_registry()
    ids = [r["id"] for r in registry["rules"]]
    assert len(ids) == len(set(ids))
    assert {r["kind"] for r in registry["rules"]} <= KINDS
    assert {e["id"] for e in registry["excluded"]}.isdisjoint(ids)
