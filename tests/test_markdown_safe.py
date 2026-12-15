# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from paperrader.domain.markdown_safe import safe_url
from paperrader.domain.models import Paper
from paperrader.export.report import render_markdown


class TestSafeMarkdown(unittest.TestCase):
    def test_http_links_escape_delimiters_and_reject_scripts(self):
        self.assertEqual(safe_url("https://example.org/a(b).pdf"), "https://example.org/a%28b%29.pdf")
        self.assertIsNone(safe_url("javascript:alert(1)"))
        self.assertIsNone(safe_url("https://user:pass@example.org/x"))

    def test_report_escapes_untrusted_metadata(self):
        paper = Paper(source="x", title="<img src=x onerror=alert(1)>", abstract="<script>bad</script>",
                      url_landing="javascript:alert(1)")
        report = render_markdown([paper], "<script>test</script>", 2026)
        self.assertNotIn("<script>", report)
        self.assertIn(r"\<img", report)
        self.assertNotIn("\n### 1. <img", report)
        self.assertNotIn("](javascript:", report)
