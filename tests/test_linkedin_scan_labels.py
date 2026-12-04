import unittest

from playwright.sync_api import sync_playwright

from vagas import forms

PAGE = """<html><body><div role="dialog" aria-modal="true" style="width:600px;height:600px">
<div><p>First name*</p><div><input type="text" id="a" value="Thiago"></div></div>
<div><p>Last name*</p><div><input type="text" id="b" value="Vicente"></div></div>
<div><p>Location (city)*</p><div><div><input type="text" id="c" placeholder="Inserir cidade ou localidade" value=""></div></div></div>
<div><p>Ha quantos anos voce usa X?*</p>
 <input required type="text" aria-label="Há quantos anos você já usa Gestão de frequência no trabalho?" value=""></div>
<div><p>Possui superior completo com DIPLOMA?*</p>
 <fieldset role="radiogroup">
  <div><div><div><input id="r1" type="radio" name="g" aria-label="Possui superior completo com DIPLOMA?"><label for="r1"></label></div><div><p>Yes</p></div></div></div>
  <div><div><div><input id="r2" type="radio" name="g" aria-label="Possui superior completo com DIPLOMA?"><label for="r2"></label></div><div><p>No</p></div></div></div>
 </fieldset></div>
</div></body></html>"""


class LinkedinScanLabelsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel="chrome", headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop()

    def test_scan(self):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.set_content(PAGE)
        fields = forms.scan(page)
        labels = [f.q.label for f in fields]
        self.assertTrue(any("Gestão de frequência" in l for l in labels), labels)   # não é widget de alerta
        city = [f for f in fields if f.q.label.startswith("Location")]
        self.assertTrue(city, labels)
        radio = [f for f in fields if f.q.kind == "radio"][0]
        self.assertEqual([o for o in radio.q.options], ["Yes", "No"])


if __name__ == "__main__":
    unittest.main()
