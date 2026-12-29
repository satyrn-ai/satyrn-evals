"""Shared trusted fixtures for the complaints-board acceptance checks."""

import ast
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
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


def _is_field_call(value):
    return isinstance(value, ast.Call) and _call_name(value) in {"field", "Field"}


def _field_keyword(value, name):
    if not _is_field_call(value):
        return None
    for keyword in value.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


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


def _method_def(node, name):
    for statement in node.body:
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


def _is_now_call(expr):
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
    return timezone_arg is not None and not _is_none_constant(timezone_arg)


def _function_local_env(function):
    env = {}
    for statement in ast.walk(function):
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name):
                    env[target.id] = statement.value
        elif isinstance(statement, ast.AnnAssign):
            if isinstance(statement.target, ast.Name) and statement.value is not None:
                env[statement.target.id] = statement.value
    return env


def _instance_names(function):
    names = set()
    positional = list(function.args.posonlyargs) + list(function.args.args)
    if positional:
        names.add(positional[0].arg)
    for statement in ast.walk(function):
        if isinstance(statement, ast.Assign) and isinstance(
            statement.value, ast.Call
        ):
            function_call = statement.value.func
            if (
                isinstance(function_call, ast.Attribute)
                and function_call.attr == "__new__"
            ):
                for target in statement.targets:
                    if isinstance(target, ast.Name):
                        names.add(target.id)
    return names


def _instance_assignments(function):
    names = _instance_names(function)
    sources = {}
    for statement in ast.walk(function):
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id in names
                ):
                    sources.setdefault(target.attr, []).append(statement.value)
        elif isinstance(statement, ast.AnnAssign):
            target = statement.target
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id in names
                and statement.value is not None
            ):
                sources.setdefault(target.attr, []).append(statement.value)
        elif isinstance(statement, ast.Call):
            call = statement
            function = call.func
            first = None
            attr = None
            value = None
            if (
                isinstance(function, ast.Attribute)
                and function.attr == "__setattr__"
                and len(call.args) >= 3
            ):
                first, attr, value = call.args[0], call.args[1], call.args[2]
            elif (
                isinstance(function, ast.Name)
                and function.id == "setattr"
                and len(call.args) >= 3
            ):
                first, attr, value = call.args[0], call.args[1], call.args[2]
            if (
                isinstance(first, ast.Name)
                and first.id in names
                and isinstance(attr, ast.Constant)
                and isinstance(attr.value, str)
            ):
                sources.setdefault(attr.value, []).append(value)
    return sources


def _super_init_timestamp_expressions(function):
    expressions = []
    for statement in ast.walk(function):
        if not isinstance(statement, ast.Call):
            continue
        function_call = statement.func
        if not (
            isinstance(function_call, ast.Attribute)
            and function_call.attr == "__init__"
        ):
            continue
        for keyword in statement.keywords:
            if keyword.arg == "timestamp":
                expressions.append(keyword.value)
    return expressions


def _merge_infos(infos):
    fresh_aware = [(fresh, aware) for fresh, aware in infos if fresh and aware]
    if fresh_aware:
        return fresh_aware[0]
    fresh = [(fresh, aware) for fresh, aware in infos if fresh]
    if fresh:
        return fresh[0]
    aware = [(fresh, aware) for fresh, aware in infos if aware]
    if aware:
        return aware[0]
    return (False, False)


def _expr_timestamp_info(expr, tree, env=None, self_attrs=None, seen=None):
    if expr is None:
        return (False, False)
    if env is None:
        env = {}
    if self_attrs is None:
        self_attrs = {}
    if seen is None:
        seen = set()
    if isinstance(expr, ast.Name):
        if expr.id in env and ("local", expr.id) not in seen:
            return _expr_timestamp_info(
                env[expr.id],
                tree,
                env,
                self_attrs,
                seen | {("local", expr.id)},
            )
        function = _function_def(tree, expr.id)
        if function is not None and ("function", expr.id) not in seen:
            returns = _return_expressions(function)
            return _merge_infos(
                [
                    _expr_timestamp_info(
                        value,
                        tree,
                        _function_local_env(function),
                        None,
                        seen | {("function", expr.id)},
                    )
                    for value in returns
                ]
            )
        return (False, False)
    if isinstance(expr, ast.Lambda):
        return _expr_timestamp_info(expr.body, tree, env, self_attrs, seen)
    if isinstance(expr, ast.Attribute):
        if (
            self_attrs
            and isinstance(expr.value, ast.Name)
            and expr.attr in self_attrs
        ):
            return self_attrs[expr.attr]
        return (False, False)
    if isinstance(expr, ast.Call):
        function = expr.func
        if isinstance(function, ast.Attribute) and function.attr == "now":
            timezone_arg = None
            for keyword in expr.keywords:
                if keyword.arg == "tz":
                    timezone_arg = keyword.value
                    break
            if timezone_arg is None and expr.args:
                timezone_arg = expr.args[0]
            return (
                True,
                timezone_arg is not None and not _is_none_constant(timezone_arg),
            )
        if (
            isinstance(function, ast.Attribute)
            and function.attr == "today"
            and not expr.args
            and not expr.keywords
        ):
            return (True, False)
        if isinstance(function, ast.Attribute) and function.attr == "astimezone":
            receiver = _expr_timestamp_info(
                function.value, tree, env, self_attrs, seen
            )
            return (receiver[0], True)
        if isinstance(function, ast.Attribute) and function.attr == "replace":
            receiver = _expr_timestamp_info(
                function.value, tree, env, self_attrs, seen
            )
            aware = receiver[1]
            for keyword in expr.keywords:
                if keyword.arg == "tzinfo":
                    aware = not _is_none_constant(keyword.value)
            return (receiver[0], aware)
        if isinstance(function, ast.Attribute) and function.attr == "combine":
            infos = [
                _expr_timestamp_info(argument, tree, env, self_attrs, seen)
                for argument in expr.args
            ]
            aware = any(aware for _, aware in infos)
            for keyword in expr.keywords:
                if keyword.arg == "tzinfo" and not _is_none_constant(keyword.value):
                    aware = True
            return (any(fresh for fresh, _ in infos), aware)
        if (
            isinstance(function, ast.Attribute)
            and function.attr == "timestamp"
            and not expr.args
            and not expr.keywords
        ):
            return _expr_timestamp_info(
                function.value, tree, env, self_attrs, seen
            )
        if isinstance(function, ast.Attribute) and function.attr == "fromtimestamp":
            infos = [
                _expr_timestamp_info(argument, tree, env, self_attrs, seen)
                for argument in expr.args
            ]
            aware = False
            for keyword in expr.keywords:
                if keyword.arg == "tz" and not _is_none_constant(keyword.value):
                    aware = True
            return (any(fresh for fresh, _ in infos), aware)
        if isinstance(function, ast.Name):
            target = _function_def(tree, function.id)
            if target is not None and ("call", function.id) not in seen:
                returns = _return_expressions(target)
                return _merge_infos(
                    [
                        _expr_timestamp_info(
                            value,
                            tree,
                            _function_local_env(target),
                            self_attrs,
                            seen | {("call", function.id)},
                        )
                        for value in returns
                    ]
                )
        return (False, False)
    if isinstance(expr, ast.IfExp):
        infos = [
            _expr_timestamp_info(expr.body, tree, env, self_attrs, seen),
            _expr_timestamp_info(expr.orelse, tree, env, self_attrs, seen),
        ]
        return (
            any(fresh for fresh, _ in infos),
            any(aware for _, aware in infos),
        )
    if isinstance(expr, ast.BoolOp):
        infos = [
            _expr_timestamp_info(value, tree, env, self_attrs, seen)
            for value in expr.values
        ]
        return (
            any(fresh for fresh, _ in infos),
            any(aware for _, aware in infos),
        )
    if isinstance(expr, ast.BinOp):
        infos = [
            _expr_timestamp_info(expr.left, tree, env, self_attrs, seen),
            _expr_timestamp_info(expr.right, tree, env, self_attrs, seen),
        ]
        return (
            any(fresh for fresh, _ in infos),
            any(aware for _, aware in infos),
        )
    if isinstance(expr, (ast.UnaryOp, ast.NamedExpr)):
        value = expr.operand if isinstance(expr, ast.UnaryOp) else expr.value
        return _expr_timestamp_info(value, tree, env, self_attrs, seen)
    return (False, False)


def _instance_attribute_infos(tree, node):
    infos = {}
    for method_name in ("__init__", "__new__"):
        function = _method_def(node, method_name)
        if function is None:
            continue
        env = _function_local_env(function)
        for attribute, expressions in _instance_assignments(function).items():
            for expression in expressions:
                infos.setdefault(attribute, []).append(
                    _expr_timestamp_info(expression, tree, env)
                )
    return {
        attribute: _merge_infos(values) for attribute, values in infos.items()
    }


def _property_getter(node):
    for statement in node.body:
        if (
            isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef))
            and statement.name == "timestamp"
            and any(
                _decorator_call_name(decorator) == "property"
                for decorator in statement.decorator_list
            )
        ):
            return statement
    return None


def _post_init_timestamp_infos(tree, node, base_info):
    function = _method_def(node, "__post_init__")
    if function is None:
        return []
    env = _function_local_env(function)
    sources = _instance_assignments(function)
    return [
        _expr_timestamp_info(
            expression, tree, env, {"timestamp": base_info}
        )
        for expression in sources.get("timestamp", [])
    ]


def _dataclass_timestamp_is_fresh(tree, node):
    value = _field_value(node, "timestamp")
    field_info = None
    if value is not None:
        if _is_field_call(value):
            factory = _field_keyword(value, "default_factory")
            default = _field_keyword(value, "default")
            if factory is not None:
                if _is_now_call(factory):
                    return False
                field_info = _expr_timestamp_info(factory, tree)
            elif default is not None and _is_none_constant(default):
                field_info = (False, False)
            else:
                return False
        elif _is_none_constant(value):
            field_info = (False, False)
        else:
            return False
    base_info = field_info if field_info and field_info[0] else (False, False)
    post_infos = _post_init_timestamp_infos(tree, node, base_info)
    if post_infos:
        return any(fresh and aware for fresh, aware in post_infos)
    if field_info is None:
        return False
    return field_info[0] and field_info[1]


def _plain_class_timestamp_is_fresh(tree, node):
    value = _field_value(node, "timestamp")
    if _is_field_call(value):
        factory = _field_keyword(value, "default_factory")
        if factory is not None and not _is_now_call(factory):
            info = _expr_timestamp_info(factory, tree)
            if info[0] and info[1]:
                return True
    has_timestamp_field = _field_statement(node, "timestamp") is not None
    for method_name in ("__init__", "__new__"):
        function = _method_def(node, method_name)
        if function is None:
            continue
        env = _function_local_env(function)
        for expression in _instance_assignments(function).get("timestamp", []):
            info = _expr_timestamp_info(expression, tree, env)
            if info[0] and info[1]:
                return True
        if has_timestamp_field:
            for expression in _super_init_timestamp_expressions(function):
                info = _expr_timestamp_info(expression, tree, env)
                if info[0] and info[1]:
                    return True
    getter = _property_getter(node)
    if getter is not None:
        env = _function_local_env(getter)
        self_attrs = _instance_attribute_infos(tree, node)
        for expression in _return_expressions(getter):
            info = _expr_timestamp_info(expression, tree, env, self_attrs)
            if info[0] and info[1]:
                return True
    return False


def _complaint_has_own_timezone_aware_timestamp(tree):
    node = _complaint_class_node(tree)
    if node is None or not _complaint_constructs_positionally(tree):
        return False
    if _is_dataclass_node(node):
        return _dataclass_timestamp_is_fresh(tree, node)
    return _plain_class_timestamp_is_fresh(tree, node)


def _dataclass_field_is_optional(node, name):
    statement = _field_statement(node, name)
    if statement is None:
        return True
    value = statement.value
    if value is None:
        return False
    if not (isinstance(value, ast.Call) and _call_name(value) == "field"):
        return True
    for keyword in value.keywords:
        if keyword.arg == "init" and isinstance(keyword.value, ast.Constant):
            if keyword.value.value is False:
                return True
        if keyword.arg in {"default", "default_factory"}:
            return True
    return False


def _accepts_two_positional(function):
    positional = list(function.args.posonlyargs) + list(function.args.args)
    if positional and positional[0].arg in {"self", "cls"}:
        positional = positional[1:]
    if len(positional) >= 2 and [
        parameter.arg for parameter in positional[:2]
    ] == ["agent_name", "text"]:
        defaults = [None] * (len(positional) - len(function.args.defaults)) + list(
            function.args.defaults
        )
        if any(
            default is None
            for default in defaults[2:]
        ):
            return False
        if any(default is None for default in function.args.kw_defaults):
            return False
        return True
    if function.args.vararg is None:
        return False
    for argument, default in zip(function.args.kwonlyargs, function.args.kw_defaults):
        if default is None:
            return False
    for statement in ast.walk(function):
        if (
            isinstance(statement, ast.Call)
            and isinstance(statement.func, ast.Attribute)
            and statement.func.attr == "__init__"
        ):
            keywords = {
                keyword.arg for keyword in statement.keywords if keyword.arg is not None
            }
            if {"agent_name", "text"} <= keywords:
                return True
    return False


def _complaint_constructs_positionally(tree):
    node = _complaint_class_node(tree)
    if node is None:
        return False
    if _is_dataclass_node(node):
        if _dataclass_kw_only(node):
            return False
        fields = _dataclass_fields(node)
        if len(fields) < 2 or fields[:2] != ["agent_name", "text"]:
            return False
        return all(_dataclass_field_is_optional(node, name) for name in fields[2:])
    for method_name in ("__init__", "__new__"):
        function = _method_def(node, method_name)
        if function is not None:
            return _accepts_two_positional(function)
    return False


def _resolve_list_expr(expr, assignments, seen=None):
    if expr is None:
        return None
    if seen is None:
        seen = set()
    if isinstance(expr, ast.List):
        return expr
    if isinstance(expr, ast.Name):
        if expr.id in assignments and expr.id not in seen:
            return _resolve_list_expr(
                assignments[expr.id], assignments, seen | {expr.id}
            )
        return None
    if isinstance(expr, ast.Call):
        function = expr.func
        if (
            isinstance(function, ast.Name)
            and function.id == "list"
            and len(expr.args) == 1
            and not expr.keywords
        ):
            return _resolve_list_expr(expr.args[0], assignments, seen)
        if (
            isinstance(function, ast.Attribute)
            and function.attr == "copy"
            and not expr.args
            and not expr.keywords
        ):
            return _resolve_list_expr(function.value, assignments, seen)
        return None
    if isinstance(expr, ast.Subscript):
        slice_node = expr.slice
        if isinstance(slice_node, ast.Slice) and all(
            part is None
            for part in (slice_node.lower, slice_node.upper, slice_node.step)
        ):
            return _resolve_list_expr(expr.value, assignments, seen)
        return None
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        left = _resolve_list_expr(expr.left, assignments, seen)
        right = _resolve_list_expr(expr.right, assignments, seen)
        if left is not None and right is not None:
            return ast.List(elts=[*left.elts, *right.elts], ctx=ast.Load())
    return None


def _is_current_module_expr(expr):
    if not isinstance(expr, ast.Subscript):
        return False
    value = expr.value
    if not (
        isinstance(value, ast.Attribute)
        and value.attr == "modules"
        and isinstance(value.value, ast.Name)
        and value.value.id == "sys"
    ):
        return False
    slice_node = expr.slice
    return isinstance(slice_node, ast.Name) and slice_node.id == "__name__"


def _setattr_complaints_expr(call):
    if not (isinstance(call.func, ast.Name) and call.func.id == "setattr"):
        return None
    if len(call.args) < 3:
        return None
    if not _is_current_module_expr(call.args[0]):
        return None
    name_arg = call.args[1]
    if not (
        isinstance(name_arg, ast.Constant) and name_arg.value == "complaints"
    ):
        return None
    return call.args[2]


def _seed_list_sources(tree):
    assignments = _module_assignments(tree)
    sources = []
    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            for target in statement.targets:
                if isinstance(target, ast.Name) and target.id == "complaints":
                    resolved = _resolve_list_expr(statement.value, assignments)
                    if resolved is not None:
                        sources.append(resolved)
                elif (
                    isinstance(target, ast.Attribute)
                    and target.attr == "complaints"
                    and _is_current_module_expr(target.value)
                ):
                    resolved = _resolve_list_expr(statement.value, assignments)
                    if resolved is not None:
                        sources.append(resolved)
        elif isinstance(statement, ast.AnnAssign):
            target = statement.target
            if (
                isinstance(target, ast.Name)
                and target.id == "complaints"
                and statement.value is not None
            ):
                resolved = _resolve_list_expr(statement.value, assignments)
                if resolved is not None:
                    sources.append(resolved)
        elif isinstance(statement, ast.Expr) and isinstance(
            statement.value, ast.Call
        ):
            expression = _setattr_complaints_expr(statement.value)
            if expression is not None:
                resolved = _resolve_list_expr(expression, assignments)
                if resolved is not None:
                    sources.append(resolved)
    return sources


def _resolve_seed_expr(expr, env, seen=None):
    if seen is None:
        seen = set()
    while isinstance(expr, ast.Name) and expr.id in env and expr.id not in seen:
        seen.add(expr.id)
        expr = env[expr.id]
    return expr


def _complaint_call_values(call, env=None, allow_cls=False):
    if not isinstance(call, ast.Call):
        return None
    if env is None:
        env = {}
    function = call.func
    if isinstance(function, ast.Name):
        if function.id != "Complaint" and not (allow_cls and function.id == "cls"):
            return None
    else:
        return None
    agent_name = None
    text = None
    timestamp_value = None
    if len(call.args) >= 1:
        agent_name = _resolve_seed_expr(call.args[0], env)
    if len(call.args) >= 2:
        text = _resolve_seed_expr(call.args[1], env)
    if len(call.args) >= 3:
        timestamp_value = _resolve_seed_expr(call.args[2], env)
    for keyword in call.keywords:
        if keyword.arg == "agent_name":
            agent_name = _resolve_seed_expr(keyword.value, env)
        elif keyword.arg == "text":
            text = _resolve_seed_expr(keyword.value, env)
        elif keyword.arg == "timestamp":
            timestamp_value = _resolve_seed_expr(keyword.value, env)
    if not (
        isinstance(agent_name, ast.Constant)
        and isinstance(agent_name.value, str)
        and isinstance(text, ast.Constant)
        and isinstance(text.value, str)
    ):
        return None
    return agent_name.value, text.value, timestamp_value


def _model_validate_values(call, env):
    if not call.args:
        return None
    argument = _resolve_seed_expr(call.args[0], env)
    if not isinstance(argument, ast.Dict):
        return None
    values = {}
    for key, value in zip(argument.keys, argument.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            values[key.value] = _resolve_seed_expr(value, env)
    agent_name = values.get("agent_name")
    text = values.get("text")
    timestamp_value = values.get("timestamp")
    if not (
        isinstance(agent_name, ast.Constant)
        and isinstance(agent_name.value, str)
        and isinstance(text, ast.Constant)
        and isinstance(text.value, str)
    ):
        return None
    return agent_name.value, text.value, timestamp_value


def _helper_environment(target, call, caller_env, skip_first):
    parameters = list(target.args.posonlyargs) + list(target.args.args)
    if skip_first and parameters:
        parameters = parameters[1:]
    mapping = {}
    for parameter, argument in zip(parameters, call.args):
        mapping[parameter.arg] = _resolve_seed_expr(argument, caller_env)
    for keyword in call.keywords:
        if keyword.arg is not None:
            mapping[keyword.arg] = _resolve_seed_expr(keyword.value, caller_env)
    return {**mapping, **_function_local_env(target)}


def _seed_record_from_expr(expr, tree, env=None, seen=None, allow_cls=False):
    if expr is None:
        return None
    if env is None:
        env = {}
    if seen is None:
        seen = set()
    expr = _resolve_seed_expr(expr, env)
    if not isinstance(expr, ast.Call):
        return None
    function = expr.func
    if isinstance(function, ast.Name) and function.id in (
        {"Complaint", "cls"} if allow_cls else {"Complaint"}
    ):
        return _complaint_call_values(expr, env, allow_cls=allow_cls)
    if (
        isinstance(function, ast.Attribute)
        and function.attr == "model_validate"
        and isinstance(function.value, ast.Name)
        and function.value.id == "Complaint"
    ):
        return _model_validate_values(expr, env)
    target = None
    skip_first = False
    if isinstance(function, ast.Name):
        target = _function_def(tree, function.id)
    elif (
        isinstance(function, ast.Attribute)
        and isinstance(function.value, ast.Name)
        and function.value.id == "Complaint"
    ):
        class_node = _complaint_class_node(tree)
        if class_node is not None:
            target = _method_def(class_node, function.attr)
            skip_first = target is not None
    if target is None or id(target) in seen:
        return None
    new_env = _helper_environment(target, expr, env, skip_first)
    new_seen = seen | {id(target)}
    for value in _return_expressions(target):
        parsed = _seed_record_from_expr(
            value,
            tree,
            new_env,
            new_seen,
            allow_cls=skip_first,
        )
        if parsed is not None:
            return parsed
    return None


def _seed_records(tree):
    sources = _seed_list_sources(tree)
    if not sources:
        return None
    values = sources[-1]
    records = []
    for element in values.elts:
        parsed = _seed_record_from_expr(element, tree)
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
                    parsed = _seed_record_from_expr(element, tree)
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
            parsed = _seed_record_from_expr(call.args[0], tree)
            if parsed is None:
                return None
            records.append(parsed)
        elif function.attr == "extend" and len(call.args) == 1:
            value = call.args[0]
            if not isinstance(value, ast.List):
                return None
            for element in value.elts:
                parsed = _seed_record_from_expr(element, tree)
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
    if value is not None:
        if _is_field_call(value):
            factory = _field_keyword(value, "default_factory")
            if factory is not None:
                return factory
            return _field_keyword(value, "default")
        return value
    for method_name in ("__init__", "__new__"):
        function = _method_def(node, method_name)
        if function is not None:
            expressions = _instance_assignments(function).get("timestamp")
            if expressions:
                return expressions[-1]
    getter = _property_getter(node)
    if getter is not None:
        returns = _return_expressions(getter)
        if returns:
            return returns[0]
    post_init = _method_def(node, "__post_init__")
    if post_init is not None:
        expressions = _instance_assignments(post_init).get("timestamp")
        if expressions:
            return expressions[-1]
    return None


def _number_constant(node):
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    ):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _number_constant(node.operand)
        return None if value is None else -value
    return None


def _timedelta_value(node):
    if not (isinstance(node, ast.Call) and _call_name(node) == "timedelta"):
        return None
    names = ("weeks", "days", "hours", "minutes", "seconds", "milliseconds", "microseconds")
    values = {name: 0.0 for name in names}
    for name, argument in zip(names, node.args):
        value = _number_constant(argument)
        if value is None:
            return None
        values[name] = value
    for keyword in node.keywords:
        if keyword.arg in values:
            value = _number_constant(keyword.value)
            if value is None:
                return None
            values[keyword.arg] = value
    try:
        return timedelta(**values)
    except (OverflowError, ValueError):
        return None


def _timestamp_offsets(expr, tree):
    if expr is None:
        return [timedelta(0)]
    if isinstance(expr, ast.Lambda):
        return _timestamp_offsets(expr.body, tree)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub)):
        right = _timedelta_value(expr.right)
        if right is not None:
            signed = -right if isinstance(expr.op, ast.Sub) else right
            return [signed + item for item in _timestamp_offsets(expr.left, tree)]
        left = _timedelta_value(expr.left)
        if left is not None and isinstance(expr.op, ast.Add):
            return [left + item for item in _timestamp_offsets(expr.right, tree)]
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute):
        name = expr.func.attr
        if name in {"now", "today", "utcnow", "fromtimestamp", "combine"}:
            return [timedelta(0)]
        if name in {"astimezone", "replace", "strftime", "isoformat", "timestamp"}:
            return _timestamp_offsets(expr.func.value, tree)
    if isinstance(expr, ast.IfExp):
        return _timestamp_offsets(expr.body, tree) + _timestamp_offsets(expr.orelse, tree)
    return [timedelta(0)]


def _possible_dates(expr, tree):
    now_utc = datetime.now(timezone.utc)
    now_local = datetime.now().astimezone()
    if expr is None:
        return {now_utc.date(), now_local.date()}
    literal = _literal_date(expr, tree)
    if literal is not None:
        return {literal}
    expr = _unwrap_factory_expr(expr, tree)
    dates = set()
    for offset in _timestamp_offsets(expr, tree):
        dates.add((now_utc + offset).date())
        dates.add((now_local + offset).date())
    return dates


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
        if _call_name(child) == "fromtimestamp" and child.args:
            value = _number_constant(child.args[0])
            if value is not None:
                try:
                    return datetime.fromtimestamp(value, timezone.utc).date()
                except (OverflowError, OSError, ValueError):
                    return None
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
    node = _complaint_class_node(tree)
    default_expr = _default_timestamp_expression(tree, node)
    entries = []
    for agent_name, text, timestamp_value in records:
        expression = timestamp_value if timestamp_value is not None else default_expr
        entries.append(
            (
                agent_name,
                text,
                _literal_date(expression, tree),
                _possible_dates(expression, tree),
            )
        )
    return entries


def date_matches(card_text, timestamp):
    """Return whether a card shows the year, month, and day of its timestamp."""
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
