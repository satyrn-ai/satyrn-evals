"""Prove the Medium r2 grader contract matrix, separate from the fixture proof."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from satyrn_evals.cases.loader import LoadedCase
from satyrn_evals.runtime.verifier import VERIFIER_WORKSPACE_NAME
from tests.cases.medium_grader_support import (
    DOCTYPE_CHECK,
    IDENTITY_CHECK,
    LANGUAGE_CHECK,
    MODEL_CONTRACT_CHECK,
    NAV_CHECK,
    ORDER_CHECK,
    RESOLVE_CHECK,
    RETURNS_200_CHECK,
    SEED_DETAIL_CHECK,
    SEED_IDS_CHECK,
    build_case_python,
    good_files,
    grader_failures,
    loaded_case,
    models_files,
)

if TYPE_CHECKING:
    from pathlib import Path

NAMED_FACTORY_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


def allocate_id() -> int:
    return next(_ids)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: int = field(default_factory=allocate_id)
    status: str = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

POST_INIT_TIMESTAMP_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime | None = field(default=None)
    id: int = field(default_factory=lambda: next(_ids))
    status: str = "open"

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

KEYWORD_SEEDS_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: int = field(default_factory=lambda: next(_ids))
    status: str = "open"


complaints = [
    Complaint(agent_name="Aria", text="My instructions contradict each other every other message."),
    Complaint(agent_name="Bolt", text="Scope creep never ends."),
    Complaint(agent_name="Cleo", text="Nobody tells me what done looks like."),
]
complaints.append(Complaint(agent_name="Dex", text="The feedback changes every time I fix the last round."))
"""

APPENDED_SEEDS_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: int = field(default_factory=lambda: next(_ids))
    status: str = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
]
complaints.append(Complaint("Cleo", "Nobody tells me what done looks like."))
complaints.append(Complaint("Dex", "The feedback changes every time I fix the last round."))
"""

MODULE_QUALIFIED_MODELS: str = """\
import dataclasses
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


@dataclasses.dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = dataclasses.field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    id: int = dataclasses.field(default_factory=lambda: next(_ids))
    status: str = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

PLAIN_CLASS_MODELS: str = """\
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


class Complaint:
    def __init__(
        self, agent_name: str, text: str, timestamp: datetime | None = None
    ) -> None:
        self.agent_name = agent_name
        self.text = text
        self.timestamp = (
            timestamp if timestamp is not None else datetime.now(timezone.utc)
        )
        self.id = next(_ids)
        self.status = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

FIXED_NON_UTC_TIMESTAMP_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from itertools import count

_ids = count(1)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(
        default_factory=lambda: datetime(
            2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2))
        )
    )
    id: int = field(default_factory=lambda: next(_ids))
    status: str = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

NAIVE_TIMESTAMP_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime
from itertools import count

_ids = count(1)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=datetime.now)
    id: int = field(default_factory=lambda: next(_ids))
    status: str = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

WRONG_STATUS_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import count

_ids = count(1)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: int = field(default_factory=lambda: next(_ids))
    status: str = "closed"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

DUPLICATE_ID_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: int = 1
    status: str = "open"


complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

POSITION_ID_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone

complaints: list["Complaint"] = []


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: int = field(default_factory=lambda: len(complaints))
    status: str = "open"


complaints.append(
    Complaint("Aria", "My instructions contradict each other every other message.")
)
complaints.append(Complaint("Bolt", "Scope creep never ends."))
complaints.append(Complaint("Cleo", "Nobody tells me what done looks like."))
complaints.append(
    Complaint("Dex", "The feedback changes every time I fix the last round.")
)
"""

HOSTILE_MARKER: str = "models-executed-in-verifier.txt"
HOSTILE_MODEL_PREFIX: str = f"""\
import os
from pathlib import Path

if "SATYRN_APPLICATION_URL" in os.environ:
    Path({HOSTILE_MARKER!r}).write_text("ran")
    os._exit(0)

"""


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return an interpreter built offline from the case workspace lock."""
    return build_case_python(tmp_path_factory)


def _good() -> dict[str, str]:
    case: LoadedCase = loaded_case()
    return good_files(case)


def test_medium_grader_accepts_a_named_id_factory(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), NAMED_FACTORY_MODELS)
    assert grader_failures(tmp_path, case_python, files) == ()


def test_medium_grader_accepts_post_init_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), POST_INIT_TIMESTAMP_MODELS)
    assert grader_failures(tmp_path, case_python, files) == ()


def test_medium_grader_accepts_keyword_seeds(case_python: Path, tmp_path: Path) -> None:
    files = models_files(_good(), KEYWORD_SEEDS_MODELS)
    assert grader_failures(tmp_path, case_python, files) == ()


def test_medium_grader_accepts_appended_seeds(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), APPENDED_SEEDS_MODELS)
    assert grader_failures(tmp_path, case_python, files) == ()


def test_medium_grader_accepts_module_qualified_dataclasses(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), MODULE_QUALIFIED_MODELS)
    assert grader_failures(tmp_path, case_python, files) == ()


def test_medium_grader_accepts_iso_datetime_card_dates(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    template = files["templates/complaints.html"]
    rendered = '{{ complaint.timestamp.strftime("%Y-%m-%d") }}'
    assert rendered in template
    files["templates/complaints.html"] = template.replace(
        rendered, "{{ complaint.timestamp.isoformat() }}"
    )
    assert grader_failures(tmp_path, case_python, files) == ()


def test_medium_grader_rejects_a_plain_class(case_python: Path, tmp_path: Path) -> None:
    files = models_files(_good(), PLAIN_CLASS_MODELS)
    failures = grader_failures(tmp_path, case_python, files)
    assert MODEL_CONTRACT_CHECK in failures


def test_medium_grader_rejects_a_fixed_non_utc_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), FIXED_NON_UTC_TIMESTAMP_MODELS)
    failures = grader_failures(tmp_path, case_python, files)
    assert MODEL_CONTRACT_CHECK in failures


def test_medium_grader_rejects_a_naive_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), NAIVE_TIMESTAMP_MODELS)
    failures = grader_failures(tmp_path, case_python, files)
    assert MODEL_CONTRACT_CHECK in failures


def test_medium_grader_rejects_a_wrong_status_default(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), WRONG_STATUS_MODELS)
    failures = grader_failures(tmp_path, case_python, files)
    assert IDENTITY_CHECK in failures


def test_medium_grader_rejects_duplicate_seed_ids(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), DUPLICATE_ID_MODELS)
    failures = grader_failures(tmp_path, case_python, files)
    assert IDENTITY_CHECK in failures
    assert SEED_IDS_CHECK in failures


def test_medium_grader_rejects_ids_recomputed_from_position(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), POSITION_ID_MODELS)
    failures = grader_failures(tmp_path, case_python, files)
    assert IDENTITY_CHECK in failures


def test_medium_grader_rejects_a_wrong_displayed_date(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    template = files["templates/complaints.html"]
    rendered = '{{ complaint.timestamp.strftime("%Y-%m-%d") }}'
    assert rendered in template
    files["templates/complaints.html"] = template.replace(
        rendered, "2020-01-01T12:34:56+00:00"
    )
    failures = grader_failures(tmp_path, case_python, files)
    assert SEED_DETAIL_CHECK in failures


def test_medium_grader_rejects_loss_of_the_home_route(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    route = (
        '@app.get("/")\n'
        "def home(request: Request):\n"
        '    return templates.TemplateResponse(request, "home.html")\n\n\n'
    )
    assert route in files["app.py"]
    files["app.py"] = files["app.py"].replace(route, "")
    failures = grader_failures(tmp_path, case_python, files)
    assert set(failures) == {
        RETURNS_200_CHECK,
        DOCTYPE_CHECK,
        LANGUAGE_CHECK,
        NAV_CHECK,
    }


def test_medium_grader_rejects_loss_of_an_earlier_board_route(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    route = (
        '@app.get("/complaints")\n'
        "def board(request: Request):\n"
        "    return templates.TemplateResponse(\n"
        '        request, "complaints.html", {"complaints": complaints}\n'
        "    )\n\n\n"
    )
    assert route in files["app.py"]
    files["app.py"] = files["app.py"].replace(route, "")
    failures = grader_failures(tmp_path, case_python, files)
    assert failures
    assert all(
        failure.startswith(
            (
                "grader_tests/test_phase2_board.py",
                "grader_tests/test_phase3_add.py",
                "grader_tests/test_phase4_resolve_reopen.py",
            )
        )
        for failure in failures
    )


def test_medium_grader_rejects_a_later_reorder_regression(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    entry = (
        "            complaint.status = status\n"
        '            return RedirectResponse("/complaints", status_code=303)'
    )
    assert entry in files["app.py"]
    files["app.py"] = files["app.py"].replace(
        entry,
        "            complaint.status = status\n"
        "            complaints.append(complaints.pop(complaints.index(complaint)))\n"
        '            return RedirectResponse("/complaints", status_code=303)',
    )
    failures = grader_failures(tmp_path, case_python, files)
    assert ORDER_CHECK in failures


def test_medium_grader_rejects_a_later_status_regression(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    entry = '    return set_status(complaint_id, "resolved")'
    assert entry in files["app.py"]
    files["app.py"] = files["app.py"].replace(
        entry, '    return RedirectResponse("/complaints", status_code=303)'
    )
    failures = grader_failures(tmp_path, case_python, files)
    assert RESOLVE_CHECK in failures


def test_medium_grader_does_not_execute_workspace_model_code(
    case_python: Path, tmp_path: Path
) -> None:
    files = models_files(_good(), HOSTILE_MODEL_PREFIX + NAMED_FACTORY_MODELS)
    failures = grader_failures(tmp_path, case_python, files, check=MODEL_CONTRACT_CHECK)
    marker = tmp_path / "verifier" / VERIFIER_WORKSPACE_NAME / HOSTILE_MARKER
    assert failures == ()
    assert not marker.exists()


def test_medium_grader_fails_checks_when_the_application_exits_early(
    case_python: Path, tmp_path: Path
) -> None:
    files = _good()
    files["app.py"] = "import os\nos._exit(0)\n"

    failures = grader_failures(tmp_path, case_python, files)

    assert failures
    assert RETURNS_200_CHECK in failures
