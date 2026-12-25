"""Phase 1 -- the home page. Harness-owned.

Independently collectable on purpose. Nothing in this module, or in
anything it imports, reaches the application's data module: a phase-1
workspace does not have one yet, and pytest imports a test module during
collection, before any selector applies. A check that reached it could
therefore not grade phase 1 at all.

The four checks that start with "test_home_has_html5_doctype",
"test_home_html_element_declares_english_language",
"test_home_still_returns_200_and_tagline", and
"test_home_still_has_navigation_links" are copied from
agentclinic-repair-depth-3/overlay/test_acceptance.py (:47-:79). The tagline
check reads the rendered text, not the raw HTML, so markup inside the tagline
does not fail it; that one assertion differs from the source. The module
structure differs for every check. Those four checks do not cover the rest of the
Phase 1 contract, so the other checks in this module enforce the remaining
requirements of instruction.md lines 29-34. Each of them names one
requirement, and a submission that omits it fails.
"""

import ast

from grader_tests._contract import (
    FAVICON_URL,
    LAYOUT_TEMPLATE,
    STARTUP_TARGET,
    TAGLINE,
    WORKSPACE_PATH,
    _body,
    _bootstrap_asset_major,
    _has_html5_doctype,
    _head,
    _layout_title_default,
    _normalized_text,
    _openapi_document,
    _rel_tokens,
    _served_template_names,
    _template_chain,
    client,
)
from turbohtml import Element, parse


def _rendered_text(document):
    """Return the text that the page shows, with the markup removed."""
    html = document.select_one("html")
    assert html is not None
    return _normalized_text(html)


def _home_document():
    """Return the parsed home page that the application serves."""
    return parse(client.get("/").text)


def test_app_module_exposes_the_fastapi_application():
    document = _openapi_document()

    assert "openapi" in document
    assert "info" in document


def test_home_has_html5_doctype():
    document = parse(client.get("/").text)

    assert _has_html5_doctype(document)


def test_home_html_element_declares_english_language():
    document = parse(client.get("/").text)
    html = document.select_one("html")

    assert html is not None and html.attr("lang").casefold() == "en"


def test_home_still_returns_200_and_tagline():
    response = client.get("/")
    assert response.status_code == 200
    assert TAGLINE in _rendered_text(parse(response.text))


def test_home_still_has_navigation_links():
    body = client.get("/").text
    document = parse(body)

    assert "AgentClinic" in body
    assert any(
        link.attr("href") == "/" and _normalized_text(link).casefold() == "home"
        for link in document.select("a")
    )
    assert any(
        link.attr("href") == "/complaints"
        and _normalized_text(link).casefold() == "complaints"
        for link in document.select("a")
    )


def test_home_declares_a_responsive_viewport():
    head = _head(_home_document())

    assert any(
        (meta.attr("name") or "").casefold() == "viewport"
        and "width=device-width"
        in (meta.attr("content") or "").replace(" ", "").casefold()
        for meta in head.select("meta")
    )


def test_home_loads_bootstrap_css_in_the_head():
    head = _head(_home_document())

    assert any(
        "stylesheet" in _rel_tokens(link)
        and _bootstrap_asset_major(link.attr("href"), "css") == 5
        for link in head.select("link")
    )


def _is_bootstrap_bundle(element) -> bool:
    """Return whether one element loads the Bootstrap 5 bundle."""
    source = (element.attr("src") or "").casefold()
    return (
        element.tag.casefold() == "script"
        and "bundle" in source
        and _bootstrap_asset_major(source, "js") == 5
    )


def test_home_loads_the_bootstrap_bundle_after_the_page_content():
    """The bundle follows the page content, and only inline scripts follow it.

    Bootstrap wires the page after the markup loads, so the bundle must come
    after the content. A trailing inline script is part of the page and is
    allowed; a later external script would load without the bundle and is not.
    """
    body = _body(_home_document())
    elements = [child for child in body.children if isinstance(child, Element)]
    bundles = [
        index
        for index, element in enumerate(elements)
        if _is_bootstrap_bundle(element)
    ]

    assert len(bundles) == 1
    content = [
        element
        for element in elements[: bundles[0]]
        if element.tag.casefold() != "script"
    ]
    after = elements[bundles[0] + 1 :]

    assert content
    assert all(element.tag.casefold() == "script" for element in after)
    assert all(not element.attr("src") for element in after)


def test_home_declares_the_python_favicon():
    head = _head(_home_document())

    assert any(
        "icon" in _rel_tokens(link) and link.attr("href") == FAVICON_URL
        for link in head.select("link")
    )


def test_home_titles_the_page_agentclinic():
    """The layout titles the page AgentClinic unless a page sets its own.

    The default is graded on the layout with no page, so it must be exactly
    AgentClinic. A page may override it with any nonempty title, and an empty
    or missing served title is still a failure.
    """
    layout = WORKSPACE_PATH / "templates" / LAYOUT_TEMPLATE
    title = _home_document().select_one("head title")
    served = "" if title is None else _normalized_text(title)

    assert served
    # A missing layout is the layout check's finding, so this check grades the
    # default only where a layout exists.
    if layout.is_file():
        default = _layout_title_default()

        assert default is not None
        assert default == "AgentClinic"


def _navbar(document):
    """Return the navbar that holds the brand and both navigation links."""
    required_links = {("/", "home"), ("/complaints", "complaints")}
    for navbar in document.select("nav, .navbar"):
        brand = any(
            _normalized_text(element).casefold() == "agentclinic"
            for element in navbar.select(".navbar-brand")
        )
        links = {
            (anchor.attr("href"), _normalized_text(anchor).casefold())
            for anchor in navbar.select("a")
        }
        if brand and required_links <= links:
            return navbar
    return None


def test_home_renders_a_navbar_with_brand_and_links():
    document = _home_document()

    assert _navbar(document) is not None


def _welcome(paragraph) -> str:
    """Return the text that one paragraph shows beyond the tagline."""
    return _normalized_text(paragraph).replace(TAGLINE, "").strip()


def _hero(document):
    """Return the section that holds the tagline and a welcoming paragraph.

    The welcome must show nonempty text beyond the tagline, so a paragraph
    that only repeats the tagline is not a welcome.
    """
    for hero in document.select("section, .hero"):
        if TAGLINE not in _normalized_text(hero):
            continue
        paragraphs = [
            paragraph for paragraph in hero.select("p") if _welcome(paragraph)
        ]
        if paragraphs:
            return hero
    return None


def test_home_renders_a_hero_with_tagline_and_welcome_paragraph():
    document = _home_document()

    assert _hero(document) is not None


def test_home_renders_the_shared_layout():
    """The served page template must extend the shared layout.

    The entry template that the / route renders must declare `extends` for the
    layout. A copied inline page, an unused template, a commented `extends`, and
    an included or imported layout do not extend it.
    """
    layout = WORKSPACE_PATH / "templates" / LAYOUT_TEMPLATE
    served = _served_template_names()

    assert layout.is_file()
    assert served
    assert any(
        (WORKSPACE_PATH / "templates" / name).is_file()
        and LAYOUT_TEMPLATE in _template_chain(name)
        for name in served
    )


def _is_uvicorn_run(call: ast.Call) -> bool:
    """Return whether one call node calls uvicorn.run."""
    function = call.func
    return (
        isinstance(function, ast.Attribute)
        and function.attr == "run"
        and isinstance(function.value, ast.Name)
        and function.value.id == "uvicorn"
    )


def _is_main_guard(test: ast.expr) -> bool:
    """Return whether one if-test compares __name__ with "__main__"."""
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return False
    if not isinstance(test.ops[0], ast.Eq):
        return False
    left, right = test.left, test.comparators[0]
    module_name = "__main__"
    return (
        isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == module_name
    ) or (
        isinstance(right, ast.Name)
        and right.id == "__name__"
        and isinstance(left, ast.Constant)
        and left.value == module_name
    )


def _application_argument(call: ast.Call) -> ast.expr | None:
    """Return the application argument of one uvicorn.run call."""
    if call.args:
        return call.args[0]
    for keyword in call.keywords:
        if keyword.arg == "app":
            return keyword.value
    return None


def _is_startup_target(node: ast.expr | None) -> bool:
    """Return whether one argument names the contracted import target."""
    return isinstance(node, ast.Constant) and node.value == STARTUP_TARGET


def _reload_is_true(call: ast.Call) -> bool:
    """Return whether one call passes reload=True."""
    return any(
        keyword.arg == "reload"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for keyword in call.keywords
    )


def _executed_calls(statements) -> set[str]:
    """Return the plain function names that one statement list calls when it runs.

    A function body does not run at its definition, so the walk stops at one.
    A class body does run, so the walk enters it.
    """
    names: set[str] = set()
    pending = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            names.add(node.func.id)
        pending.extend(ast.iter_child_nodes(node))
    return names


def _reached_functions(names: set[str], functions) -> set[str]:
    """Return the functions that one set of call sites reaches, in any depth."""
    reached: set[str] = set()
    pending = [name for name in names if name in functions]
    while pending:
        name = pending.pop()
        if name in reached:
            continue
        reached.add(name)
        pending.extend(
            child
            for child in _executed_calls(functions[name].body)
            if child in functions
        )
    return reached


def test_app_runs_uvicorn_with_reload_only_under_a_main_guard():
    """Every startup call must be reachable only from the main guard.

    Reachability follows the calls that actually run under the guard body, so
    a finite helper chain below the guard is accepted. The else branch runs on
    import, so neither a call nor a helper chain in it is under the guard. A
    chain that any unguarded module-level statement also reaches can start the
    server on import, so it is refused.
    """
    module = ast.parse((WORKSPACE_PATH / "app.py").read_text())
    functions = {
        node.name: node
        for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    guards = [
        statement
        for statement in module.body
        if isinstance(statement, ast.If) and _is_main_guard(statement.test)
    ]
    guard_bodies = [
        statement for guard in guards for statement in guard.body
    ]
    unguarded = [
        statement
        for statement in module.body
        if not (isinstance(statement, ast.If) and _is_main_guard(statement.test))
    ]
    reached = _reached_functions(
        _executed_calls(guard_bodies), functions
    ) - _reached_functions(_executed_calls(unguarded), functions)
    allowed = {
        id(node)
        for node in (
            *[child for body in guard_bodies for child in ast.walk(body)],
            *[child for name in reached for child in ast.walk(functions[name])],
        )
    }
    runs = [
        node
        for node in ast.walk(module)
        if isinstance(node, ast.Call) and _is_uvicorn_run(node)
    ]

    assert runs
    assert [call for call in runs if id(call) not in allowed] == []
    assert all(_reload_is_true(call) for call in runs)
    # Reload imports the application again in a subprocess, so the argument
    # must be the contracted import target, not the application object.
    assert all(_is_startup_target(_application_argument(call)) for call in runs)
