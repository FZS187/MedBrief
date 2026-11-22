import json
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import grpc
from requests import Response, exceptions

from grpc_api.medbrief_pb2 import AnalyzeDocumentRequest
from grpc_api.server import MedBriefService
from scraping.research import config


class DocumentAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-test-key"}, clear=True))
        self.enterContext(patch.object(config, "ENV_PATH", Path(os.devnull)))
        self.send = self.enterContext(patch("requests.sessions.Session.send"))
        self.context = Mock()
        self.context.time_remaining.return_value = 12.5
        self.context.abort.side_effect = grpc.RpcError
        self.service = MedBriefService()
        self.request = AnalyzeDocumentRequest(
            document_text="  Glucose 8.1  ", document_type="Laboratory report",
        )

    def respond(self, status_code, body):
        response = Response()
        response.status_code = status_code
        response._content = json.dumps(body).encode()
        self.send.return_value = response

    def test_gemini_response_is_returned_through_grpc(self):
        self.respond(200, {"status": "completed", "steps": [
            {"type": "user_input", "content": [{"type": "text", "text": "Glucose 8.1"}]},
            {"type": "model_output", "content": [{"type": "text", "text": json.dumps({
                "document_type": "Laboratory report", "summary": "Glucose was measured.",
                "missing_fields": ["Glucose unit"],
            })}]},
        ]})

        result = self.service.AnalyzeDocument(self.request, self.context)

        self.assertEqual(result.document_type, "Laboratory report")
        self.assertEqual(result.summary, "Glucose was measured.")
        self.assertEqual(list(result.missing_fields), ["Glucose unit"])
        sent_request = self.send.call_args.args[0]
        self.assertEqual(sent_request.url, "https://generativelanguage.googleapis.com/v1/interactions")
        self.assertEqual(sent_request.headers["x-goog-api-key"], "synthetic-test-key")
        self.assertEqual(self.send.call_args.kwargs["timeout"], 12.5)
        payload = json.loads(sent_request.body)
        self.assertEqual(payload["model"], "gemini-3.5-flash-lite")
        self.assertFalse(payload["store"])
        self.assertIn("respond in English", payload["system_instruction"])
        self.assertEqual(json.loads(payload["input"]), {
            "document_type": "Laboratory report", "document_text": "Glucose 8.1",
        })
        self.assertEqual(payload["response_format"]["mime_type"], "application/json")

    def test_missing_key_is_reported_before_sending_a_request(self):
        del os.environ["GEMINI_API_KEY"]

        self.assert_aborts(grpc.StatusCode.FAILED_PRECONDITION)
        self.assertIn("GEMINI_API_KEY", self.context.abort.call_args.args[1])
        self.send.assert_not_called()

    def test_provider_http_errors_map_to_grpc_statuses(self):
        for http_status, grpc_status in (
            (400, grpc.StatusCode.FAILED_PRECONDITION),
            (403, grpc.StatusCode.FAILED_PRECONDITION),
            (404, grpc.StatusCode.FAILED_PRECONDITION),
            (429, grpc.StatusCode.RESOURCE_EXHAUSTED),
            (503, grpc.StatusCode.UNAVAILABLE),
            (504, grpc.StatusCode.DEADLINE_EXCEEDED),
        ):
            with self.subTest(http_status=http_status):
                self.respond(http_status, {})
                self.assert_aborts(grpc_status)

    def test_transport_failures_map_to_grpc_statuses(self):
        for error, code in (
            (exceptions.ConnectTimeout, grpc.StatusCode.DEADLINE_EXCEEDED),
            (exceptions.ConnectionError, grpc.StatusCode.UNAVAILABLE),
        ):
            with self.subTest(error=error):
                self.send.side_effect = error
                self.assert_aborts(code)

    def test_incomplete_or_invalid_model_output_is_rejected(self):
        for status, output in (
            ("incomplete", ""),
            ("completed", "invalid JSON"),
            ("completed", '{"document_type":"Referral","summary":"Summary","missing_fields":[]}'),
            ("completed", '{"document_type":"Laboratory report","summary":" ","missing_fields":[]}'),
        ):
            with self.subTest(status=status, output=output):
                self.respond(200, {"status": status, "steps": [
                    {"type": "model_output", "content": [{"type": "text", "text": output}]},
                ]})
                self.assert_aborts(grpc.StatusCode.INTERNAL)

    def assert_aborts(self, code):
        with self.assertRaises(grpc.RpcError):
            self.service.AnalyzeDocument(self.request, self.context)
        self.assertEqual(self.context.abort.call_args.args[0], code)
