from conftest import FakeModel
from querymind.agent import QueryMind
from querymind.llm import ModelOutputError, ModelUnavailable


def test_success(settings):
    model = FakeModel(['SELECT COUNT(*) AS tracks FROM Track'])
    state = QueryMind(settings, model).run('How many tracks?')
    assert state['status'] == 'success'
    assert state['result'].rows == [(3503,)]
    assert state['visualization']['kind'] == 'kpi'
    assert state['retry_count'] == 0 and state['validated']
    assert '3503' in ' '.join(state['insights'])


def test_validation_and_database_correction(settings):
    model = FakeModel(['DELETE FROM Artist', 'SELECT missing FROM Artist',
                       'SELECT Name FROM Artist ORDER BY ArtistId LIMIT 5'])
    state = QueryMind(settings, model).run('List five artists')
    assert state['status'] == 'success' and state['retry_count'] == 2
    assert [a['phase'] for a in state['attempts']] == ['validation', 'execution', 'executed']
    assert model.calls[1][2] == 'DELETE FROM Artist'
    assert 'missing' in model.calls[2][3]
    assert all('ArtistId' in call[1] for call in model.calls)


def test_retry_limit(settings):
    model = FakeModel(['SELECT bad FROM Artist'] * 4)
    state = QueryMind(settings, model).run('test')
    assert state['status'] == 'error' and state['retry_count'] == 2
    assert len(model.calls) == 3


def test_baseline_no_correction(settings):
    settings.max_retries = 0
    state = QueryMind(settings, FakeModel(['DROP TABLE Artist'])).run('test')
    assert state['status'] == 'error' and len(state['attempts']) == 1


def test_malformed_output_corrected(settings):
    state = QueryMind(settings, FakeModel([ModelOutputError('Malformed JSON'), 'SELECT 1 AS answer'])).run('one')
    assert state['status'] == 'success' and state['retry_count'] == 1


def test_unavailable_model_stops_without_retries(settings):
    state = QueryMind(settings, FakeModel([ModelUnavailable('offline')])).run('test')
    assert state['status'] == 'error' and state['retry_count'] == 0


def test_wrong_but_valid_sql_not_repaired(settings):
    state = QueryMind(settings, FakeModel(['SELECT 0 AS tracks'])).run('How many tracks?')
    assert state['status'] == 'success' and state['retry_count'] == 0


def test_missing_database(settings, tmp_path):
    settings.db_path = tmp_path / 'absent.sqlite'
    state = QueryMind(settings, FakeModel([])).run('test')
    assert state['status'] == 'error' and len(state['attempts']) == 0
