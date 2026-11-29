import pandas as pd
import pytest
from querymind.database import QueryResult
from querymind.insights import generate_insights
from querymind.visualization import create_chart, select_visualization


@pytest.mark.parametrize('data,kind', [
    ({'count':[3]},'kpi'), ({'country':['A','B'],'sales':[10,20]},'bar'),
    ({'month':['2010-01','2010-02'],'sales':[10,20]},'line'),
    ({'year':[2010,2011],'sales':[10,20]},'line'),
    ({'duration':[3,4,5]},'histogram'), ({'a':[]},'table'),
    ({'name':['a','a'],'value':[1,2]},'table'),
    ({'x':[None]},'table'),
])
def test_chart_selection(data, kind):
    frame = pd.DataFrame(data)
    config = select_visualization(frame)
    assert config['kind'] == kind
    if kind in ['bar','line','histogram']:
        assert create_chart(frame, config) is not None


def test_ungrounded_model_claims_cannot_be_rendered():
    class Hostile:
        def choose_facts(self, question, facts):
            return ['Revenue increased 9000%', 'not_a_fact']
    result = QueryResult(['revenue'], [(12.5,)], True, 0)
    statements, mode = generate_insights('test', result, Hostile())
    assert '9000' not in str(statements)
    assert '12.5' in str(statements) and 'truncated' in statements[0]
    assert mode.startswith('Computed summary')


def test_empty_result():
    statements, mode = generate_insights('test', QueryResult(['x'], [], False, 0), None)
    assert statements == ['The query returned no rows.']
