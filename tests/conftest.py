import pytest
from querymind.config import Settings


@pytest.fixture
def settings():
    return Settings(query_timeout=10)


class FakeModel:
    """Scripted transport replacement; never used for reported model metrics."""
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []

    def generate_sql(self, question, schema, previous_sql='', error=''):
        self.calls.append((question, schema, previous_sql, error))
        value = next(self.outputs)
        if isinstance(value, Exception):
            raise value
        return value

    def choose_facts(self, question, facts):
        return list(facts)[-2:]
