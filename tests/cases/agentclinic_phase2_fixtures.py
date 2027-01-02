"""Source inputs for the Phase 2 model, seed, and board regressions."""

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
"""The d52c72 submission, which sets an aware timestamp in __post_init__."""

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

POSITIONAL_ONLY_MODELS: str = """\
from datetime import datetime, timezone


class Complaint:
    def __init__(self, agent_name: str, text: str, /) -> None:
        self.agent_name = agent_name
        self.text = text
        self.timestamp = datetime.now(timezone.utc)


complaints: list[Complaint] = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""
"""A valid model whose two required parameters are positional-only."""

PERMITTED_PYDANTIC_MODELS: str = """\
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class Complaint(BaseModel):
    agent_name: str
    text: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def __init__(self, agent_name: str, text: str) -> None:
        super().__init__(agent_name=agent_name, text=text)


complaints = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""
"""A Pydantic model with an explicit positional constructor."""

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

EXTRA_REQUIRED_ARGUMENT_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    category: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


complaints = [
    Complaint("Bolt", "Scope creep never ends.", "scope"),
    Complaint("Cleo", "Nobody tells me what done looks like.", "requirements"),
    Complaint("Dex", "The feedback changes every time.", "feedback"),
]
"""

FIXED_TIMESTAMP_MODELS: str = """\
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = datetime(2026, 12, 15, tzinfo=timezone.utc)


complaints = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
]
"""

SHARED_TIMESTAMP_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone

UTC_TIMESTAMP = datetime.now(timezone.utc)


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: UTC_TIMESTAMP)


complaints = [
    Complaint("Bolt", "Scope creep never ends."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time I fix the last round."),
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
"""The invalid A0 Pydantic submission with fixed, explicit timestamps."""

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

MISSING_SCOPE_MODELS: str = """\
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Complaint:
    agent_name: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


complaints = [
    Complaint("Aria", "My instructions contradict each other."),
    Complaint("Cleo", "Nobody tells me what done looks like."),
    Complaint("Dex", "The feedback changes every time."),
]
"""

NESTED_AND_EXTRA_CARDS: str = """\
    <div class="card nested-card">
      Nested notes for {{ complaint.agent_name }}: {{ complaint.text }}
    </div>
"""
"""A nested card that inherits complaint text from its outer card."""

UNRELATED_CARD: str = """\
<div class="card" id="unrelated-card">
  <div class="card-body">This card does not describe a complaint.</div>
</div>
"""
"""An unrelated outermost card that the complaint count must ignore."""
