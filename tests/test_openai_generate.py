"""OpenAI-compatible Generate node: request shape, reasoning split, workflow wiring."""

import base64
import http.server
import importlib.util
import json
import os
import sys
import threading
import unittest
from pathlib import Path

import numpy as np

PACKAGE = Path(__file__).resolve().parents[1]
NAME = "h3_prompt_composer_openai_tests"
spec = importlib.util.spec_from_file_location(
    NAME + ".openai_generate", PACKAGE / "openai_generate.py"
)
og = importlib.util.module_from_spec(spec)
spec.loader.exec_module(og)


class _Handler(http.server.BaseHTTPRequestHandler):
    reply = {}
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append((self.path, dict(self.headers), body))
        data = json.dumps(type(self).reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class OpenAIGenerate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        _Handler.seen.clear()

    def run_node(self, reply, **kw):
        _Handler.reply = reply
        args = dict(
            system=["SYS"],
            prompt=["PROMPT"],
            base_url=[self.base],
            model=["m"],
            api_key_env=[""],
            max_tokens=[100],
            temperature=[0.4],
            seed=[7],
            timeout_seconds=[30],
        )
        args.update(kw)
        return og.H3DirectorOpenAIGenerate().generate(**args)

    def test_list_of_mixed_size_images_becomes_one_vision_request(self):
        imgs = [
            np.zeros((1, 64, 32, 3), np.float32),
            np.ones((1, 16, 48, 3), np.float32),
        ]
        out = self.run_node(
            {"choices": [{"message": {"content": '{"ok": 1}'}}]}, images=imgs
        )
        self.assertEqual(out[0], '{"ok": 1}')
        self.assertEqual(len(_Handler.seen), 1)
        path, headers, body = _Handler.seen[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(body["model"], "m")
        self.assertEqual(body["seed"], 7)
        self.assertEqual(body["messages"][0], {"role": "system", "content": "SYS"})
        parts = body["messages"][1]["content"]
        self.assertEqual(parts[0], {"type": "text", "text": "PROMPT"})
        urls = [p["image_url"]["url"] for p in parts[1:]]
        self.assertEqual(len(urls), 2)
        self.assertTrue(all(u.startswith("data:image/jpeg;base64,") for u in urls))
        base64.b64decode(urls[0].split(",", 1)[1])

    def test_multi_frame_picture_is_rejected_before_any_request(self):
        imgs = [
            np.zeros((2, 32, 32, 3), np.float32),
            np.ones((1, 32, 32, 3), np.float32),
        ]
        with self.assertRaisesRegex(ValueError, r"image #1 is a batch of 2 frames"):
            self.run_node({"choices": [{"message": {"content": "x"}}]}, images=imgs)
        self.assertEqual(_Handler.seen, [])

    def test_unbatched_hwc_image_is_one_frame(self):
        self.run_node(
            {"choices": [{"message": {"content": "x"}}]},
            images=[np.zeros((8, 8, 3), np.float32)],
        )
        self.assertEqual(len(_Handler.seen[0][2]["messages"][1]["content"]), 2)

    def test_text_only_and_extra_body_and_seed_omitted(self):
        self.run_node(
            {"choices": [{"message": {"content": "x"}}]},
            seed=[-1],
            extra_body=[
                '{"top_p": 0.9, "chat_template_kwargs": {"enable_thinking": false}}'
            ],
        )
        body = _Handler.seen[0][2]
        self.assertEqual(body["messages"][1]["content"], "PROMPT")
        self.assertNotIn("seed", body)
        self.assertEqual(body["top_p"], 0.9)
        self.assertFalse(body["chat_template_kwargs"]["enable_thinking"])

    def test_api_key_comes_from_named_env_var(self):
        os.environ["H3_TEST_KEY"] = "sk-test"
        try:
            self.run_node(
                {"choices": [{"message": {"content": "x"}}]},
                api_key_env=["H3_TEST_KEY"],
            )
        finally:
            del os.environ["H3_TEST_KEY"]
        self.assertEqual(_Handler.seen[0][1]["Authorization"], "Bearer sk-test")
        with self.assertRaises(ValueError):
            self.run_node({}, api_key_env=["H3_TEST_KEY_MISSING"])

    def test_reasoning_conventions(self):
        for msg, want in [
            (
                {"content": "A", "reasoning_content": "R"},
                ("A", "R"),
            ),  # LM Studio / DeepSeek
            ({"content": "A", "reasoning": "R"}, ("A", "R")),  # OpenRouter
            ({"content": "<think>R</think>\nA"}, ("A", "R")),  # inline tags
            ({"content": "R</think>A"}, ("A", "R")),  # template-opened think
            ({"content": "A"}, ("A", "")),
        ]:
            self.assertEqual(og.split_thinking(msg), want, msg)

    def test_empty_answer_and_bad_json_are_errors(self):
        with self.assertRaises(RuntimeError):
            self.run_node(
                {
                    "choices": [
                        {
                            "message": {"content": "", "reasoning_content": "long"},
                            "finish_reason": "length",
                        }
                    ]
                }
            )
        with self.assertRaises(ValueError):
            self.run_node({}, extra_body=["{nope"])

    def test_truncated_inline_reasoning_cannot_be_materialized(self):
        message = {"content": '<think>Draft {"subjects": []}'}
        with self.assertRaisesRegex(RuntimeError, "Empty response"):
            self.run_node({"choices": [{"message": message, "finish_reason": "length"}]})

    def test_url_normalization(self):
        self.assertEqual(
            og.chat_url("http://h:1234/v1/"), "http://h:1234/v1/chat/completions"
        )
        self.assertEqual(
            og.chat_url("http://h/v1/chat/completions"), "http://h/v1/chat/completions"
        )

    def test_openai_example_wiring(self):
        doc = json.loads(
            (
                PACKAGE / "examples" / "H3-Director-Portable-OBVPM-OpenAI.json"
            ).read_text()
        )
        core = doc["definitions"]["subgraphs"][0]
        nodes = {n["id"]: n for n in core["nodes"]}
        self.assertFalse(any("LlamaCpp" in n["type"] for n in nodes.values()))
        gens = [n for n in core["nodes"] if n["type"] == "H3DirectorOpenAIGenerate"]
        self.assertEqual(len(gens), 2)
        links = {l["id"]: l for l in core["links"]}

        def src(n, name):
            link = next(i["link"] for i in n["inputs"] if i["name"] == name)
            return None if link is None else links[link]["origin_id"]

        self.assertEqual(nodes[src(gens[0], "system")]["type"], "H3DirectorVRAMHandoff")
        self.assertEqual(src(gens[0], "images"), -10)
        self.assertEqual(
            nodes[src(gens[1], "system")]["type"], "H3DirectorAnalysisCompose"
        )
        self.assertIsNone(src(gens[1], "images"))
        for g in gens:
            self.assertEqual(g["widgets_values_named"]["api_key_env"], "")
            self.assertEqual(
                g["widgets_values_named"]["control_after_generate"], "fixed"
            )
            self.assertEqual(len(g["widgets_values"]), len(g["widgets_values_named"]))
        handoff = next(n for n in core["nodes"] if n["type"] == "H3DirectorVRAMHandoff")
        self.assertIs(handoff["widgets_values_named"]["enabled"], False)


if __name__ == "__main__":
    unittest.main()
