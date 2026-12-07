"""4/12: candidatura por e-mail (vagas/emailapply.py + sources/linkedin_posts.py)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vagas import emailapply as ea
from vagas.appliers.base import ApplyContext
from vagas.config import Settings
from vagas.db import DB, Job
from vagas.pipeline import Pacer
from vagas.sources.linkedin_posts import parse_posts, post_age

PROFILE = {"personal": {"full_name": "Fulano de Tal", "phone": "+55 31 90000-0000",
                        "linkedin": "https://www.linkedin.com/in/fulano", "github": "https://github.com/fulano"},
           "headline": "Desenvolvedor Full Stack",
           "skills": {"primary": ["React", "Node.js", "PostgreSQL"], "secondary": ["Docker"]}}


class FindEmailTest(unittest.TestCase):
    def test_real_descriptions(self):
        self.assertEqual(ea.find_apply_email("Interessados enviar currículo para rh@softcia.com.br com o assunto Dev Web"), "rh@softcia.com.br")
        self.assertEqual(ea.find_apply_email("Envie seu CV para: talentos@infocraft.com.br"), "talentos@infocraft.com.br")
        self.assertEqual(ea.find_apply_email("Se tiver interesse, mande seu currículo no e-mail walisson.moura@runtalent.it."),
                         "walisson.moura@runtalent.it")

    def test_contacts_that_are_not_applications(self):
        self.assertIsNone(ea.find_apply_email("Para adaptações no processo escreva para accommodations@docusign.com"))
        self.assertIsNone(ea.find_apply_email("Dúvidas sobre seus dados: dpo@nava.com.br"))
        self.assertIsNone(ea.find_apply_email("Sobre a empresa: fundada em 1990. contato: joao@empresa.com.br."))   # sem pedido por perto
        self.assertIsNone(ea.find_apply_email("Envie o currículo para voce@gmail.com", own="voce@gmail.com"))   # o próprio usuário

    def test_help_desk_addresses_from_real_postings(self):
        self.assertIsNone(ea.find_apply_email("in need of accommodation or special assistance to navigate our website or complete your "
                                              "application, please send an email with your request to the Recruiting Operations Team: Careers@sap.com."))
        self.assertIsNone(ea.find_apply_email("If you experience any issues, concerns, or technical difficulties during the application "
                                              "process please get in touch with our Talent organization at taops@docusign.com for assistance."))
        self.assertEqual(ea.find_apply_email("Candidate-se rapidamente pelo email: vaga-399404@vagas.abler.in Nível: Sênior"),
                         "vaga-399404@vagas.abler.in")

    def test_requested_subject(self):
        t = "📩 Como se candidatar: envie seu currículo para rh@gt.com.br com o assunto “Desenvolvedor PHP” até sexta."
        self.assertEqual(ea.requested_subject(t, "rh@gt.com.br", "Dev", "Fulano"), "Desenvolvedor PHP")
        t = "Envie seu currículo para: dayane@easy.com.br Assunto: [Nome da Vaga] – [Seu nome]"
        self.assertEqual(ea.requested_subject(t, "dayane@easy.com.br", "Dev ABAP", "Fulano"), "Dev ABAP – Fulano")
        self.assertIsNone(ea.requested_subject("Envie o CV para a@b.com.br", "a@b.com.br", "Dev", "Fulano"))

    def test_prefers_address_next_to_cv(self):
        t = ("Dúvidas: duvidas@acme.com.br sobre a vaga. Benefícios: VR, plano de saúde, gympass, day off, auxílio home office, "
             "PLR, previdência privada, seguro de vida e muito mais para você e sua família.\n"
             "Para se candidatar envie seu currículo para vagas@acme.com.br")
        self.assertEqual(ea.find_apply_email(t), "vagas@acme.com.br")

    def test_company_and_title(self):
        self.assertEqual(ea.company_from_email("rh@soft-cia.com.br"), "Soft Cia")
        self.assertEqual(ea.company_from_email("vaga-1@vagas.abler.in"), "Abler")
        self.assertEqual(ea.company_from_email("maria@gmail.com", "Maria Souza"), "Maria Souza")
        self.assertEqual(ea.title_from_text("🚀 #vagas\nVaga: Desenvolvedor React Pleno (100% remoto)\nEnvie seu CV"),
                         "Desenvolvedor React Pleno (100% remoto)")
        self.assertEqual(ea.title_from_text("Bom dia rede!\nsem cargo aqui"), "Desenvolvedor(a)")


class PostsTest(unittest.TestCase):
    def test_parse_posts(self):
        items = [
            {"urn": "urn:li:activity:7300000000000000001", "actor": "Ana Recrutadora", "time": "3 h •",
             "text": "Ana Recrutadora\nTech Recruiter\n#vagas Desenvolvedor Node.js Pleno - 100% remoto\nCLT, R$ 8.000\n"
                     "Interessados enviar currículo para ana@talentos-tech.com.br\nCurtir\nComentar"},
            {"urn": "urn:li:activity:7300000000000000002", "text": "Vaga de vendedor externo, currículo para rh@loja.com.br"},  # não é dev
            {"urn": "urn:li:activity:7300000000000000003", "text": "Desenvolvedor Java: candidatura pelo link da Gupy"},       # sem e-mail
        ]
        found = parse_posts(items)
        self.assertEqual(len(found), 1)
        f = found[0]
        self.assertEqual(f.external_id, "7300000000000000001")
        self.assertEqual(f.apply_hint, "email")
        self.assertEqual(f.company, "Talentos Tech")
        self.assertIn("Node.js", f.title)
        job = f.to_job()
        self.assertEqual(job.apply_type, "email")
        self.assertIn("ana@talentos-tech.com.br", job.description)
        self.assertNotIn("Curtir", job.description)
        self.assertTrue(post_age("2 d •"))

    def test_searches_added_only_when_enabled(self):
        s = Settings()
        self.assertFalse([x for x in s.all_searches() if x.source == "linkedin_posts"])
        s.email_apply.enabled = True
        s.discovery.local_enabled, s.discovery.local_location = True, "Belo Horizonte, Minas Gerais, Brasil"
        posts = [x for x in s.all_searches() if x.source == "linkedin_posts"]
        self.assertEqual(len(posts), len(s.email_apply.post_queries) + len(s.email_apply.local_post_queries))
        self.assertTrue(any(x.local and "Belo Horizonte" in x.query for x in posts))


class ApplierTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(Path(self.tmp.name) / "j.db")
        self.addCleanup(self.db.conn.close)
        self.pdf = Path(self.tmp.name) / "Curriculo - Fulano.pdf"
        self.pdf.write_bytes(b"%PDF-1.4 teste")
        self.s = Settings()
        self.s.email_apply.enabled, self.s.email_apply.personalize = True, False
        for p in (patch.object(ea, "DATA_DIR", Path(self.tmp.name)),
                  patch("vagas.inbox.credentials", return_value=("fulano@gmail.com", "senha"))):
            p.start(); self.addCleanup(p.stop)
        self.sent = []
        patcher = patch.object(ea.EmailApplier, "send", staticmethod(lambda msg, a, p: self.sent.append(msg)))
        patcher.start(); self.addCleanup(patcher.stop)

    def job(self, desc="Desenvolvedor React. Envie seu currículo para vagas@acme.com.br", jid="linkedin_posts:1"):
        return Job(id=jid, source="linkedin_posts", external_id=jid, url="https://x", title="Desenvolvedor React Pleno",
                   company="Acme", description=desc, apply_type="email", classification={"stack": ["React", "TypeScript"]})

    def ctx(self, dry=False):
        return ApplyContext(settings=self.s, browser=None, db=self.db, qa=None, profile=PROFILE, resume=lambda: self.pdf, dry_run=dry)

    def test_sends_with_attachment_and_blocks_repeat(self):
        res = ea.EmailApplier().apply(self.ctx(), None, self.job())
        self.assertEqual(res.status, "applied")
        msg = self.sent[0]
        self.assertEqual(msg["To"], "vagas@acme.com.br")
        self.assertIn("Desenvolvedor React Pleno", msg["Subject"])
        body = msg.get_body(("plain",)).get_content()
        self.assertIn("na Acme", body)
        self.assertIn("React", body)
        self.assertIn("Fulano de Tal", body)
        self.assertEqual([a.get_filename() for a in msg.iter_attachments()], ["Curriculo - Fulano.pdf"])
        self.assertTrue(list(Path(self.tmp.name).rglob("*.eml")))
        again = ea.EmailApplier().apply(self.ctx(), None, self.job(jid="linkedin_posts:2"))
        self.assertEqual(again.status, "skipped")
        self.assertEqual(len(self.sent), 1)

    def test_english_posting_gets_english_message(self):
        desc = ("We are hiring a React Developer to build our customer platform with the team. You will work with the product "
                "and design teams on new features. If you are interested, please send your CV to jobs@acme.io with the subject React Dev.")
        subject, body = ea.compose(PROFILE, self.job(desc=desc))
        self.assertEqual(subject, "React Dev")
        self.assertTrue(body.startswith("Hello,"))
        self.assertIn("React", body)

    def test_llm_paragraph_with_missing_tech_is_dropped(self):
        job = self.job()
        job.classification = {"stack": ["React", "Rust"]}
        self.assertEqual(ea.claims_missing_tech("Tenho experiência com React e Rust em produção.", PROFILE, job), ["Rust"])
        self.assertEqual(ea.claims_missing_tech("Tenho experiência com React e Node.js.", PROFILE, job), [])

        class FakeLLM:
            class cfg:
                cheap_model = "x"
            def json(self, **kw):
                return {"paragrafo": "Trabalho com React e Rust há bastante tempo, entregando sistemas web em produção."}
        _, body = ea.compose(PROFILE, job, llm=FakeLLM())
        self.assertNotIn("Rust", body)
        self.assertIn("React", body)

    def test_dry_run_sends_nothing(self):
        res = ea.EmailApplier().apply(self.ctx(dry=True), None, self.job())
        self.assertEqual(res.status, "dry_run")
        self.assertEqual(self.sent, [])
        self.assertIsNone(self.db.kv_get("email_sent:vagas@acme.com.br"))

    def test_no_address(self):
        res = ea.EmailApplier().apply(self.ctx(), None, self.job(desc="Desenvolvedor React, candidate-se pelo site"))
        self.assertEqual(res.status, "failed")

    def test_fallback_only_for_no_path_failures(self):
        j = self.job()
        j.apply_type, j.source = "external", "linkedin"
        self.assertEqual(ea.fallback_address(self.s, j, "botão de candidatura não encontrado"), "vagas@acme.com.br")
        self.assertIsNone(ea.fallback_address(self.s, j, "erros no formulário: CPF"))
        self.s.email_apply.enabled = False
        self.assertIsNone(ea.fallback_address(self.s, j, "botão de candidatura não encontrado"))

    def test_posts_tick_runs_hourly_and_returns_queued(self):
        from types import SimpleNamespace
        from vagas.pipeline import Pipeline
        from vagas.sources.base import Found
        p = Pipeline.__new__(Pipeline)
        p.s, p.db = self.s, self.db
        p.browser = SimpleNamespace(page=lambda: None)
        calls = []

        class Src:
            def search(self, browser, page, s, n):
                calls.append(s.query)
                return [Found(source="linkedin_posts", external_id=f"x{len(calls)}", url=f"https://x/{len(calls)}", title="Dev React",
                              company="Acme", apply_hint="email", extra={"description": "Dev React. Envie o CV para vagas@acme.com.br"})]
        p._source = lambda name: Src()
        p._max_age = lambda job: 168

        def prepare(page, job):
            self.db.set_status(job.id, "queued"); return True
        p.prepare = prepare
        out = p.posts_tick()
        self.assertEqual(len(calls), len(self.s.email_apply.post_queries))
        self.assertEqual(len(out), len(calls))
        self.assertTrue(all(j.apply_type == "email" for j in out))
        self.assertEqual(p.posts_tick(), [])          # dentro da hora: não busca de novo
        self.assertEqual(len(calls), len(self.s.email_apply.post_queries))
        self.s.email_apply.enabled = False
        self.assertEqual(p.posts_tick(force=True), [])

    def test_bucket_and_cap(self):
        pacer = Pacer(self.s, self.db)
        j = self.job()
        self.assertEqual(pacer.bucket(j), "email")
        self.s.email_apply.max_per_day = 0
        ok, why = pacer.can_apply(j)
        self.assertFalse(ok)
        self.assertIn("email", why)


if __name__ == "__main__":
    unittest.main()
