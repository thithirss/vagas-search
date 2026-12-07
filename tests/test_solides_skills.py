import unittest

from playwright.sync_api import sync_playwright

from vagas import forms
from vagas.qa import pick_graded

OPT = ('<div><div><label for="o{i}"><input id="o{i}" type="radio" value="{i}" name="skills.0.level"><span></span></label></div>'
       '<label for="o{i}"><p>{t}</p></label></div>')
PAGE = "<html><body><h6>Excel</h6>" + "".join(OPT.format(i=i, t=t) for i, t in enumerate(["Nenhum", "Básico", "Intermediário", "Avançado"])) + "</body></html>"


class SolidesSkillTests(unittest.TestCase):
    def test_option_text_from_second_label(self):
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", headless=True)
            page = b.new_page()
            page.set_content(PAGE)
            radios = [f for f in forms.scan(page) if f.q.kind == "radio"]
            b.close()
        self.assertEqual(radios[0].q.options, ["Nenhum", "Básico", "Intermediário", "Avançado"])
        self.assertEqual(pick_graded(radios[0].q.options, 1 / 3), "Intermediário")


if __name__ == "__main__":
    unittest.main()
