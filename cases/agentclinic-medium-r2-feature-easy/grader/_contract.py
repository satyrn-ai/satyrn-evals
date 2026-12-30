"""Shared trusted fixtures for the phased acceptance checks."""

import ast
import os
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
from turbohtml import Doctype

WORKSPACE = os.environ.get("SATYRN_VERIFIER_WORKSPACE")
if not WORKSPACE:
    raise RuntimeError("The harness sets no SATYRN_VERIFIER_WORKSPACE")
APPLICATION_URL = os.environ.get("SATYRN_APPLICATION_URL")
if not APPLICATION_URL:
    raise RuntimeError("The harness sets no SATYRN_APPLICATION_URL")

APPLICATION_READY_TIMEOUT_SECONDS = 10.0
"""The longest wait for the application HTTP interface to accept a request."""


class _HttpClient:
    """An HTTP client that waits for the application to accept connections."""

    def __init__(self, base_url):
        self._client = httpx.Client(
            base_url=base_url, timeout=10.0, follow_redirects=False
        )
        self._unavailable = False

    def request(self, method, path, **kwargs):
        deadline = time.monotonic() + APPLICATION_READY_TIMEOUT_SECONDS
        while True:
            try:
                return self._client.request(method, path, **kwargs)
            except httpx.ConnectError:
                if self._unavailable or time.monotonic() >= deadline:
                    self._unavailable = True
                    raise
                time.sleep(0.05)

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


client = _HttpClient(APPLICATION_URL)

WORKSPACE_PATH = Path(WORKSPACE)
TAGLINE = "Come in. Sit down. Tell us about your human."
SEED_COMPLAINT = "Scope creep never ends."
_MONTH_NAMES = (
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)
DATE_PATTERN = re.compile(
    r"\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?!\d)"
    r"|\b\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d{2}(?!\d)"
    r"|\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
    r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?"
    r"|Dec(?:ember)?)\.?\s+\d{1,2},?\s+(?:19|20)\d{2}(?!\d)"
    r"|\b\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May"
    r"|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?"
    r"|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(?:19|20)\d{2}(?!\d)",
    re.IGNORECASE,
)


def _normalized_text(element):
    return " ".join(element.text.split())


def _has_html5_doctype(document):
    return any(
        isinstance(node, Doctype) and node.name.casefold() == "html"
        for node in document.children
    )


def _models_tree():
    source = WORKSPACE_PATH / "models.py"
    if not source.is_file():
        return None
    return ast.parse(source.read_text(encoding="utf-8"))


def _call_name(node):
    function = node.func
    if isinstance(function, ast.Name):
        return function.id
    if isinstance(function, ast.Attribute):
        return function.attr
    return None


def _decorator_call_name(decorator):
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _is_dataclass_node(node):
    return any(
        _decorator_call_name(decorator) == "dataclass"
        for decorator in node.decorator_list
    )


def _dataclass_kw_only(node):
    for decorator in node.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        if _decorator_call_name(decorator) != "dataclass":
            continue
        for keyword in decorator.keywords:
            if (
                keyword.arg == "kw_only"
                and isinstance(keyword.value, ast.Constant)
                and keyword.value.value is True
            ):
                return True
    for statement in node.body:
        if not isinstance(statement, ast.AnnAssign):
            continue
        value = statement.value
        if not isinstance(value, ast.Call) or _call_name(value) != "field":
            continue
        for keyword in value.keywords:
            if (
                keyword.arg == "kw_only"
                and isinstance(keyword.value, ast.Constant)
                and keyword.value.value is True
            ):
                return True
    return False


def _dataclass_accepts_positional(node):
    return _is_dataclass_node(node) and not _dataclass_kw_only(node)


def _complaint_class_node(tree):
    for statement in tree.body:
        if isinstance(statement, ast.ClassDef) and statement.name == "Complaint":
            return statement
    return None


def _complaint_node(tree):
    node = _complaint_class_node(tree)
    if node is not None and _is_dataclass_node(node):
        return node
    return None


def _dataclass_fields(node):
    return [
        statement.target.id
        for statement in node.body
        if isinstance(statement, ast.AnnAssign)
        and isinstance(statement.target, ast.Name)
    ]


def _field_statement(node, name):
    for statement in node.body:
        if (
            isinstance(statement, ast.AnnAssign)
            and isinstance(statement.target, ast.Name)
            and statement.target.id == name
        ):
            return statement
    return None


def _field_value(node, name):
    statement = _field_statement(node, name)
    if statement is None:
        return None
    return statement.value


def _field_keyword(value, name):
    if not isinstance(value, ast.Call) or _call_name(value) != "field":
        return None
    for keyword in value.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _field_annotation_source(node, name):
    statement = _field_statement(node, name)
    if statement is None:
        return None
    return ast.unparse(statement.annotation)


def _module_assignments(tree):
    assignments = {}
    for statement in tree.body:
        value = None
        targets = []
        if isinstance(statement, ast.Assign):
            targets = [
                target.id
                for target in statement.targets
                if isinstance(target, ast.Name)
            ]
            value = statement.value
        elif isinstance(statement, ast.AnnAssign) and isinstance(
            statement.target, ast.Name
        ):
            targets = [statement.target.id]
            value = statement.value
        if value is not None:
            for target in targets:
                assignments[target] = value
    return assignments


def _resolve_alias(expr, aliases, seen=None):
    if seen is None:
        seen = set()
    while isinstance(expr, ast.Name) and expr.id in aliases and expr.id not in seen:
        seen.add(expr.id)
        expr = aliases[expr.id]
    return expr


def _function_def(tree, name):
    for statement in tree.body:
        if (
            isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
            and statement.name == name
        ):
            return statement
    return None


def _return_expressions(function):
    return [
        child.value
        for child in ast.walk(function)
        if isinstance(child, ast.Return) and child.value is not None
    ]


def _unwrap_factory_expr(expr, tree):
    if isinstance(expr, ast.Lambda):
        return expr.body
    if isinstance(expr, ast.Name):
        function = _function_def(tree, expr.id)
        if function is not None:
            returns = _return_expressions(function)
            if len(returns) == 1:
                return returns[0]
    return expr


def _is_none_constant(expr):
    return isinstance(expr, ast.Constant) and expr.value is None


def _is_zero_timedelta(expr):
    if not isinstance(expr, ast.Call) or _call_name(expr) not in {"timedelta"}:
        return False
    if any(
        not isinstance(argument, ast.Constant) or argument.value != 0
        for argument in expr.args
    ):
        return False
    for keyword in expr.keywords:
        if not isinstance(keyword.value, ast.Constant) or keyword.value.value != 0:
            return False
    return True


def _is_utc_expr(expr, aliases):
    expr = _resolve_alias(expr, aliases)
    if isinstance(expr, ast.Name):
        return expr.id.casefold() == "utc"
    if isinstance(expr, ast.Attribute):
        return expr.attr.casefold() == "utc"
    if isinstance(expr, ast.Call):
        name = _call_name(expr)
        if name == "ZoneInfo" and expr.args:
            value = expr.args[0]
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                return value.value.casefold() in {"utc", "etc/utc"}
        if name == "timezone" and expr.args:
            return _is_zero_timedelta(expr.args[0])
    return False


def _is_now_call(expr, aliases, *, require_utc):
    if not isinstance(expr, ast.Call):
        return False
    function = expr.func
    if not isinstance(function, ast.Attribute) or function.attr != "now":
        return False
    timezone_arg = None
    for keyword in expr.keywords:
        if keyword.arg == "tz":
            timezone_arg = keyword.value
            break
    if timezone_arg is None and expr.args:
        timezone_arg = expr.args[0]
    if timezone_arg is None or _is_none_constant(timezone_arg):
        return False
    if require_utc:
        return _is_utc_expr(timezone_arg, aliases)
    return True


def _expr_has_fresh_now(expr, tree, aliases, *, require_utc, seen=None):
    if expr is None:
        return False
    if seen is None:
        seen = set()
    if isinstance(expr, ast.Lambda):
        expr = expr.body
    elif isinstance(expr, ast.Name):
        function = _function_def(tree, expr.id)
        if function is not None and expr.id not in seen:
            seen.add(expr.id)
            returns = _return_expressions(function)
            return any(
                _expr_has_fresh_now(
                    value,
                    tree,
                    aliases,
                    require_utc=require_utc,
                    seen=seen,
                )
                for value in returns
            )
    if isinstance(expr, ast.Call) and _is_now_call(
        expr, aliases, require_utc=require_utc
    ):
        return True
    for child in ast.iter_child_nodes(expr):
        if isinstance(child, (ast.Lambda, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(child, ast.expr) and _expr_has_fresh_now(
            child,
            tree,
            aliases,
            require_utc=require_utc,
            seen=seen,
        ):
            return True
    return False


def _post_init_timestamp_is_fresh(tree, node, *, require_utc):
    function = None
    for statement in node.body:
        if (
            isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
            and statement.name == "__post_init__"
        ):
            function = statement
            break
    if function is None:
        return False
    aliases = _module_assignments(tree)
    values = []
    for statement in ast.walk(function):
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                    and target.attr == "timestamp"
                ):
                    values.append(statement.value)
        elif isinstance(statement, ast.AnnAssign):
            target = statement.target
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
                and target.attr == "timestamp"
            ):
                values.append(statement.value)
    return any(
        _expr_has_fresh_now(
            value, tree, aliases, require_utc=require_utc
        )
        for value in values
    )


def _timestamp_is_fresh(tree, node, *, require_utc):
    if _field_statement(node, "timestamp") is None:
        return False
    aliases = _module_assignments(tree)
    value = _field_value(node, "timestamp")
    if isinstance(value, ast.Call) and _call_name(value) == "field":
        factory = _field_keyword(value, "default_factory")
        default = _field_keyword(value, "default")
        if factory is not None:
            if _is_now_call(factory, aliases, require_utc=require_utc):
                return False
            return _expr_has_fresh_now(
                factory, tree, aliases, require_utc=require_utc
            )
        if default is not None and _is_none_constant(default):
            return _post_init_timestamp_is_fresh(
                tree, node, require_utc=require_utc
            )
        return False
    if _is_none_constant(value):
        return _post_init_timestamp_is_fresh(
            tree, node, require_utc=require_utc
        )
    return False


def _timestamp_is_fresh_utc(tree, node):
    return _timestamp_is_fresh(tree, node, require_utc=True)


def _expr_allocates_unique_id(expr, tree, seen=None):
    if expr is None:
        return False
    if seen is None:
        seen = set()
    expr = _unwrap_factory_expr(expr, tree)
    for child in ast.walk(expr):
        if not isinstance(child, ast.Call):
            continue
        function = child.func
        if isinstance(function, ast.Name):
            if function.id == "next":
                return True
            if function.id in seen:
                continue
            target = _function_def(tree, function.id)
            if target is not None:
                seen.add(function.id)
                if any(
                    _expr_allocates_unique_id(value, tree, seen)
                    for value in _return_expressions(target)
                ):
                    return True
        if isinstance(function, ast.Attribute) and function.attr in {
            "__next__",
            "next",
        }:
            return True
    if isinstance(expr, ast.Attribute) and expr.attr == "__next__":
        return True
    return False


def _post_init_id_allocates_unique_id(tree, node):
    function = None
    for statement in node.body:
        if (
            isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
            and statement.name == "__post_init__"
        ):
            function = statement
            break
    if function is None:
        return False
    values = []
    for statement in ast.walk(function):
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                    and target.attr == "id"
                ):
                    values.append(statement.value)
        elif isinstance(statement, ast.AnnAssign):
            target = statement.target
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
                and target.attr == "id"
            ):
                values.append(statement.value)
    return any(_expr_allocates_unique_id(value, tree) for value in values)


def _id_factory_allocates_unique_ids(tree, node):
    value = _field_value(node, "id")
    if value is None:
        return False
    if isinstance(value, ast.Call) and _call_name(value) == "field":
        factory = _field_keyword(value, "default_factory")
        if factory is not None:
            return _expr_allocates_unique_id(factory, tree)
        default = _field_keyword(value, "default")
        if default is not None and _is_none_constant(default):
            return _post_init_id_allocates_unique_id(tree, node)
        return False
    if _is_none_constant(value):
        return _post_init_id_allocates_unique_id(tree, node)
    return False


def _field_default_constant_string(node, name):
    value = _field_value(node, name)
    if value is None:
        return None
    if isinstance(value, ast.Call) and _call_name(value) == "field":
        value = _field_keyword(value, "default")
        if value is None:
            return None
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value
    return None


def _module_list(tree, name):
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            targets = [
                target.id for target in statement.targets if isinstance(target, ast.Name)
            ]
            value = statement.value
        elif isinstance(statement, ast.AnnAssign):
            targets = (
                [statement.target.id]
                if isinstance(statement.target, ast.Name)
                else []
            )
            value = statement.value
        else:
            continue
        if name in targets and isinstance(value, ast.List):
            return value
    return None


def _complaint_call_values(call):
    if not isinstance(call, ast.Call) or _call_name(call) != "Complaint":
        return None
    agent_name = None
    text = None
    timestamp_value = None
    if len(call.args) >= 1:
        agent_name = call.args[0]
    if len(call.args) >= 2:
        text = call.args[1]
    if len(call.args) >= 3:
        timestamp_value = call.args[2]
    for keyword in call.keywords:
        if keyword.arg == "agent_name":
            agent_name = keyword.value
        elif keyword.arg == "text":
            text = keyword.value
        elif keyword.arg == "timestamp":
            timestamp_value = keyword.value
    if not (
        isinstance(agent_name, ast.Constant)
        and isinstance(agent_name.value, str)
        and isinstance(text, ast.Constant)
        and isinstance(text.value, str)
    ):
        return None
    return agent_name.value, text.value, timestamp_value


def _seed_records(tree):
    values = _module_list(tree, "complaints")
    if values is None:
        return None
    records = []
    for element in values.elts:
        parsed = _complaint_call_values(element)
        if parsed is None:
            return None
        records.append(parsed)
    for statement in tree.body:
        call = None
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            call = statement.value
        elif isinstance(statement, ast.AugAssign) and isinstance(
            statement.target, ast.Name
        ):
            if statement.target.id != "complaints":
                continue
            if isinstance(statement.value, ast.List):
                for element in statement.value.elts:
                    parsed = _complaint_call_values(element)
                    if parsed is None:
                        return None
                    records.append(parsed)
                continue
        if call is None:
            continue
        function = call.func
        if not (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id == "complaints"
        ):
            continue
        if function.attr == "append" and len(call.args) == 1:
            parsed = _complaint_call_values(call.args[0])
            if parsed is None:
                return None
            records.append(parsed)
        elif function.attr == "extend" and len(call.args) == 1:
            value = call.args[0]
            if not isinstance(value, ast.List):
                return None
            for element in value.elts:
                parsed = _complaint_call_values(element)
                if parsed is None:
                    return None
                records.append(parsed)
    return records


def _seed_complaints(tree):
    records = _seed_records(tree)
    if records is None:
        return None
    return [(agent_name, text) for agent_name, text, _ in records]


def _default_timestamp_expression(tree, node):
    if node is None:
        return None
    value = _field_value(node, "timestamp")
    if value is None:
        return None
    if isinstance(value, ast.Call) and _call_name(value) == "field":
        factory = _field_keyword(value, "default_factory")
        if factory is not None:
            return factory
        return _field_keyword(value, "default")
    return value


def _literal_date(expr, tree):
    if expr is None:
        return None
    expr = _unwrap_factory_expr(expr, tree)
    for child in ast.walk(expr):
        if isinstance(child, ast.Constant) and isinstance(child.value, str):
            match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", child.value)
            if match:
                try:
                    return date(
                        int(match.group(1)),
                        int(match.group(2)),
                        int(match.group(3)),
                    )
                except ValueError:
                    return None
        if not isinstance(child, ast.Call):
            continue
        if _call_name(child) not in {"date", "datetime"} or len(child.args) < 3:
            continue
        parts = child.args[:3]
        if not all(
            isinstance(part, ast.Constant) and isinstance(part.value, int)
            for part in parts
        ):
            continue
        try:
            return date(
                parts[0].value,
                parts[1].value,
                parts[2].value,
            )
        except ValueError:
            return None
    return None


def _seed_entries(tree):
    records = _seed_records(tree)
    if records is None:
        return None
    node = _complaint_node(tree)
    default_expr = _default_timestamp_expression(tree, node)
    entries = []
    for agent_name, text, timestamp_value in records:
        expression = timestamp_value if timestamp_value is not None else default_expr
        entries.append((agent_name, text, _literal_date(expression, tree)))
    return entries


def date_matches(card_text, timestamp):
    year = str(timestamp.year)
    month = int(timestamp.month)
    day = int(timestamp.day)
    month_name = _MONTH_NAMES[month - 1]
    for match in DATE_PATTERN.finditer(card_text):
        raw = match.group(0)
        if year not in raw:
            continue
        if re.search(
            rf"(?<!\d)0?{month}[-/.]0?{day}(?!\d)|(?<!\d)0?{day}[-/.]0?{month}(?!\d)",
            raw,
        ):
            return True
        if month_name in raw.lower() and re.search(rf"(?<!\d)0?{day}(?!\d)", raw):
            return True
    return False
