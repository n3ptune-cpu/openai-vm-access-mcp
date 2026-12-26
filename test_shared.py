import unittest
from unittest.mock import patch
from types import SimpleNamespace
import view


class SharedDesktop(unittest.TestCase):
    def setUp(self):
        for obj, name, value in [
            (view, 'open_terminal_sessions', [(':40','a',1),(':41','b',2)]),
            (view.sp, 'run', SimpleNamespace(returncode=0, stdout=b'1')),
        ]:
            mock = patch.object(obj, name, return_value=value)
            self.addCleanup(mock.stop)
            mock.start()

    def test_ambiguous(self):
        with self.assertRaises(RuntimeError):
            view.shared_session()

    def test_explicit(self):
        self.assertEqual(view.shared_session(':41'),(':41','b',2))

    def test_missing(self):
        with self.assertRaises(RuntimeError):
            view.shared_session(':42')

    def test_foreign(self):
        with self.assertRaises(ValueError):
            view.shared_session('other-host:1')

    def test_one_xfce(self):
        view.sp.run.side_effect = [SimpleNamespace(returncode=1),SimpleNamespace(returncode=0,stdout=b'1')]
        self.assertEqual(view.shared_session(),(':41','b',2))
