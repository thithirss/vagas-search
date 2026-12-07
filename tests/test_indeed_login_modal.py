import unittest
from vagas.appliers.indeed import LOGIN_MODAL_RE


class LoginModal(unittest.TestCase):
    def test_modal_real(self):
        t = "Crie ou acesse uma conta\nantes de se candidatar no site da\nempresa1\nContinuar com o Google"
        self.assertTrue(LOGIN_MODAL_RE.search(t))

    def test_pagina_normal(self):
        self.assertFalse(LOGIN_MODAL_RE.search("Candidatar-se no site da empresa. Crie sua conta depois."))


if __name__ == "__main__":
    unittest.main()
