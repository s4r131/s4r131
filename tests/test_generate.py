"""Focused checks for the profile generator: input validation, streak maths, and well-formed output."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import fetch_stats
import generate

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "profile.toml"
STATS = ROOT / "data" / "github.json"


class GenerateTests(unittest.TestCase):
    def _variant(self, *pairs: str) -> Path:
        """A copy of the real config with each (old, new) pair of strings replaced once."""
        text = CONFIG.read_text(encoding="utf-8")
        for old, new in zip(pairs[::2], pairs[1::2], strict=True):
            self.assertIn(old, text)
            text = text.replace(old, new, 1)
        path = ROOT / "_test_variant.toml"  # beside the real config so the avatar and icon paths resolve
        path.write_text(text, encoding="utf-8")
        self.addCleanup(path.unlink)
        return path

    def _stats(self, changes: dict[str, object]) -> Path:
        merged = json.loads(STATS.read_text(encoding="utf-8")) | changes
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            json.dump(merged, handle)
        self.addCleanup(Path(handle.name).unlink)
        return Path(handle.name)

    def test_builds_valid_svg_and_readme(self) -> None:
        with tempfile.TemporaryDirectory() as out:
            generate.build(CONFIG, STATS, Path(out))
            root = ET.parse(Path(out) / "assets" / "profile.svg").getroot()
            self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
            readme = (Path(out) / "README.md").read_text(encoding="utf-8")
            self.assertIn("assets/profile.svg", readme)
            self.assertIn('href="https://github.com/', readme)

    def test_rejects_unknown_key(self) -> None:
        with self.assertRaisesRegex(generate.ConfigError, "unknown keys \\['colour'\\]"):
            generate.load_profile(self._variant('icon = "python"', 'icon = "python"\ncolour = "red"'))

    def test_rejects_unsupported_name_character(self) -> None:
        with self.assertRaisesRegex(generate.ConfigError, "unsupported characters"):
            generate.load_profile(self._variant('name = "s4r131"', 'name = "s4r!31"'))

    def test_rejects_alias_of_other_length(self) -> None:
        with self.assertRaisesRegex(generate.ConfigError, "same length"):
            generate.load_profile(self._variant('alias = "STEVEN"', 'alias = "STEVE"'))

    def test_rejects_unsafe_icon(self) -> None:
        bad = ROOT / "src" / "icons" / "test-bad.svg"
        bad.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><script>x()</script></svg>')
        self.addCleanup(bad.unlink)
        with self.assertRaisesRegex(generate.ConfigError, "script"):
            generate.load_profile(self._variant('icon = "python"', 'icon = "test-bad"'))

    def test_rejects_non_https_link(self) -> None:
        with self.assertRaisesRegex(generate.ConfigError, "https://"):
            generate.load_profile(self._variant('url = "https://softdyne.net"', 'url = "javascript:alert(1)"'))

    def test_rejects_bad_stats(self) -> None:
        cases: tuple[dict[str, object], ...] = (
            {"counts": [1, -2]},
            {"calendar_start": "yesterday"},
            {"languages": {}},
            {"extra": 1},
        )
        for changes in cases:
            with self.subTest(changes=changes), self.assertRaises(generate.ConfigError):
                generate.load_stats(self._stats(changes))

    def test_streaks(self) -> None:
        start = date(2026, 1, 1)
        current, longest = generate.streaks(start, [1, 1, 1, 0, 2, 2, 0])  # today empty: streak still alive
        self.assertEqual((current, longest), (generate.Run(2, date(2026, 1, 6)), generate.Run(3, date(2026, 1, 3))))
        self.assertEqual(generate.streaks(start, [1, 0, 0]), (None, generate.Run(1, start)))
        self.assertEqual(generate.streaks(start, [0, 0]), (None, None))

    def test_waffle_shares_sum_to_100(self) -> None:
        for sizes in ([1], [1, 1, 1], [239179, 152842, 116924, 15113, 8361], [999, 1, 0]):
            shares = generate._shares(sizes)
            self.assertEqual(sum(shares), 100, sizes)
            self.assertTrue(all(s >= 0 for s in shares), sizes)

    def test_api_response_round_trips_into_stats(self) -> None:
        payload = {
            "data": {
                "user": {
                    "contributionsCollection": {
                        "totalCommitContributions": 5,
                        "totalPullRequestContributions": 1,
                        "totalIssueContributions": 0,
                        "contributionCalendar": {
                            "weeks": [
                                {"contributionDays": [{"date": "2026-12-14", "contributionCount": 3}]},
                                {"contributionDays": [{"date": "2026-12-15", "contributionCount": 0}]},
                            ]
                        },
                    },
                    "repositories": {
                        "totalCount": 2,
                        "nodes": [
                            {"stargazerCount": 1, "languages": {"edges": [{"size": 10, "node": {"name": "Python"}}]}},
                            {"stargazerCount": 2, "languages": {"edges": [{"size": 5, "node": {"name": "Python"}}]}},
                        ],
                    },
                }
            }
        }
        stats = generate.load_stats(self._stats(fetch_stats.parse(payload)))
        self.assertEqual((stats.start, stats.counts, stats.stars), (date(2026, 12, 14), (3, 0), 3))
        self.assertEqual(stats.languages, (("Python", 15),))
        with self.assertRaisesRegex(ValueError, "errors"):
            fetch_stats.parse({"errors": [{"message": "bad credentials"}]})
        with self.assertRaisesRegex(ValueError, "expected shape"):
            fetch_stats.parse({"data": {"user": None}})

    def test_longest_name_fits(self) -> None:
        markup, _ = generate._hero(
            generate.load_profile(self._variant('"s4r131"', '"SOFTDYNE LABS"', '"STEVEN"', '"STEVEN MELGAR"')).hero, 32
        )
        ET.fromstring(f'<svg xmlns="http://www.w3.org/2000/svg">{markup}</svg>')

    def test_font_glyphs_fit_five_by_seven(self) -> None:
        for ch, rows in generate.FONT.items():
            self.assertEqual(len(rows), 7, ch)
            self.assertTrue(all(0 <= r < 32 for r in rows), ch)


if __name__ == "__main__":
    unittest.main()
