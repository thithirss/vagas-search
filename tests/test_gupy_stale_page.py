"""Retentativa de vaga de fonte direta (Gupy): a aba ainda estava no LinkedIn da vaga anterior (4/12)."""
import unittest
from types import SimpleNamespace
from unittest import mock

from vagas.appliers.generic import GupyApplier


class FakePage:
    def __init__(self, url):
        self.url = url


class FakeBrowser:
    def __init__(self):
        self.visited = []

    def goto(self, page, url, wait="domcontentloaded"):
        self.visited.append(url)
        page.url = url
        return True


class StalePageTest(unittest.TestCase):
    def _run(self, source, page_url):
        browser = FakeBrowser()
        db = mock.Mock()
        db.previous_application.return_value = None
        db.kv_get.return_value = None
        ctx = SimpleNamespace(browser=browser, db=db, interactive=False)
        job = SimpleNamespace(id="gupy:1", source=source, url="https://emp.gupy.io/job/abc", external_url="https://emp.gupy.io/job/abc")
        page = FakePage(page_url)
        # para logo depois da navegação: _wait_render é o 1º passo após o bloco de host
        with mock.patch.object(GupyApplier, "_wait_render", side_effect=RuntimeError("stop")):
            with self.assertRaises(RuntimeError):
                GupyApplier().apply(ctx, page, job)
        return browser.visited

    def test_navega_quando_aba_esta_em_outro_host(self):
        self.assertEqual(self._run("gupy", "https://www.linkedin.com/jobs/view/1/"), ["https://emp.gupy.io/job/abc"])

    def test_nao_navega_quando_ja_esta_no_host(self):
        self.assertEqual(self._run("gupy", "https://emp.gupy.io/job/abc?x=1"), [])

    def test_nao_mexe_em_vaga_do_linkedin(self):
        self.assertEqual(self._run("linkedin", "https://emp.gupy.io/job/xyz"), [])


if __name__ == "__main__":
    unittest.main()
