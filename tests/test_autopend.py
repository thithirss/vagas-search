"""3/12: pendências de formulário respondidas pela IA (vagas/autopend.py)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from vagas import autopend
from vagas.db import DB, Job
from vagas.qa import Answer, NeedsUserInput


class FakeQA:
    def __init__(self, answers):
        self.cfg = SimpleNamespace(min_answer_confidence=0.6)
        self.interactive = False
        self.bank = MagicMock()
        self.answers = answers
        self.seen_conf = []

    def answer_batch(self, fields, job, skip_optional=True):
        self.seen_conf.append(self.cfg.min_answer_confidence)
        f = fields[0]
        v = self.answers.get(f.label)
        if v == "NEEDS":
            raise NeedsUserInput([])
        return {f.id: Answer(v, "llm" if v else "skip", 0.3)}

    def _match_option(self, value, options):
        return next((o for o in options if o.lower() == str(value).lower()), value)


class AutoPendTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(Path(self.tmp.name) / "j.db")
        self.addCleanup(self.db.conn.close)

    def job(self, jid):
        self.db.upsert_job(Job(id=jid, source="linkedin", external_id=jid, url="https://x", title="Dev", company="Acme"))
        self.db.set_status(jid, "pending_question")

    def test_answers_and_requeues(self):
        self.job("a")
        self.db.add_pending_question("a", "Você já conhecia a Acme?", "radio", ["Sim", "Não"], "")
        qa = FakeQA({"Você já conhecia a Acme?": "não"})
        st = autopend.resolve(self.db, qa)
        self.assertEqual(st["respondidas"], 1)
        self.assertEqual(self.db.get_job("a").status, "queued")
        qa.bank.add.assert_called_once()
        self.assertEqual(qa.seen_conf, [0.0])
        self.assertEqual(qa.cfg.min_answer_confidence, 0.6)   # devolvido ao normal

    def test_personal_and_generic_stay_with_user(self):
        self.job("b")
        for q in ("Data de Nascimento", "Digite sua resposta aqui", "Qual seu CPF?"):
            self.db.add_pending_question("b", q, "text", [], "")
        st = autopend.resolve(self.db, FakeQA({}))
        self.assertEqual(st["com_voce"], 3)
        self.assertEqual(self.db.get_job("b").status, "pending_question")

    def test_malformed_radio_is_reread(self):
        self.job("c")
        q = "Você tem experiência com Oracle Cloud?"
        self.db.add_pending_question("c", q, "radio", [q, q.replace(" ", "  ", 1)], "")
        st = autopend.resolve(self.db, FakeQA({}))
        self.assertEqual(st["relidas"], 1)
        self.assertEqual(self.db.get_job("c").status, "queued")

    def test_suggestion_only_for_options(self):
        self.job("d")
        self.db.add_pending_question("d", "Pode trabalhar no horário CET?", "text", [], "Confirme a disponibilidade")
        self.db.add_pending_question("d", "Aceita trabalhar aos sábados?", "radio", ["Sim", "Não"], "Sim")
        st = autopend.resolve(self.db, FakeQA({"Pode trabalhar no horário CET?": "NEEDS", "Aceita trabalhar aos sábados?": "NEEDS"}))
        self.assertEqual(st["respondidas"], 1)
        self.assertEqual(st["com_voce"], 1)
        self.assertEqual(self.db.get_job("d").status, "pending_question")


if __name__ == "__main__":
    unittest.main()
