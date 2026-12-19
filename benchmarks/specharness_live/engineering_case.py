"""A pinned source task and three disjoint sets of executable examples."""

from dataclasses import dataclass

from delivery_cases import suite

Example = tuple[str, str]


@dataclass(frozen=True)
class EngineeringCase:
    path: str
    revision: str
    symbol: str
    requirement: str
    adapter: str
    initial: str
    proposal: str
    reference: str
    smoke: Example
    checks: tuple[Example, ...]
    probe: Example
    hidden: tuple[Example, ...]
    origin: str
    hint: str

    @property
    def editable(self):
        return "core/target.py"

    @property
    def prompt(self):
        return (
            f"Fix {self.editable}. Use unittest. {self.requirement} "
            "Read subject.py for the public apply(value) contract. "
            "Both input and output are strings. Preserve all other files."
        )

    @property
    def files(self):
        return {
            "core/__init__.py": "",
            self.editable: self.initial,
            "subject.py": self.adapter,
            "test_smoke.py": suite([("test_existing", self.smoke)]),
        }
