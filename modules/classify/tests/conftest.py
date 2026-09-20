import pytest

from app.rules import Child, RuleSet, default_rules

LINA = Child("lina", ("Lina Martin",))
JADE = Child("jade", ("Jade Martin", "Jaja"))


@pytest.fixture
def rules() -> RuleSet:
    """The built-in words, and two siblings who share a surname."""
    return default_rules([LINA, JADE])
