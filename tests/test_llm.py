import json

import httpx
import pytest
from langchain_ollama import ChatOllama

from querymind.config import Settings
from querymind.llm import ModelOutputError, OllamaModel, check_ollama


def test_real_adapter_with_mock_ollama_transport():
    """Verify actual ChatOllama JSON-schema parsing, without claiming model quality."""
    requests = []
    def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        output = {'sql': 'SELECT 1 AS answer'} if 'sql' in payload['format']['properties'] else {'fact_ids':['rows']}
        return httpx.Response(200, json={'model':'qwen2.5:3b', 'done':True,
            'message': {'role':'assistant', 'content':json.dumps(output)}})
    adapter = OllamaModel(Settings())
    adapter.model = ChatOllama(model='qwen2.5:3b', temperature=0,
                              client_kwargs={'transport':httpx.MockTransport(respond)})
    assert adapter.generate_sql('one', 'no tables') == 'SELECT 1 AS answer'
    assert adapter.choose_facts('test', {'rows':'One row.'}) == ['rows']
    assert requests[0]['format']['type'] == 'object'


def test_malformed_model_json():
    adapter = OllamaModel(Settings())
    adapter.model = ChatOllama(model='qwen2.5:3b', client_kwargs={
        'transport':httpx.MockTransport(lambda req: httpx.Response(200, json={
            'model':'qwen2.5:3b', 'done':True,
            'message': {'role':'assistant', 'content':'not JSON'}}))})
    with pytest.raises(ModelOutputError):
        adapter.generate_sql('one','no tables')
