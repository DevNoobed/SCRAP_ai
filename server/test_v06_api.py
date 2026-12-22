import unittest
from unittest.mock import patch

import requests
from fastapi import HTTPException

import v06_api


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "models": [{
                "name": "qwen3:4b",
                "size": 2500000000,
                "modified_at": "2026-12-22T00:00:00Z",
                "digest": "example-digest",
                "details": {
                    "family": "qwen",
                    "families": ["qwen"],
                    "parameter_size": "4.0B",
                    "quantization_level": "Q4_K_M",
                },
            }]
        }


class ServerDiscoveryTests(unittest.TestCase):
    def test_capabilities_describe_desktop_owned_tools(self):
        result = v06_api.capabilities(None)
        self.assertEqual(result["server_version"], "0.6.0-dev")
        self.assertTrue(result["features"]["native_tool_call_passthrough"])
        self.assertFalse(result["features"]["server_side_project_tools"])
        self.assertEqual(result["tool_execution"], "desktop")

    @patch("v06_api.requests.get", return_value=FakeResponse())
    def test_model_details_return_ollama_metadata(self, mock_get):
        result = v06_api.model_details(None)
        self.assertEqual(result["models"][0]["name"], "qwen3:4b")
        self.assertEqual(result["models"][0]["parameter_size"], "4.0B")
        self.assertEqual(result["models"][0]["quantization_level"], "Q4_K_M")
        mock_get.assert_called_once()

    @patch("v06_api.requests.get", side_effect=requests.RequestException("offline"))
    def test_model_details_report_ollama_unavailable(self, mock_get):
        with self.assertRaises(HTTPException) as raised:
            v06_api.model_details(None)
        self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
