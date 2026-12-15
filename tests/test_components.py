# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
from unittest.mock import patch

from paperrader import components


class TestComponents(unittest.TestCase):
    def test_registry_contains_pdf(self):
        self.assertIn("pdf", components.COMPONENTS)
        self.assertEqual(components.COMPONENTS["pdf"]["module"], "pypdf")

    def test_status_shape(self):
        items = components.status()
        ids = {item["id"] for item in items}
        self.assertIn("pdf", ids)
        item = next(item for item in items if item["id"] == "pdf")
        for key in ("title", "description", "installed", "version", "installable"):
            self.assertIn(key, item)

    def test_unknown_component_rejected(self):
        with self.assertRaises(ValueError):
            components.install("not-a-component")
        with self.assertRaises(ValueError):
            components.uninstall("not-a-component")

    def test_install_and_uninstall_delegate_to_pip(self):
        with patch.object(components, "_pip") as pip, patch.object(components, "status") as status:
            status.return_value = [{
                "id": "pdf", "title": "PDF full-text extraction",
                "description": "desc", "installed": True, "version": "7.4.0", "installable": True,
            }]
            item = components.install("pdf")
            self.assertEqual(item["installed"], True)
            pip.assert_called_once_with(["install", "pypdf>=5"])
            components.uninstall("pdf")
            pip.assert_called_with(["uninstall", "-y", "pypdf"])


if __name__ == "__main__":
    unittest.main()
