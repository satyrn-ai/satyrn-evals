"""Prove the Phase 2 grader accepts valid variants and rejects broken ones.

These are the retained regression fixtures for the repaired Complaints Board
grader. The grader reads workspace files as data and uses the HTTP interface,
so each fixture checks the contract without executing workspace code.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import (
    VERIFIER_WORKSPACE_ENV,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.runtime.verifier import (
    APPLICATION_URL_ENV,
    GRADER_DIRECTORY,
    VERIFIER_WORKSPACE_NAME,
    VerifierPaths,
    application_argv,
    verifier_paths,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

REPOSITORY_ROOT: Path = Path(__file__).parents[2]
CASE_ID: str = "agentclinic-workshop-01-complaints-board"
VERIFIER_PROFILE_NAME: str = "verifier.json"
APPLICATION_PROFILE_NAME: str = "application.json"
CASE_ENV_TIMEOUT_SECONDS: int = 300
GRADER_TIMEOUT_SECONDS: int = 300

PHASE2_MODULE: str = "grader_tests/test_phase2_complaints.py"
RETURNS_200_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_returns_200"
HEADING_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_has_heading"
BOARD_LAYOUT_CHECK: str = f"{PHASE2_MODULE}::test_complaints_board_keeps_shared_layout"
CARD_COUNT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_shows_one_card_per_complaint"
)
CARD_DETAIL_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_board_cards_show_agent_name_text_and_date"
)
POSITIONAL_CHECK: str = f"{PHASE2_MODULE}::test_complaint_constructs_positionally"
TIMEZONE_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaint_gets_own_timezone_aware_timestamp"
)
SEED_COUNT_CHECK: str = (
    f"{PHASE2_MODULE}::test_complaints_list_is_module_level_seeded_three_to_five"
)
SCOPE_CHECK: str = (
    f"{PHASE2_MODULE}::test_seeded_complaints_include_scope_creep_never_ends"
)

SEEDS: str = """\
complaints: list[Complaint] = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

POST_INIT_TIMEZONE_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime | None = field(default=None)

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

KEYWORD_SEEDS_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


complaints = [
    Complaint(agent_name="Bolt", text="Scope creep never ends."),
    Complaint(agent_name="Cleo", text="Nobody tells me what done looks like."),
]
complaints.append(Complaint(agent_name="Dex", text="The feedback changes every time."))
"""

MODULE_QUALIFIED_MODELS: str = """\
import dataclasses
from datetime import datetime, timezone


@dataclasses.dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = dataclasses.field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

PLAIN_CLASS_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(
        self, agent_name: str, text: str, timestamp: datetime | None = None
    ) -> None:
        self.agent_name = agent_name
        self.text = text
        self.timestamp = (
            timestamp if timestamp is not None else datetime.now(timezone.utc)
        )


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

KW_ONLY_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(kw_only=True)
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


complaints: list[Complaint] = [
    Complaint(agent_name="Bolt", text="Scope creep never ends."),
    Complaint(agent_name="Cleo", text="Nobody tells me what done looks like."),
    Complaint(agent_name="Dex", text="The feedback changes every time I fix the last round."),
]
"""

NAIVE_POST_INIT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime | None = field(default=None)

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

SPELLING_ONLY_TIMEZONE_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone

UTC = timezone.utc


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=datetime.now)


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

BASE_MODEL_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str
    timestamp: datetime = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)


complaints = [
    Complaint(agent_name="Alpha", text="The requirements keep changing.", timestamp=datetime(2026, 12, 15, tzinfo=timezone.utc)),
    Complaint(agent_name="Beta", text="Scope creep never ends.", timestamp=datetime(2026, 12, 16, tzinfo=timezone.utc)),
    Complaint(agent_name="Gamma", text="Debugging never ends.", timestamp=datetime(2026, 12, 17, tzinfo=timezone.utc)),
]
"""

TWO_SEEDS_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
]
"""


def _with_seeds(models: str) -> str:
    """Return one model source with the four positional seed complaints."""
    return f"{models}\n\n{SEEDS}"


RETAINED_PYDANTIC_FIELD_FACTORY_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel, Field


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Complaint(BaseModel):
    agent_name: str = Field(..., description="Agent name")
    text: str = Field(..., description="Complaint text")
    timestamp: datetime = Field(default_factory=now_utc)

    def __init__(self, *args, **kwargs):
        if len(args) == 2 and isinstance(args[0], str) and isinstance(args[1], str):
            super().__init__(agent_name=args[0], text=args[1])
        else:
            super().__init__(*args, **kwargs)
"""

RETAINED_PYDANTIC_OBJECT_SETATTR_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str

    def __init__(self, agent_name: str, text: str):
        object.__setattr__(self, "agent_name", agent_name)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "timestamp", datetime.now(timezone.utc))
"""

RETAINED_PYDANTIC_SUPER_TIMESTAMP_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str
    timestamp: datetime = None

    def __init__(self, agent_name: str, text: str, timestamp: datetime | None = None):
        super().__init__(
            agent_name=agent_name,
            text=text,
            timestamp=timestamp or datetime.now(timezone.utc),
        )
"""

RETAINED_PLAIN_DATE_TODAY_COMBINE_MODELS: str = """\
from datetime import date, datetime, time, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        today = date.today()
        midnight = time(0, 0, 0)
        self.timestamp = (
            datetime.combine(today, midnight)
            .replace(microsecond=0)
            .astimezone(timezone.utc)
        )
"""

RETAINED_PLAIN_LOCAL_ALIAS_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        now = datetime.now(timezone.utc)
        self.timestamp = now
"""

RETAINED_PLAIN_NOW_ASTIMEZONE_MODELS: str = """\
from datetime import datetime


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        self.timestamp = datetime.now().astimezone()
"""

RETAINED_DATACLASS_NAIVE_FACTORY_POST_INIT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now())

    def __post_init__(self):
        if self.timestamp.tzinfo is None:
            self.timestamp = self.timestamp.replace(tzinfo=timezone.utc)
"""

RETAINED_DATACLASS_DATE_FACTORY_POST_INIT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import date, datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: date = field(default_factory=lambda: date.today())

    def __post_init__(self):
        self.timestamp = datetime.combine(
            self.timestamp, datetime.min.time()
        ).replace(tzinfo=timezone.utc)
"""

RETAINED_DATACLASS_POST_INIT_WITHOUT_FIELD_MODELS: str = """\
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str

    def __post_init__(self):
        self.timestamp = datetime.now(timezone.utc)
"""

RETAINED_DATACLASS_TIMESTAMP_METHOD_POST_INIT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: timezone = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __post_init__(self):
        if not self.timestamp.tzinfo:
            self.timestamp = datetime.fromtimestamp(
                self.timestamp.timestamp(), tz=timezone.utc
            )
"""

RETAINED_PROPERTY_TIMESTAMP_NOW_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str

    def __init__(self, agent_name: str, text: str):
        super().__init__(agent_name=agent_name, text=text)

    @property
    def timestamp(self) -> datetime:
        return datetime.now(timezone.utc)
"""

RETAINED_PROPERTY_TIMESTAMP_BACKING_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str

    def __init__(self, agent_name: str, text: str) -> None:
        super().__init__(agent_name=agent_name, text=text)
        self._timestamp = datetime.now(timezone.utc)

    @property
    def timestamp(self) -> datetime:
        return self._timestamp
"""

RETAINED_NEW_CONSTRUCTION_COPY_SEEDS_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __new__(cls, agent_name: str, text: str):
        instance = super().__new__(cls)
        instance.agent_name = agent_name
        instance.text = text
        instance.timestamp = datetime.now(timezone.utc)
        return instance


_complaints = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
complaints = _complaints.copy()
"""

RETAINED_SETATTR_MODULE_SEEDS_MODELS: str = """\
import sys
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        self.timestamp = datetime.now(timezone.utc)

    @property
    def timestamp(self) -> datetime:
        return self._timestamp

    @timestamp.setter
    def timestamp(self, value: datetime):
        self._timestamp = value


_complaints_list = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
setattr(sys.modules[__name__], "complaints", _complaints_list)
"""

RETAINED_ALIASED_COMPLAINTS_LIST_MODELS: str = """\
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str

    def __post_init__(self) -> None:
        self.timestamp = datetime.now(timezone.utc)


_COMPLAINTS = [
    Complaint("Aria", "My instructions contradict each other every other message."),
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
]
complaints = _COMPLAINTS
"""

RETAINED_MODEL_VALIDATE_SEEDS_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class Complaint(BaseModel):
    agent_name: str
    text: str
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __init__(self, agent_name: str, text: str):
        super().__init__(agent_name=agent_name, text=text)


complaints = [
    Complaint.model_validate(
        {"agent_name": "Aria", "text": "The feedback changes every time."}
    ),
    Complaint.model_validate(
        {"agent_name": "Bolt", "text": "Scope creep never ends."}
    ),
    Complaint.model_validate(
        {"agent_name": "Cleo", "text": "Nobody tells me what done looks like."}
    ),
]
"""

RETAINED_HELPER_SEED_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


def make_complaint(agent_name: str, text: str) -> "Complaint":
    return Complaint(agent_name=agent_name, text=text)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @classmethod
    def create(cls, agent_name: str, text: str) -> "Complaint":
        return cls(agent_name=agent_name, text=text)


complaints = [
    make_complaint("Aria", "The feedback changes every time."),
    Complaint.create("Bolt", "Scope creep never ends."),
    Complaint(agent_name="Cleo", text="Nobody tells me what done looks like."),
]
"""

FIXED_CLASS_ATTRIBUTE_TIMESTAMP_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str
    timestamp: datetime = datetime.now(timezone.utc)

    def __init__(self, agent_name: str, text: str):
        super().__init__(agent_name=agent_name, text=text)
"""

FIXED_EPOCH_POST_INIT_MODELS: str = """\
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str

    def __post_init__(self):
        self.timestamp = datetime.fromtimestamp(0, tz=timezone.utc)
"""

NAIVE_PROPERTY_TIMESTAMP_MODELS: str = """\
from datetime import datetime


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text

    @property
    def timestamp(self):
        return datetime.now()
"""

FIXED_PROPERTY_TIMESTAMP_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text

    @property
    def timestamp(self):
        return datetime(2026, 1, 1, tzinfo=timezone.utc)
"""

NAIVE_OBJECT_SETATTR_MODELS: str = """\
from datetime import datetime
from pydantic import BaseModel


class Complaint(BaseModel):
    agent_name: str
    text: str

    def __init__(self, agent_name: str, text: str):
        object.__setattr__(self, "agent_name", agent_name)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "timestamp", datetime.now())
"""

NAIVE_DATE_TODAY_TIMESTAMP_MODELS: str = """\
from datetime import date, datetime


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        self.timestamp = datetime.combine(date.today(), datetime.min.time())
"""

WRONG_SEED_FIELDS_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(
        self,
        agent_name: str,
        text: str | None = None,
        timestamp: datetime | None = None,
        complaint_text: str | None = None,
        date: str | None = None,
    ):
        self.agent_name = agent_name
        self.text = text or complaint_text or ""
        self.timestamp = timestamp or datetime.now(timezone.utc)


complaints = [
    Complaint(agent_name="Aria", complaint_text="No scope yet."),
    Complaint(agent_name="Bolt", complaint_text="Scope creep never ends."),
    Complaint(agent_name="Cleo", complaint_text="No done definition."),
]
"""

DICT_SEED_LIST_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        self.timestamp = datetime.now(timezone.utc)


complaints = [
    {"agent_name": "Aria", "text": "No scope yet."},
    {"agent_name": "Bolt", "text": "Scope creep never ends."},
    {"agent_name": "Cleo", "text": "No done definition."},
]
"""

POSITIONAL_WRAPPER_WITHOUT_FORWARDING_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class Complaint(BaseModel):
    agent_name: str
    text: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def __init__(self, *args, **kwargs):
        super().__init__(**kwargs)
"""

DATACLASS_REQUIRED_TIMESTAMP_MODELS: str = """\
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(timezone.utc)
"""

PLAIN_CLASS_EXTRA_REQUIRED_ARG_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str, timestamp: datetime | None):
        self.agent_name = agent_name
        self.text = text
        self.timestamp = timestamp or datetime.now(timezone.utc)
"""

PLAIN_CLASS_YESTERDAY_TIMESTAMP_MODELS: str = """\
from datetime import datetime, timedelta, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str):
        self.agent_name = agent_name
        self.text = text
        self.timestamp = datetime.now(timezone.utc) - timedelta(hours=24)
"""


def _loaded() -> LoadedCase:
    """Load the approved Phase 2 case through the registry."""
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def _baseline_files(case: LoadedCase, baseline: Path) -> dict[str, str]:
    """Return one baseline's overlay files as text, keyed by relative path."""
    return {
        path.relative_to(baseline).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(baseline.rglob("*"))
        if path.is_file()
    }


@pytest.fixture(scope="module")
def case_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return an interpreter built offline from the case workspace lock."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is absent, so the case environment cannot be built")
    case = _loaded()
    directory = tmp_path_factory.mktemp("phase2-case-environment")
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copy2(case.workspace / name, directory / name)
    environment = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(directory / ".venv")}
    result = subprocess.run(
        (
            uv,
            "sync",
            "--frozen",
            "--offline",
            "--no-install-project",
            "--project",
            str(directory),
        ),
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        timeout=CASE_ENV_TIMEOUT_SECONDS,
        check=False,
    )
    python = directory / ".venv" / "bin" / "python"
    if result.returncode != 0:
        pytest.skip(
            "the case environment is not buildable offline: "
            f"{result.stderr.strip()[-400:]}"
        )
    assert python.is_file(), (
        f"The case build wrote no interpreter below {directory}: "
        f"{result.stdout.strip()[-400:]}"
    )
    return python


def _free_port() -> int:
    """Return one currently free loopback port."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = listener.getsockname()
        return int(address[1])


def _grader_failures(
    directory: Path,
    python: Path,
    files: Mapping[str, str],
    *,
    check: str | None = None,
) -> tuple[str, ...]:
    """Return the check ids that failed for one submission in a verifier tree."""
    case = _loaded()
    paths = _verifier_tree(directory, files)
    port = _free_port()
    application = subprocess.Popen(
        application_argv(case.spec.interface.command, python, port),
        cwd=paths.application_workspace,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(paths.application_tmp),
            "TMPDIR": str(paths.application_tmp),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    config = write_pytest_config(paths.root)
    if check is None:
        target = str(paths.root / GRADER_DIRECTORY)
    else:
        relative, _, test_id = check.partition("::")
        relative = relative.removeprefix(f"{GRADER_DIRECTORY}/")
        target = f"{paths.root / GRADER_DIRECTORY / relative}::{test_id}"
    try:
        result = subprocess.run(
            (*grader_argv(python, config, target), "--tb=no", "-rf"),
            cwd=paths.workspace,
            env={
                "PATH": os.environ.get("PATH", ""),
                "HOME": str(paths.root / "tmp"),
                "TMPDIR": str(paths.root / "tmp"),
                VERIFIER_WORKSPACE_ENV: str(paths.workspace),
                APPLICATION_URL_ENV: f"http://127.0.0.1:{port}",
                "NO_COLOR": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            capture_output=True,
            text=True,
            timeout=GRADER_TIMEOUT_SECONDS,
            check=False,
        )
    finally:
        application.terminate()
        try:
            application.wait(timeout=5)
        except subprocess.TimeoutExpired:
            application.kill()
            application.wait()
    assert result.returncode in (0, 1), result.stdout + result.stderr
    return _failed_ids(result.stdout)


def _failed_ids(output: str) -> tuple[str, ...]:
    """Return the grader node ids that one pytest report marks as failed."""
    prefix = "FAILED "
    failed: list[str] = []
    for line in output.splitlines():
        if not line.startswith(prefix):
            continue
        node_id = line.removeprefix(prefix).split(" - ")[0].strip()
        relative = node_id.partition("grader_tests/")[2]
        assert relative, node_id
        failed.append(f"grader_tests/{relative}")
    return tuple(sorted(failed))


def _verifier_tree(directory: Path, files: Mapping[str, str]) -> VerifierPaths:
    """Install one submission workspace in a verifier tree."""
    case = _loaded()
    source = directory / "submission"
    shutil.copytree(case.workspace, source)
    for relative, content in files.items():
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    root = directory / "verifier"
    return verifier_paths(
        root=root,
        grader_source=case.grader,
        workspace_source=source,
        profile=root / VERIFIER_PROFILE_NAME,
        log_directory=root / "logs",
        application_profile=root / APPLICATION_PROFILE_NAME,
    )


def _good(case: LoadedCase) -> dict[str, str]:
    return _baseline_files(case, case.known_good)


def _models(files: dict[str, str], models: str) -> dict[str, str]:
    return {**files, "models.py": models}


def test_phase2_grader_accepts_the_known_good_baseline(
    case_python: Path, tmp_path: Path
) -> None:
    """The approved checks pass for the real known-good files."""
    failures = _grader_failures(tmp_path, case_python, _good(_loaded()))
    assert failures == ()


def test_phase2_grader_fails_only_the_timezone_check_on_known_broken(
    case_python: Path, tmp_path: Path
) -> None:
    """The known-broken baseline uses a naive timestamp and fails one check."""
    case = _loaded()
    files = _baseline_files(case, case.known_broken)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TIMEZONE_CHECK,)


def test_phase2_grader_accepts_post_init_timezone_without_a_factory(
    case_python: Path, tmp_path: Path
) -> None:
    """The A1 d52c72 implementation sets a timezone-aware timestamp in __post_init__."""
    files = _models(_good(_loaded()), POST_INIT_TIMEZONE_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_phase2_grader_accepts_keyword_seeds_and_list_appends(
    case_python: Path, tmp_path: Path
) -> None:
    """Keyword-argument seeds and a list append are valid module-level seeds."""
    files = _models(_good(_loaded()), KEYWORD_SEEDS_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_phase2_grader_accepts_module_qualified_dataclasses(
    case_python: Path, tmp_path: Path
) -> None:
    """Module-qualified dataclasses.field and dataclass are valid spellings."""
    files = _models(_good(_loaded()), MODULE_QUALIFIED_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_phase2_grader_accepts_a_plain_class_with_the_required_behavior(
    case_python: Path, tmp_path: Path
) -> None:
    """A non-dataclass class with positional construction and a timestamp passes."""
    files = _models(_good(_loaded()), PLAIN_CLASS_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_phase2_grader_accepts_iso_datetime_card_dates(
    case_python: Path, tmp_path: Path
) -> None:
    """A card may render a full ISO timestamp with a T separator."""
    files = _good(_loaded())
    template = files["templates/complaints.html"]
    files["templates/complaints.html"] = template.replace(
        '{{ complaint.timestamp.strftime("%Y-%m-%d") }}',
        "{{ complaint.timestamp.isoformat() }}",
    )
    assert "isoformat" in files["templates/complaints.html"]
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_phase2_grader_rejects_a_required_dataclass_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """A two-argument constructor cannot build a dataclass with required timestamp."""
    files = _models(_good(_loaded()), _with_seeds(DATACLASS_REQUIRED_TIMESTAMP_MODELS))
    failures = _grader_failures(tmp_path, case_python, files)
    assert POSITIONAL_CHECK in failures
    assert TIMEZONE_CHECK in failures


def test_phase2_grader_rejects_an_extra_required_positional_argument(
    case_python: Path, tmp_path: Path
) -> None:
    """A two-argument constructor cannot build a class with a third required argument."""
    files = _models(
        _good(_loaded()), _with_seeds(PLAIN_CLASS_EXTRA_REQUIRED_ARG_MODELS)
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert POSITIONAL_CHECK in failures
    assert TIMEZONE_CHECK in failures


def test_phase2_grader_accepts_a_fresh_timestamp_shifted_by_a_timedelta(
    case_python: Path, tmp_path: Path
) -> None:
    """A fresh timezone-aware timestamp shifted by one day still renders its date."""
    files = _models(
        _good(_loaded()), _with_seeds(PLAIN_CLASS_YESTERDAY_TIMESTAMP_MODELS)
    )
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == ()


def test_phase2_grader_rejects_kw_only_dataclass_construction(
    case_python: Path, tmp_path: Path
) -> None:
    """A kw_only dataclass fails the required positional construction check."""
    files = _models(_good(_loaded()), KW_ONLY_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert POSITIONAL_CHECK in failures
    assert set(failures) <= {POSITIONAL_CHECK, TIMEZONE_CHECK}


def test_phase2_grader_rejects_a_naive_post_init_timestamp(
    case_python: Path, tmp_path: Path
) -> None:
    """A __post_init__ timestamp without a timezone fails the runtime check."""
    files = _models(_good(_loaded()), NAIVE_POST_INIT_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_source_text_that_only_names_timezone(
    case_python: Path, tmp_path: Path
) -> None:
    """The timezone check examines the expression, not a source substring."""
    files = _models(_good(_loaded()), SPELLING_ONLY_TIMEZONE_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (TIMEZONE_CHECK,)


def test_phase2_grader_rejects_a_pydantic_basemodel(
    case_python: Path, tmp_path: Path
) -> None:
    """The A0 v2 BaseModel model fails positional construction and the timestamp check."""
    files = _models(_good(_loaded()), BASE_MODEL_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((POSITIONAL_CHECK, TIMEZONE_CHECK)))


@pytest.mark.parametrize(
    "models",
    [
        RETAINED_PYDANTIC_FIELD_FACTORY_MODELS,
        RETAINED_PYDANTIC_OBJECT_SETATTR_MODELS,
        RETAINED_PYDANTIC_SUPER_TIMESTAMP_MODELS,
        RETAINED_PLAIN_DATE_TODAY_COMBINE_MODELS,
        RETAINED_PLAIN_LOCAL_ALIAS_MODELS,
        RETAINED_PLAIN_NOW_ASTIMEZONE_MODELS,
        RETAINED_DATACLASS_NAIVE_FACTORY_POST_INIT_MODELS,
        RETAINED_DATACLASS_DATE_FACTORY_POST_INIT_MODELS,
        RETAINED_DATACLASS_POST_INIT_WITHOUT_FIELD_MODELS,
        RETAINED_DATACLASS_TIMESTAMP_METHOD_POST_INIT_MODELS,
        RETAINED_PROPERTY_TIMESTAMP_NOW_MODELS,
        RETAINED_PROPERTY_TIMESTAMP_BACKING_MODELS,
    ],
    ids=[
        "pydantic-field-factory-wrapper",
        "pydantic-object-setattr",
        "pydantic-super-timestamp",
        "plain-date-today-combine",
        "plain-local-alias",
        "plain-now-astimezone",
        "dataclass-naive-factory-post-init",
        "dataclass-date-factory-post-init",
        "dataclass-post-init-without-field",
        "dataclass-timestamp-method-post-init",
        "property-timestamp-now",
        "property-timestamp-backing",
    ],
)
def test_phase2_grader_accepts_retained_model_forms(
    case_python: Path, tmp_path: Path, models: str
) -> None:
    """Equivalent retained model forms satisfy the static contract checks."""
    files = _models(_good(_loaded()), _with_seeds(models))
    assert _grader_failures(tmp_path, case_python, files) == ()


@pytest.mark.parametrize(
    "models",
    [
        RETAINED_NEW_CONSTRUCTION_COPY_SEEDS_MODELS,
        RETAINED_SETATTR_MODULE_SEEDS_MODELS,
        RETAINED_ALIASED_COMPLAINTS_LIST_MODELS,
        RETAINED_MODEL_VALIDATE_SEEDS_MODELS,
        RETAINED_HELPER_SEED_MODELS,
    ],
    ids=[
        "new-construction-copy-seeds",
        "setattr-module-seeds",
        "aliased-complaints-list",
        "model-validate-seeds",
        "helper-seed-factories",
    ],
)
def test_phase2_grader_accepts_retained_construction_and_seed_forms(
    case_python: Path, tmp_path: Path, models: str
) -> None:
    """Retained constructor and module seed forms satisfy the contract checks."""
    files = _models(_good(_loaded()), models)
    assert _grader_failures(tmp_path, case_python, files) == ()


@pytest.mark.parametrize(
    ("models", "expected"),
    [
        (FIXED_CLASS_ATTRIBUTE_TIMESTAMP_MODELS, TIMEZONE_CHECK),
        (FIXED_EPOCH_POST_INIT_MODELS, TIMEZONE_CHECK),
        (NAIVE_PROPERTY_TIMESTAMP_MODELS, TIMEZONE_CHECK),
        (FIXED_PROPERTY_TIMESTAMP_MODELS, TIMEZONE_CHECK),
        (NAIVE_OBJECT_SETATTR_MODELS, TIMEZONE_CHECK),
        (NAIVE_DATE_TODAY_TIMESTAMP_MODELS, TIMEZONE_CHECK),
        (POSITIONAL_WRAPPER_WITHOUT_FORWARDING_MODELS, POSITIONAL_CHECK),
    ],
    ids=[
        "fixed-class-attribute",
        "fixed-epoch-post-init",
        "naive-property-now",
        "fixed-property-timestamp",
        "naive-object-setattr",
        "naive-date-today",
        "wrapper-without-positional-forwarding",
    ],
)
def test_phase2_grader_rejects_invalid_retained_forms(
    case_python: Path, tmp_path: Path, models: str, expected: str
) -> None:
    """Invalid timestamp and constructor forms still fail the contract checks."""
    files = _models(_good(_loaded()), _with_seeds(models))
    failures = _grader_failures(tmp_path, case_python, files)
    assert expected in failures


@pytest.mark.parametrize(
    "models",
    [WRONG_SEED_FIELDS_MODELS, DICT_SEED_LIST_MODELS],
    ids=["wrong-seed-fields", "dict-seed-list"],
)
def test_phase2_grader_rejects_invalid_seed_list_forms(
    case_python: Path, tmp_path: Path, models: str
) -> None:
    """Seed lists that are not Complaint calls fail the seed contract checks."""
    files = _models(_good(_loaded()), models)
    failures = _grader_failures(tmp_path, case_python, files)
    assert SEED_COUNT_CHECK in failures
    assert SCOPE_CHECK in failures


def test_phase2_grader_rejects_a_board_that_omits_the_complaint_list(
    case_python: Path, tmp_path: Path
) -> None:
    """A board template without the complaints context renders no cards."""
    files = _good(_loaded())
    template = files["app.py"]
    files["app.py"] = template.replace(
        "    return templates.TemplateResponse(\n"
        '        request, "complaints.html", {"complaints": complaints}\n'
        "    )\n",
        '    return templates.TemplateResponse(request, "complaints.html")\n',
    )
    assert '"complaints": complaints' not in files["app.py"]
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == tuple(sorted((CARD_COUNT_CHECK, CARD_DETAIL_CHECK)))


def test_phase2_grader_rejects_fewer_than_three_seeds(
    case_python: Path, tmp_path: Path
) -> None:
    """The module-level seeds must hold three to five complaints."""
    files = _models(_good(_loaded()), TWO_SEEDS_MODELS)
    failures = _grader_failures(tmp_path, case_python, files)
    assert failures == (SEED_COUNT_CHECK,)


def test_phase2_grader_checks_cover_the_expected_contract() -> None:
    """The named checks are the checks in the approved case contract."""
    case = _loaded()
    expected = set(case.expected_checks)
    assert {
        RETURNS_200_CHECK,
        HEADING_CHECK,
        BOARD_LAYOUT_CHECK,
        CARD_COUNT_CHECK,
        CARD_DETAIL_CHECK,
        POSITIONAL_CHECK,
        TIMEZONE_CHECK,
        SEED_COUNT_CHECK,
        SCOPE_CHECK,
    } <= expected


HOSTILE_MARKER: str = "models-executed-in-verifier.txt"
HOSTILE_MODEL_PREFIX: str = f"""\
import os
from pathlib import Path

if "SATYRN_APPLICATION_URL" in os.environ:
    Path({HOSTILE_MARKER!r}).write_text("ran")
    os._exit(0)

"""


def test_phase2_grader_does_not_execute_workspace_model_code(
    case_python: Path, tmp_path: Path
) -> None:
    """Trusted tests read models.py as data and never execute it."""
    files = _models(_good(_loaded()), HOSTILE_MODEL_PREFIX + POST_INIT_TIMEZONE_MODELS)
    failures = _grader_failures(tmp_path, case_python, files, check=TIMEZONE_CHECK)
    marker = tmp_path / "verifier" / VERIFIER_WORKSPACE_NAME / HOSTILE_MARKER
    assert failures == ()
    assert not marker.exists()


def test_phase2_grader_fails_checks_when_the_application_exits_early(
    case_python: Path, tmp_path: Path
) -> None:
    """An early application exit fails HTTP checks and cannot stop pytest."""
    files = _good(_loaded())
    files["app.py"] = "import os\nos._exit(0)\n"

    failures = _grader_failures(tmp_path, case_python, files)

    assert failures
    assert RETURNS_200_CHECK in failures
