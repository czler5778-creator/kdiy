"""Progress recording must never replace the frozen acceptance contract."""
import pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import batch_close
from test_sim_batch_close import make_root,facts,snapshot,write_facts,run_main

class AcceptanceProtectionTests(unittest.TestCase):
 def test_progress_cannot_replace_acceptance_before_any_write(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=make_root(tmp)
   path=write_facts(root,facts(registry_acceptance='第27轮：①底座已实现；②仍有449缺口'))
   before=snapshot(root)
   code,out=run_main(['--facts',str(path),'--root',str(root),'--check'])
   self.assertEqual(code,batch_close.EXIT_REFUSED,out)
   self.assertIn('验收',out)
   self.assertEqual(snapshot(root),before)
 def test_direct_writer_also_refuses_contract_replacement(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=make_root(tmp);before=snapshot(root)
   with self.assertRaises(batch_close.CloseError):
    batch_close.write_registry(root,facts(registry_acceptance='新进度①②'))
   self.assertEqual(snapshot(root),before)

if __name__=='__main__':unittest.main()
