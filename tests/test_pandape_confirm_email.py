import unittest
from pathlib import Path

from vagas import forms

LEARN = Path(__file__).resolve().parent.parent / "data" / "learn" / "generic"


class PandapeConfirmEmail(unittest.TestCase):
    def test_texto_da_pandape(self):
        txt = ("Finalize sua candidatura através do e-mail que te enviamos Você receberá um e-mail "
               "para confirmar sua candidatura em fulano@gmail.com.")
        self.assertTrue(forms.CONFIRM_EMAIL_RE.search(txt))

    def test_dump_real(self):
        for d in ("linkedin_4495521532", "linkedin_4494671573"):
            p = LEARN / d / "step3.html"
            if p.exists():
                self.assertTrue(forms.CONFIRM_EMAIL_RE.search(p.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
