import unittest
from pathlib import Path

from vagas.appliers.flow import state_restriction

AVISO = ('<p style="display:none"><i></i>Esta vaga é só para quem mora no estado de São Paulo: '
         'com outro estado, a candidatura é encerrada ao enviar.</p>')


class StateRestrictionTest(unittest.TestCase):
    def test_outro_estado(self):
        self.assertEqual(state_restriction(AVISO, "MG"), "São Paulo")

    def test_mesmo_estado(self):
        self.assertEqual(state_restriction(AVISO, "SP"), "")

    def test_sem_aviso_ou_sem_perfil(self):
        self.assertEqual(state_restriction("<p>Vaga remota</p>", "MG"), "")
        self.assertEqual(state_restriction(AVISO, ""), "")

    def test_html_salvo_mtech(self):
        p = Path(__file__).resolve().parents[1] / "data/learn/generic/linkedin_4496528918/step20.html"
        if p.exists():
            self.assertEqual(state_restriction(p.read_text(encoding="utf-8"), "MG"), "São Paulo")


if __name__ == "__main__":
    unittest.main()
