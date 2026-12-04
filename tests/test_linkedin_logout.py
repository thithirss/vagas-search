"""3/12: sessão do LinkedIn caiu — 123 vagas viraram pendência uma a uma e o próprio LinkedIn virou "exige conta" (55)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from vagas import cli
from vagas.appliers.generic import own_platform_login
from vagas.db import DB, Job
from vagas.pipeline import Pipeline


class LinkedInLogoutTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = DB(Path(tmp.name) / "v.db")
        self.addCleanup(self.db.conn.close)

    def test_own_login_urls(self):
        self.assertTrue(own_platform_login("https://www.linkedin.com/signup/cold-join?source=jobs_registration"))
        self.assertTrue(own_platform_login("https://www.linkedin.com/authwall?trk=x"))
        self.assertFalse(own_platform_login("https://www.linkedin.com/jobs/view/123/"))
        self.assertFalse(own_platform_login("https://empresa.gupy.io/candidates/signin"))

    def test_requeue_after_login(self):
        for i, why in enumerate(["LinkedIn abriu página pública; sessão de login precisa ser restaurada",
                                 "www.linkedin.com exige conta para candidatar (pendência criada)",
                                 "não achei formulário de candidatura"]):
            jid = f"linkedin:{i}"
            self.db.upsert_job(Job(id=jid, source="linkedin", external_id=str(i), url="u", title="Dev", company="C"))
            self.db.set_status(jid, "pending_question" if i < 2 else "failed", why)
        self.db.add_pending_question("linkedin:0", "Faça login no LinkedIn no navegador do bot e recoloque esta vaga na fila.", "link", [], "u")
        self.db.kv_set("needs_account:www.linkedin.com", "x")
        self.assertEqual(cli.requeue_linkedin_login(self.db), 2)
        st = dict(self.db.conn.execute("SELECT id, status FROM jobs").fetchall())
        self.assertEqual(st, {"linkedin:0": "queued", "linkedin:1": "queued", "linkedin:2": "failed"})
        self.assertIsNone(self.db.kv_get("needs_account:www.linkedin.com"))
        self.assertEqual(self.db.conn.execute("SELECT COUNT(*) FROM pending_questions WHERE answered_at IS NULL").fetchone()[0], 0)

    def test_block_notifies_once(self):
        p = object.__new__(Pipeline)
        p.db, p.s = self.db, SimpleNamespace(limits=SimpleNamespace(indeed_block_hours=3))
        from vagas import pipeline
        sent = []
        orig = pipeline.notify
        pipeline.notify = lambda m, *a, **k: sent.append(m)
        self.addCleanup(setattr, pipeline, "notify", orig)
        p.block_source("linkedin", "login do LinkedIn caiu (abriu a página pública)")
        self.db.kv_set("source_block:linkedin", "")   # a pausa venceu e outra vaga achou o login caído de novo
        p.block_source("linkedin", "login do LinkedIn caiu (abriu a página pública)")
        self.assertEqual(len(sent), 1)
        self.assertIn("Contas e logins", sent[0])
        self.assertTrue(p.source_blocked("linkedin"))


if __name__ == "__main__":
    unittest.main()


class RefinishAgeTest(unittest.TestCase):
    def test_refinish_ignores_age_window(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        db = DB(Path(tmp.name) / "v.db")
        self.addCleanup(db.conn.close)
        p = object.__new__(Pipeline)
        p.db = db
        p.s = SimpleNamespace(discovery=SimpleNamespace(max_age_hours=168))
        p._airline = lambda job: False
        job = Job(id="gupy:9", source="gupy", external_id="9", url="u", title="Dev", company="C")
        self.assertEqual(p._max_age(job), 168)
        db.kv_set("refinish:gupy:9", "1")
        self.assertGreater(p._max_age(job), 24 * 300)


if __name__ == "__main__":
    unittest.main()
