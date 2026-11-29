from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from conftest import FakeModel
from querymind.config import ROOT
from querymind.llm import ModelUnavailable


def test_ui_example_reset_and_analysis():
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30).run()
    assert not app.exception
    assert app.title[0].value == 'QueryMind'
    app.sidebar.selectbox[0].select('Which countries have the highest total sales?').run()
    app.sidebar.button[0].click().run()
    assert 'countries' in app.text_area[0].value
    with patch('querymind.llm.check_ollama', return_value={}), patch(
        'querymind.llm.OllamaModel', return_value=FakeModel([
            'SELECT BillingCountry, SUM(Total) AS revenue FROM Invoice '
            'GROUP BY BillingCountry ORDER BY revenue DESC'])):
        next(b for b in app.button if b.label == 'Run Analysis').click().run()
    assert not app.exception
    assert len(app.metric) == 4
    assert app.session_state.analysis['status'] == 'success'
    assert len(app.dataframe) >= 1
    app.sidebar.button[1].click().run()
    assert app.text_area[0].value == ''
    assert len(app.metric) == 0


def test_ui_missing_ollama():
    app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30).run()
    app.text_area[0].set_value('How many tracks?').run()
    with patch('querymind.llm.check_ollama', side_effect=ModelUnavailable('Start Ollama')):
        next(b for b in app.button if b.label == 'Run Analysis').click().run()
    assert not app.exception
    assert app.error[0].value == 'Start Ollama'
