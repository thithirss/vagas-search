import unittest
from unittest.mock import MagicMock

from vagas import forms
from vagas.forms import SUCCESS_RE


class FramesText(unittest.TestCase):
    def test_success_text_in_iframe(self):
        main, fr = object(), MagicMock()
        fr.url = "https://x.totvs.app/modal"
        fr.locator.return_value.inner_text.return_value = "Parabéns! Você se candidatou com sucesso."
        page = MagicMock()
        page.main_frame = main
        page.frames = [main, fr]
        self.assertTrue(SUCCESS_RE.search(forms.frames_text(page)))


if __name__ == "__main__":
    unittest.main()
