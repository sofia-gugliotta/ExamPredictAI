import unittest
from exampredict.config import DEFAULT_MODEL, configured_model, request_options
from exampredict.llm import LLMService
from test_core import FakeClient, mock_exam, paper

class ConfigTests(unittest.TestCase):
    def test_active_default(self):
        self.assertEqual(DEFAULT_MODEL,'gpt-5.4-mini')
        self.assertEqual(configured_model(),DEFAULT_MODEL)
        self.assertEqual(configured_model(' '),DEFAULT_MODEL)
    def test_retired_env_migration(self):
        self.assertEqual(configured_model('gpt-4.1-mini'),DEFAULT_MODEL)
        self.assertEqual(configured_model('gpt-5-mini'),DEFAULT_MODEL)
    def test_custom_model_preserved(self):
        self.assertEqual(configured_model(' custom-model '),'custom-model')
        self.assertEqual(request_options('custom-model'),{})
    def test_new_model_request_contract(self):
        client=FakeClient(mock_exam())
        LLMService('fake',DEFAULT_MODEL,client).generate([paper()],{'theory':1},['Revolutions'],'medium',90,'English','History')
        call=client.calls[0]
        self.assertEqual(call['model'],DEFAULT_MODEL)
        self.assertEqual(call['reasoning'],{'effort':'none'})
        self.assertFalse(call['store'])
        self.assertEqual(call['max_output_tokens'],16000)
