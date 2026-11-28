import importlib.util,json,pathlib,tempfile,unittest
from unittest.mock import patch
SPEC=importlib.util.spec_from_file_location('project_gates',pathlib.Path(__file__).with_name('gates.py'))
gates=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(gates)
class GateReportSyncTests(unittest.TestCase):
 def test_json_mode_final_document_matches_machine_result(self):
  with tempfile.TemporaryDirectory() as directory:
   root=pathlib.Path(directory);definition={'id':'fixture','enforces':'fixture check','command':['python','-X','utf8','fixture.py'],'artifact':'fixture.json','covers':[],'not_checked':['business']}
   with patch.object(gates,'ROOT',root),patch.object(gates,'OUT',root/'gates.json'),patch.object(gates,'OUT_MD',root/'GATES.md'),patch.object(gates,'GATES',[definition]),patch.object(gates,'run_gate',return_value={'id':'fixture','result':'PASS','exit_code':0,'reported':'PASS','detail':'fixture','artifact_exists':True}),patch('sys.argv',['gates.py','--json']):
    self.assertEqual(gates.main(),0)
    machine=json.loads((root/'gates.json').read_text(encoding='utf-8'));document=(root/'GATES.md').read_text(encoding='utf-8')
    self.assertEqual(machine['result'],'PASS');self.assertIn('结果 **PASS**',document);self.assertNotIn('PENDING',document)
if __name__=='__main__':unittest.main()
