from __future__ import annotations

import re
from dataclasses import dataclass

from typing_extensions import Self

from sqlalchemy_declarative_extensions.dialects.from_string import FromStrings
from sqlalchemy_declarative_extensions.trigger import base


class TriggerTimes(FromStrings):
    before = "BEFORE"
    after = "AFTER"
    instead_of = "INSTEAD OF"


class TriggerEvents(FromStrings):
    insert = "INSERT"
    update = "UPDATE"
    delete = "DELETE"


_trigger_pattern = re.compile(
    r"^\s*CREATE\s+TRIGGER\s+.+?\s+"
    r"(?P<time>BEFORE|AFTER|INSTEAD\s+OF)\s+"
    r"(?P<event>INSERT|UPDATE|DELETE)\s+"
    r"ON\s+(?P<on>\S+)\s+"
    r"(?:FOR\s+EACH\s+ROW\s+)?"
    r"BEGIN\s+(?P<body>.*?)\s*END\s*;?\s*$",
    re.IGNORECASE | re.DOTALL,
)


def normalize_body(body: str) -> str:
    """Collapse whitespace and drop the trailing semicolon, for comparison."""
    return " ".join(body.split()).rstrip(";").strip()


@dataclass
class Trigger(base.Trigger):
    """Describes a SQLite trigger.

    `execute` is the body of the trigger, i.e. the statement(s) between `BEGIN` and `END`.
    Some trigger options (`UPDATE OF`, `WHEN`) are not **currently** supported.
    """

    time: TriggerTimes
    event: TriggerEvents

    @classmethod
    def from_sql(cls, name: str, sql: str) -> Self:
        """Parse a trigger from its `CREATE TRIGGER` statement, as stored by SQLite."""
        match = _trigger_pattern.match(sql)
        if match is None:
            raise ValueError(f"Unsupported SQLite trigger definition: {sql!r}")

        return cls(
            name=name,
            time=TriggerTimes.from_string(" ".join(match["time"].upper().split())),
            event=TriggerEvents.from_string(match["event"]),
            on=match["on"].strip('"`[]'),
            execute=normalize_body(match["body"]),
        )

    @classmethod
    def before(
        cls, event: TriggerEvents | str, *, execute: str, on: str = "", name: str = ""
    ) -> Self:
        return cls(
            name=name,
            time=TriggerTimes.before,
            event=TriggerEvents.from_string(event),
            on=on,
            execute=normalize_body(execute),
        )

    @classmethod
    def after(
        cls, event: TriggerEvents | str, *, execute: str, on: str = "", name: str = ""
    ) -> Self:
        return cls(
            name=name,
            time=TriggerTimes.after,
            event=TriggerEvents.from_string(event),
            on=on,
            execute=normalize_body(execute),
        )

    @classmethod
    def instead_of(
        cls, event: TriggerEvents | str, *, execute: str, on: str = "", name: str = ""
    ) -> Self:
        return cls(
            name=name,
            time=TriggerTimes.instead_of,
            event=TriggerEvents.from_string(event),
            on=on,
            execute=normalize_body(execute),
        )

    def to_sql_create(self) -> str:
        """Return a trigger CREATE statement.

        CREATE TRIGGER trigger_name
        { BEFORE | AFTER | INSTEAD OF } { INSERT | UPDATE | DELETE }
        ON table_name FOR EACH ROW
        BEGIN trigger_body; END
        """
        assert isinstance(self.execute, str)
        body = normalize_body(self.execute)
        return (
            f"CREATE TRIGGER {self.name} {self.time.value} {self.event.value}"
            f" ON {self.on} FOR EACH ROW BEGIN {body}; END;"
        )

    def to_sql_drop(self) -> str:
        return f"DROP TRIGGER {self.name};"
