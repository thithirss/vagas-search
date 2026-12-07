"""InHire (4/12): modal "Confirme que você é humano" por cima do formulário virava "não achei botão de avançar/enviar"."""
import unittest

from playwright.sync_api import sync_playwright

from vagas.appliers import flow

MODAL = """<html><body><form><input name="name"><button type="submit" disabled>Candidatar-se para a vaga</button></form>
<div role="dialog"><h2>Confirme que você é humano</h2><p>Marque a caixa abaixo para continuar.</p>
<iframe width="300" height="65" src="https://challenges.cloudflare.com/x"></iframe></div></body></html>"""
PLAIN = """<html><body><form><input name="name"><button type="submit">Candidatar-se para a vaga</button></form></body></html>"""


class HumanModalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel="chrome", headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.route("**/challenges.cloudflare.com/**", lambda r: r.fulfill(body="<html></html>", content_type="text/html"))

    def test_modal_detected(self):
        self.page.set_content(MODAL)
        g = flow._captcha_gate(self.page)
        self.assertTrue(g["humanModal"])
        self.assertFalse(g["solved"])

    def test_plain_form_is_not_a_modal(self):
        self.page.set_content(PLAIN)
        self.assertFalse(flow._captcha_gate(self.page)["humanModal"])

    def test_solved_token_counts(self):
        self.page.set_content(MODAL.replace("</iframe>", "</iframe><input name='cf-turnstile-response' value='" + "x" * 40 + "'>"))
        self.assertTrue(flow._captcha_gate(self.page)["solved"])


if __name__ == "__main__":
    unittest.main()
