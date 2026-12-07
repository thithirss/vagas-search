import unittest
from vagas.appliers.linkedin import plausible_external_url


class T(unittest.TestCase):
    def test_editorial(self):
        self.assertIsNone(plausible_external_url("https://www.weforum.org/stories/2025/01/future-of-jobs-report-2025"))
        self.assertIsNone(plausible_external_url("https://x.com/pt/blog/vaga"))
        self.assertIsNone(plausible_external_url("https://inforchannel.com.br/2026/11/11/fcamara-fortalece-aliancas/"))
        self.assertTrue(plausible_external_url("https://stefanini.gupy.io/jobs/123"))

    def test_homepage(self):
        self.assertIsNone(plausible_external_url("https://dxc.com/"))
        self.assertIsNone(plausible_external_url("https://dxc.com"))
        self.assertTrue(plausible_external_url("https://dxc.com/careers/job/1"))
        self.assertTrue(plausible_external_url("https://x.com/?jobId=1"))

    def test_safelinks_and_locale_landing(self):
        sl = ("https://nam12.safelinks.protection.outlook.com/?url=https://careers.dxc.com/global/en#fraud_warning"
              "&data=05|01|a@b.com|x&sdata=abc&reserved=0")
        self.assertIsNone(plausible_external_url(sl))
        self.assertIsNone(plausible_external_url("https://careers.dxc.com/global/en"))
        self.assertIsNone(plausible_external_url("https://x.com/pt-br/"))
        self.assertTrue(plausible_external_url("https://x.gupy.io/jobs"))
        self.assertTrue(plausible_external_url(
            "https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fcareers.dxc.com%2Fglobal%2Fen%2Fjob%2F123&data=1"))


class T4Dez(unittest.TestCase):
    """Links reais que viraram "não achei formulário" entre 1 e 3/12."""

    def test_social_blog_institutional(self):
        for u in ["https://x.com/krakenfx", "https://www.instagram.com/lifeatqlik/",
                  "https://blog.adobe.com/en/publish/2024/12/12/removing-window-reflections-adobe-camera-raw",
                  "https://www.fullstack.com/applicants-privacy-notice",
                  "https://www.anglogoldashanti.com/company/vision-purpose-values/",
                  "https://careers.bcg.com/global/en/e-verify",
                  "https://atoz.amazon/en-us/jobs/hiring-process/accommodations",
                  "https://www.adobe.com/adobe-for-all.html",
                  "https://jobs.uber.com/en/benefits/"]:
            self.assertIsNone(plausible_external_url(u), u)

    def test_real_application_links_pass(self):
        for u in ["https://www.accenture.com/br-pt/careers/jobdetails?id=14855103_pt-br&src=LINKEDINJP",
                  "https://fira.group/apply/wQ9Jyl",
                  "https://careers.dxc.com/job/24265357/anaista-de-suporte-t-cnico-fs-belo-horizonte-br/?source=Linkedin",
                  "https://enterpriseplatform.dell.com/hcmUI/CandidateExperience/en/sites/careers/job/302735",
                  "https://empresa.com/about/careers/jobs/12345"]:
            self.assertTrue(plausible_external_url(u), u)


if __name__ == "__main__":
    unittest.main()
