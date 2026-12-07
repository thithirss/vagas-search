"""3/12: pendências agrupadas (um cartão por aviso/pergunta), limpeza das que não pedem mais nada,
fila com Gupy primeiro e busca local da Gupy filtrada por estado."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from vagas import dashboard as d
from vagas.config import Settings
from vagas.db import DB, Job
from vagas.pipeline import channel_rank
from vagas.sources.gupy import local_state


class PendingGroupsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(Path(self.tmp.name) / "j.db")
        self.addCleanup(self.db.conn.close)
        self.data = d.Data.__new__(d.Data)
        self.data.s = Settings()
        bank = patch("vagas.qa.AnswerBank")   # nunca grava no config/answers.yaml de verdade
        bank.start(); self.addCleanup(bank.stop)
        self.data.db = self.db

    def job(self, jid, status="pending_question", title="Dev", company="Empresa"):
        j = Job(id=jid, source="linkedin", external_id=jid, url=f"https://x/{jid}", title=title, company=company, status=status)
        self.db.upsert_job(j)
        self.db.set_status(jid, status)

    def pq(self, jid, question, options=None, suggested=None, field_type="text"):
        self.db.add_pending_question(jid, question, field_type, options or [], suggested)

    def test_same_note_same_site_is_one_card(self):
        for i in range(5):
            self.job(f"a{i}")
            self.pq(f"a{i}", "Faça login no portal no navegador do bot e recoloque a vaga na fila.",
                    suggested="https://auth.vagas.solides.com.br/sign-in", field_type="link")
        self.job("b")
        self.pq("b", "Faça login no portal no navegador do bot e recoloque a vaga na fila.",
                suggested="https://centraldocandidato.totvs.app/login", field_type="link")
        groups = self.data.pending_groups()
        self.assertEqual(len(groups), 2)
        self.assertEqual(len(groups[0]["jobs"]), 5)
        self.assertEqual(groups[0]["host"], "auth.vagas.solides.com.br")
        self.assertEqual(self.data._pending_count(), 2)

    def test_same_question_across_jobs_is_one_card_but_generic_label_is_not(self):
        for i in range(3):
            self.job(f"r{i}", title=f"Vaga {i}", company="Razek")
            self.pq(f"r{i}", "Você já participou de algum processo seletivo da Razek?", ["Sim", "Não"], field_type="radio")
            self.pq(f"r{i}", "Digite sua resposta aqui")
        groups = self.data.pending_groups()
        self.assertEqual(sorted(len(g["jobs"]) for g in groups), [1, 1, 1, 3])
        # responder a pergunta agrupada fecha nas 3 vagas; a genérica continua por vaga
        big = next(g for g in groups if len(g["jobs"]) == 3)
        self.data.answer(big["id"], "Não")
        left = self.data.pending_groups()
        self.assertEqual(len(left), 3)
        self.assertTrue(all(d.GENERIC_LABEL_RE.search(g["question"]) for g in left))
        self.data.answer(left[0]["id"], "texto só desta vaga")
        self.assertEqual(len(self.data.pending_groups()), 2)

    def test_stale_pending_is_closed_and_linkedin_login_requeues(self):
        self.job("skip", status="skipped")
        self.pq("skip", "Qual sua pretensão?")
        self.job("sent", status="applied")
        self.pq("sent", "O site x.com exige conta para candidatar. Crie a conta uma vez e recoloque a vaga na fila.", field_type="link")
        self.pq("sent", "Questionário da InHire não carregou; responda manualmente em: https://form-app.inhire.app/x", field_type="link")
        self.job("li")
        self.pq("li", "Faça login no LinkedIn no navegador do bot e recoloque esta vaga na fila.", field_type="link")
        groups = self.data.pending_groups()
        self.assertEqual([g["question"][:12] for g in groups], ["Questionário"])   # questionário de vaga enviada continua
        self.assertEqual(self.db.get_job("li").status, "queued")
        self.assertEqual(self.db.get_job("li").attempts, 0)

    def test_account_note_closed_when_bot_logs_in_with_linkedin(self):
        self.pq(None, "O site centraldocandidato.totvs.app exige conta/login para candidatar. Crie a conta uma vez.", field_type="link")
        self.pq(None, "O site outro.com.br exige conta para candidatar. Crie a conta uma vez.", field_type="link")
        self.db.kv_set("social_login:centraldocandidato.totvs.app", "linkedin")
        groups = self.data.pending_groups()
        self.assertEqual([g["question"][:20] for g in groups], ["O site outro.com.br "])

    def test_resolve_many_ids(self):
        for i in range(2):
            self.job(f"c{i}")
            self.pq(f"c{i}", "O site a.com exige conta para candidatar. Crie a conta uma vez e recoloque a vaga na fila.", field_type="link")
        g = self.data.pending_groups()[0]
        for qid in g["ids"]:
            self.data.resolve_pending(qid)
        self.assertEqual(self.data.pending_groups(), [])
        self.assertEqual({self.db.get_job(f"c{i}").status for i in range(2)}, {"queued"})


class QueueAndGupyTest(unittest.TestCase):
    def test_gupy_first(self):
        gupy = Job(id="g", source="linkedin", external_id="g", url="https://x", external_url="https://empresa.gupy.io/jobs/1")
        easy = Job(id="e", source="linkedin", external_id="e", url="https://x", apply_type="easy_apply")
        self.assertLess(channel_rank(gupy), channel_rank(easy))
        self.assertEqual(channel_rank(Job(id="s", source="gupy", external_id="s", url="https://y")), 0)

    def test_local_state(self):
        self.assertEqual(local_state("Belo Horizonte, Minas Gerais, Brasil"), "Minas Gerais")
        self.assertEqual(local_state("Brasil"), "")
        self.assertEqual(local_state(""), "")


if __name__ == "__main__":
    unittest.main()
