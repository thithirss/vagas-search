"""Fit Cultural / comportamental que falhou não pode ficar parado para sempre (26/11: 3 testes parados desde 17/11)."""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from vagas import nextsteps
from vagas.db import DB


class FitRetryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = DB(Path(tmp.name) / "v.db")
        self.addCleanup(self.db.conn.close)

    def row(self, state):
        return {"id": 7, "auto_state": state}

    def test_never_tried_is_due(self):
        self.assertTrue(nextsteps.fit_retry_due(self.db, self.row(None)))

    def test_old_failure_without_counter_is_retried(self):
        self.assertTrue(nextsteps.fit_retry_due(self.db, self.row("não consegui abrir o teste")))

    def test_waits_interval_then_retries_until_limit(self):
        recent = datetime.now().isoformat(timespec="seconds")
        self.db.kv_set("fit_try:7", f"1|{recent}")
        self.assertFalse(nextsteps.fit_retry_due(self.db, self.row("falhou")))
        old = (datetime.now() - timedelta(hours=nextsteps.FIT_RETRY_HOURS, minutes=1)).isoformat(timespec="seconds")
        self.db.kv_set("fit_try:7", f"2|{old}")
        self.assertTrue(nextsteps.fit_retry_due(self.db, self.row("falhou")))
        self.db.kv_set("fit_try:7", f"{nextsteps.FIT_MAX_TRIES}|{old}")
        self.assertFalse(nextsteps.fit_retry_due(self.db, self.row("falhou")))


if __name__ == "__main__":
    unittest.main()
