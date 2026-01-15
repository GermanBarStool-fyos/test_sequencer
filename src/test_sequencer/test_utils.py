from typing import Any
from enum import Enum
from dataclasses import dataclass, asdict
    
class AssertionType(Enum):
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    BETWEEN = "between"
    EQUAL_TO = "equals"
    NOT_EQUAL_TO = "not_equal_to"
    IS = "is"
    IS_NOT = "is_not"

@dataclass
class AssertionData:
    name: str
    type: AssertionType
    measured_value: Any
    threshold: Any
    passing_assertion: bool
    
    def to_dict(self) -> dict:
        """
        Returns a dictionary representation of the AssertionData instance.
        """
        return asdict(self)
