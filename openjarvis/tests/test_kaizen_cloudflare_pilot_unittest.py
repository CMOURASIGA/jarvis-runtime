import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from openjarvis.core import kaizen_cloudflare as cf


class CloudflarePilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"KAIZEN_LOCAL_PROFILE": "1", "KAIZEN_HABILIDADES_PILOTO": "1", "KAIZEN_CF_FREE_CONFIRMED": "1", "KAIZEN_CF_ACCOUNT_ID": "a" * 32, "KAIZEN_CF_TOKEN": "synthetic"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.data = patch.object(cf.budget, "get_data_dir", return_value=Path(self.temp.name))
        self.data.start()
        self.addCleanup(self.data.stop)
        self.attempts = patch.object(cf, "_attempts", 0)
        self.attempts.start()
        self.addCleanup(self.attempts.stop)
        self.neurons = patch.object(cf, "_neurons", 0.0)
        self.neurons.start()
        self.addCleanup(self.neurons.stop)

    def transport(self, content, requests):
        def handler(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={"success": True, "result": {"choices": [{"message": {"content": content}}], "usage": {"neurons": 2}}})
        return httpx.MockTransport(handler)

    def test_cloud_skill_applied_only_to_authorized_public_request(self):
        requests = []
        result = cf.ask("revisão semanal", consent=True, transport=self.transport("<think>hidden</think>Resposta", requests))
        self.assertEqual(result["content"], "Resposta")
        self.assertIn("Habilidade local: revisão semanal", requests[0]["messages"][0]["content"])
        self.assertNotIn("Christian", requests[0]["messages"][0]["content"])
        self.assertEqual(len(requests), 1)

    def test_hidden_only_fails_without_retry_but_counts_usage(self):
        requests = []
        with self.assertRaisesRegex(cf.CloudflareError, "não retornou texto final"):
            cf.ask("olá", consent=True, transport=self.transport("<think>hidden</think>", requests))
        self.assertEqual(len(requests), 1)
        self.assertEqual(cf.status()["session_neurons_reported"], 2)

    def test_disabled_pilot_never_adds_skill(self):
        requests = []
        with patch.dict(os.environ, {"KAIZEN_HABILIDADES_PILOTO": "0"}):
            cf.ask("revisão semanal", consent=True, transport=self.transport("Resposta", requests))
        self.assertNotIn("Habilidade local: revisão semanal", requests[0]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
