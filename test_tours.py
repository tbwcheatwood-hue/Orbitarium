"""Wire-level tests using only a small loopback HTTP fixture."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
import unittest
from unittest.mock import patch

import tours


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, result):
        data = json.dumps(result, ensure_ascii=False).encode("utf8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get("Authorization"), None))
        mode = self.server.mode
        if mode == "redirect":
            self.send_response(302)
            self.send_header("Location", "/must-not-follow")
            self.end_headers()
        elif mode == "unauthorized":
            self.send_error(401)
        elif mode == "big":
            self.send_response(200)
            self.send_header("Content-Length", "5000000")
            self.end_headers()
        elif mode == "invalid":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<html>Not the model server</html>")
        elif self.path == "/api/tags":
            self.send_json({"models": [
                {"name": "local:4b"}, {"model": "ram:7b"},
                {"model": "qwen:cloud"}, {"name": "alias", "remote_host": "example.invalid"},
            ]})
        elif self.path == "/v1/models":
            self.send_json({"data": [{"id": "local/space-4b"}, {"id": "local/space-4b"}, 7]})
        else:
            self.send_error(404)

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers.get("Authorization"), request))
        answer = "<think>Not part of the answer.</think> Saturn has rings. [S1]"
        if self.path == "/api/chat":
            self.send_json({"message": {"content": answer}})
        elif self.path == "/v1/chat/completions":
            self.send_json({"choices": [{"message": {"content": answer}}]})
        else:
            self.send_error(404)


class TourTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        self.server.requests = []
        self.server.mode = "normal"
        self.runner = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        self.runner.start()
        api = {name: (self.server.server_port, get, post) for name, (_, get, post) in tours._API.items()}
        self.override = patch.object(tours, "_API", api)
        self.override.start()

    def tearDown(self):
        self.override.stop()
        self.server.shutdown()
        self.runner.join(1)
        self.server.server_close()

    def test_list_models_both_formats_and_ignore_proxy_env(self):
        with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1", "NO_PROXY": ""}):
            self.assertEqual(tours.list_models("LM Studio", token="runtime-key"), ["local/space-4b"])
            self.assertEqual(tours.list_models(" Ollama "), ["local:4b", "ram:7b"])
        self.assertEqual(self.server.requests[0][:2], ("/v1/models", "Bearer runtime-key"))

    def test_grounding_and_decoding_both_chat_formats(self):
        object_record = {
            "name": "Saturn", "summary": "Ringed planet", "facts": {"Overview": "Radiant ring system"},
            "sources": [{"name": "NASA", "url": "https://science.nasa.gov/saturn/"}, "ftp://example.invalid"],
        }
        for provider in tours.PROVIDERS:
            with self.subTest(provider=provider):
                answer = tours.guide(provider, "local:4b", object_record, "Why are the rings so bright?")
                self.assertEqual(answer, "Saturn has rings. [S1]")
                path, auth, body = self.server.requests[-1]
                self.assertEqual(path, tours._API[provider][2])
                self.assertIsNone(auth)
                self.assertEqual(body["model"], "local:4b")
                self.assertFalse(body["stream"])
                context = json.loads(body["messages"][1]["content"])
                self.assertIn("bright", context["learner_question"])
                self.assertEqual(context["catalog_record"]["sources"], [
                    {"id": "S1", "label": "NASA", "url": "https://science.nasa.gov/saturn/"}
                ])

    def test_fail_closed_without_network_on_invalid_input(self):
        for provider, model, token in (("remote", "local", ""), ("Ollama", "qwen:cloud", ""), ("LM Studio", "id", "x\r\ny")):
            with self.subTest(provider=provider, model=model), self.assertRaises(tours.TourError):
                tours.guide(provider, model, {"name": "Sun"}, token=token)
        self.assertFalse(self.server.requests)

    def test_custom_lmstudio_port_and_validation(self):
        self.assertEqual(tours.list_models("LM Studio", port=self.server.server_port),
                         ["local/space-4b"])
        for port in (0, 65536, "nope"):
            with self.subTest(port=port), self.assertRaisesRegex(tours.TourError, "port"):
                tours.list_models("LM Studio", port=port)

    def test_runtime_errors_never_follow_redirect(self):
        for mode, msg in (("redirect", "redirect"), ("unauthorized", "token"), ("big", "too large"), ("invalid", "invalid JSON")):
            self.server.mode = mode
            with self.subTest(mode=mode), self.assertRaisesRegex(tours.TourError, msg):
                tours.list_models("Ollama")
        self.assertEqual([row[0] for row in self.server.requests], ["/api/tags"] * 4)


if __name__ == "__main__":
    unittest.main()
