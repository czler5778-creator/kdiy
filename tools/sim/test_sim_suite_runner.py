import json
from pathlib import Path
import tempfile
import unittest
from run_suites import run_suites


class RunnerTests(unittest.TestCase):
    def test_isolation_and_equal_results(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = []
            for i in range(4):
                p = root / ("suite_%s.py" % i)
                p.write_text("import os,pathlib,unittest\nclass T(unittest.TestCase):\n def test_evidence(self):\n  pathlib.Path(os.environ['KARDS_SIM_EVIDENCE_DIR'],'mark').write_text('ok')\nif __name__=='__main__': unittest.main()\n")
                paths.append(p)
            one = run_suites(paths, root / "one.json", jobs=1, root=root)
            four = run_suites(paths, root / "four.json", jobs=4, root=root)
            for report in (one, four):
                self.assertTrue(report['passed'])
                self.assertEqual(report['tests'], 4)
                self.assertEqual(len({r['evidence_dir'] for r in report['rows']}),4)
                for row in report['rows']:
                    self.assertTrue((Path(row['evidence_dir'])/'mark').exists())
            self.assertEqual([r['suite'] for r in one['rows']], [r['suite'] for r in four['rows']])

    def test_fail_closed(self):
        samples = ("raise SystemExit(1)", "print('nothing')",
                   "import unittest\nclass T(unittest.TestCase):\n @unittest.skip('x')\n def test_skip(self): pass\nunittest.main()")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for i, code in enumerate(samples):
                path = root / ('bad%s.py' % i)
                path.write_text(code)
                self.assertFalse(run_suites([path], root/'result.json',root=root)['passed'])
            for jobs in (0,9):
                with self.assertRaises(ValueError): run_suites([],root/'x.json',jobs=jobs)

if __name__ == '__main__': unittest.main()
