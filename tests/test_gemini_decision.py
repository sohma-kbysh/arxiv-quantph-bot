from unittest import TestCase
from unittest.mock import patch
import json

import arxiv_bot as bot


class GeminiDecisionTests(TestCase):
    def setUp(self):
        self.cfg = {"gemini_min_interval_sec": 0, "classify_max_genres": 2}
        self.genres = [
            {"id": "qec", "description": "Error-correcting code design"},
            {"id": "ft", "description": "Fault-tolerant logical gates"},
            {"id": "other", "description": "Other topics"},
        ]
        self.spec = {"provider": "gemini", "model": "gemini-decision-1"}
        for target, value in (
            ("_last_gemini_calls", {}), ("_gemini_dead_models", set()),
        ):
            self.enterContext(patch.object(bot, target, value))
        self.enterContext(patch.dict(bot.os.environ, {"GEMINI_API_KEY": "test-key"}))

    def test_batch_can_select_multiple_genres_and_keeps_incomplete_paper_unresolved(self):
        answers = {"p1_qec": {"noul": 0.91}, "p1_ft": {"noul": 0.82},
                   "p2_qec": {"noul": 0.1}}
        with patch.object(bot, "http_post_json",
                          return_value=(200, json.dumps({"answers": answers}).encode())) as post:
            result = bot.classify_llm_batch(["paper A", "paper B"], self.cfg, self.genres, self.spec)

        self.assertEqual(result, [["qec", "ft"], []])
        url, request = post.call_args.args
        self.assertTrue(url.endswith("/decisions"))
        self.assertEqual(set(request["questions"]), {"p1_qec", "p1_ft", "p2_qec", "p2_ft"})
        self.assertIn("paper 2 only", request["questions"]["p2_qec"]["instructions"])

    def test_external_skip_requires_a_complete_negative_result(self):
        rule = {"candidate_genres": ["qec"], "review_instructions": "External example"}
        answers = {"p1_qec": {"noul": 0.2}}
        with patch.object(bot, "http_post_json",
                          return_value=(200, json.dumps({"answers": answers}).encode())):
            result = bot.classify_external_llm_batch(
                ["outside the scope", "missing"], self.cfg, self.genres, "cs.IT", rule, self.spec)
        self.assertEqual(result, [["skip"], []])

    def test_quota_error_disables_model_and_leaves_paper_for_fallback(self):
        with patch.object(bot, "http_post_json", return_value=(429, b"")) as post:
            for _ in range(2):
                self.assertEqual(bot.classify_llm_batch(
                    ["a paper"], self.cfg, self.genres, self.spec), [[]])
        self.assertTrue(bot.classifier_dead(self.spec))
        post.assert_called_once()

    def test_minute_quota_retries_once_using_the_api_wait(self):
        answers = {"p1_qec": {"noul": 0.9}, "p1_ft": {"noul": 0.1}}
        with (patch.object(bot, "http_post_json", side_effect=[
                (429, b'{"error":{"message":"Input tokens per minute. Please retry in 11s."}}'),
                (200, json.dumps({"answers": answers}).encode()),
              ]) as post,
              patch.object(bot.time, "sleep") as sleep):
            self.assertEqual(bot.classify_llm_batch(
                ["a paper"], self.cfg, self.genres, self.spec), [["qec"]])
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(11)

    def test_external_order_uses_the_same_models_with_a_different_priority(self):
        cfg = {"gemini_model_primary": "flash-lite", "gemini_model_secondary": "flash",
               "llm_classification_fallbacks": [self.spec],
               "external_classifier_model_order": ["gemini-decision-1", "unknown"]}
        self.assertEqual([spec["model"] for spec in bot.classifier_model_specs(cfg)],
                         ["flash-lite", "flash", "gemini-decision-1"])
        self.assertEqual([spec["model"] for spec in bot.classifier_model_specs(cfg, external=True)],
                         ["gemini-decision-1", "flash-lite", "flash"])
