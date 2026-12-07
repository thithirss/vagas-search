import unittest

from vagas.appliers.linkedin import plausible_external_url


class ExternalUrlTechTest(unittest.TestCase):
    def test_rejeita_nome_de_tecnologia(self):
        for u in ["http://VB.NET", "http://Next.js", "http://Node.js", "https://www.asp.net/", "http://Vue.js"]:
            self.assertIsNone(plausible_external_url(u), u)

    def test_aceita_site_de_candidatura(self):
        for u in ["https://pagbank.gupy.io/jobs/1", "https://boards.greenhouse.io/x/jobs/2", "https://www.empresa.com.br/vaga"]:
            self.assertEqual(plausible_external_url(u), u)

    def test_vazio(self):
        self.assertIsNone(plausible_external_url(None))
        self.assertIsNone(plausible_external_url(""))


if __name__ == "__main__":
    unittest.main()
