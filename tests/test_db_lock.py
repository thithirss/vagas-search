"""26/11: 'database is locked' derrubou o run. Gravação sem commit numa conexão não pode travar as outras."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from vagas.db import DB


class DBLockTest(unittest.TestCase):
    def test_write_without_commit_does_not_hold_lock(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        a = DB(Path(tmp.name) / "v.db")
        b = DB(Path(tmp.name) / "v.db")
        self.addCleanup(a.conn.close)
        self.addCleanup(b.conn.close)
        # uma gravação "esquecida" sem commit (erro no meio, thread que morreu...)
        a.conn.execute("INSERT INTO kv (key, value) VALUES ('x', '1')")
        self.assertFalse(a.conn.in_transaction)
        other = sqlite3.connect(str(Path(tmp.name) / "v.db"), timeout=0.5)
        self.addCleanup(other.close)
        other.execute("INSERT INTO kv (key, value) VALUES ('y', '2')")   # levantaria 'database is locked' antes
        other.commit()
        self.assertEqual(b.kv_get("x"), "1")


if __name__ == "__main__":
    unittest.main()
