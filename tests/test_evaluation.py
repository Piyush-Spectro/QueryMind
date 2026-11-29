import pytest
from evaluation.compare import results_equal
from evaluation.run import load_benchmark, summarize, validate_references
from querymind.database import QueryResult


def result(rows, columns=None, truncated=False):
    return QueryResult(columns or ['x'], rows, truncated, 0)


def test_comparison():
    assert results_equal(result([(1.0,), (None,)]), result([(None,), (1.000001,)]), False)
    assert not results_equal(result([(1,), (None,)]), result([(None,), (1,)]), True)
    assert not results_equal(result([(1,), (1,)]), result([(1,), (2,)]), False)
    assert not results_equal(result([(1,)], truncated=True), result([(1,)]), True)
    assert not results_equal(result([('1',)]), result([(1,)]), True)
    assert results_equal(result([], ['alias']), result([], ['name']), False)
    assert not results_equal(result([], ['a','b']), result([], ['name']), False)


def test_matching_with_ambiguous_tolerance():
    assert results_equal(result([(1.05,), (1.0,)]), result([(1.0,), (1.1,)]),
                         False, rtol=0, atol=0.06)


def test_all_references_execute(settings):
    benchmark = load_benchmark()
    assert len(benchmark['questions']) == 30
    references = validate_references(settings, benchmark)
    assert references['q04'].rows == [(3503,)]
    assert len(references['q24'].rows) == 5
    assert references['q24'].rows[0][2] is None


def test_metric_denominators():
    records = []
    for config in ('baseline', 'querymind'):
        for success, initial_error in [(True, False), (config == 'querymind', True)]:
            records.append(dict(configuration=config, difficulty='easy', execution_success=success,
                accurate=success, first_accurate=not initial_error, initial_sql_error=initial_error,
                retries=int(initial_error and config == 'querymind'), latency_seconds=2.0,
                rejected=initial_error))
    overall = {r['configuration']: r for r in summarize(records) if r['difficulty'] == 'all'}
    assert overall['baseline']['execution_accuracy'] == 0.5
    assert overall['querymind']['error_correction_success_rate'] == 1
    assert overall['querymind']['first_attempt_accuracy'] == 0.5
    assert overall['baseline']['error_correction_success_rate'] is None
