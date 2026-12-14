from __future__ import annotations

import unittest
from unittest.mock import patch

import arxiv_bot


PAPER = {
    "id": "2612.00001",
    "title": "Fault-tolerant magic state distillation",
    "link": "https://arxiv.org/abs/2612.00001",
    "authors": "Test Author",
    "announce_type": "new",
    "categories": ["quant-ph"],
    "primary": "quant-ph",
    "abstract": "We distill magic states.",
}
JP_TITLE = "誤り耐性マジック状態蒸留"
JP_ABSTRACT = "マジック状態を蒸留する。"


def posted_embed(cfg: dict, jp_title: str | None = JP_TITLE) -> dict:
    with patch.object(arxiv_bot, "http_post_json",
                      return_value=(204, "")) as post:
        ok = arxiv_bot.post_to_discord(
            "https://discord.invalid/webhook", PAPER, "ft",
            JP_ABSTRACT, jp_title, cfg)
    assert ok
    return post.call_args.args[1]["embeds"][0]


class EmbedLayoutTest(unittest.TestCase):
    def test_japanese_title_comes_before_english_title_by_default(self):
        embed = posted_embed({"target_language": "ja"})
        self.assertEqual(embed["title"], JP_TITLE)
        self.assertEqual(embed["url"], PAPER["link"])
        self.assertEqual(
            embed["description"],
            f"**原題:** {PAPER['title']}\n\n{JP_ABSTRACT}")

    def test_non_japanese_target_uses_generic_original_label(self):
        embed = posted_embed({"target_language": "de",
                              "original_title_label": "原題"})
        self.assertTrue(embed["description"].startswith(
            f"**Original title:** {PAPER['title']}"))

    def test_legacy_layout_keeps_english_title_first(self):
        embed = posted_embed({"target_language": "ja",
                              "translated_title_first": False})
        self.assertEqual(embed["title"], PAPER["title"])
        self.assertEqual(
            embed["description"], f"**邦題:** {JP_TITLE}\n\n{JP_ABSTRACT}")

    def test_missing_translated_title_falls_back_to_english(self):
        embed = posted_embed({"target_language": "ja"}, jp_title=None)
        self.assertEqual(embed["title"], PAPER["title"])
        self.assertEqual(embed["description"], JP_ABSTRACT)

    def test_hidden_translated_title_keeps_english_title(self):
        embed = posted_embed({"target_language": "ja",
                              "show_translated_title": False})
        self.assertEqual(embed["title"], PAPER["title"])
        self.assertEqual(embed["description"], JP_ABSTRACT)


if __name__ == "__main__":
    unittest.main()
