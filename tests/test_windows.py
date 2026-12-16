import sys
import unittest
from unittest.mock import patch

from PIL import Image

from deskpilot.models import Action

if sys.platform == "win32":
    from deskpilot import windows


@unittest.skipUnless(sys.platform == "win32", "Uses the Windows desktop driver")
class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.target = windows.Target(100, 44, "Notes")
        self.image = Image.new("RGB", (120, 80), "white")

    @patch("deskpilot.windows.ImageGrab.grab")
    def test_primary_is_independent_of_foreground(self, grab):
        grab.return_value = self.image
        snapshot = windows.capture_primary()
        grab.assert_called_once_with()
        self.assertEqual(snapshot.bounds, (0, 0, 120, 80))
        self.assertFalse(snapshot.executable)
        with self.assertRaisesRegex(RuntimeError, "只用于问答"):
            windows.execute(snapshot, Action("click", 500, 500))

    @patch("deskpilot.windows.window_identity", return_value=44)
    @patch("deskpilot.windows.foreground_handle", return_value=300)
    @patch("deskpilot.windows.ImageGrab.grab")
    def test_when_activation_fails_only_the_selected_window_is_captured(self, grab, _foreground, _identity):
        grab.return_value = self.image
        snapshot = windows.capture_window(self.target)
        grab.assert_called_once_with(window=100, all_screens=True)
        self.assertEqual(snapshot.handle, 100)
        self.assertFalse(snapshot.executable)

    @patch("deskpilot.windows.window_identity", return_value=45)
    @patch("deskpilot.windows.ImageGrab.grab")
    def test_closed_or_reused_window_handle_never_captures_other_content(self, grab, _identity):
        with self.assertRaisesRegex(RuntimeError, "已经关闭"):
            windows.capture_window(self.target)
        grab.assert_not_called()
