import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import studio_launch
import test_catalog as base
from scripts.install_mac_launcher import resolve_model


class StudioHttpTests(unittest.TestCase):
 setUp=base.HttpTests.setUp
 tearDown=base.HttpTests.tearDown
 wait_scan=base.HttpTests.wait_scan
 request=base.HttpTests.request
 items=base.HttpTests.items
 def headers(self):return {'Origin':'http://127.0.0.1:'+str(self.server.server_port)}
 def test_open_exact_indexed_model_no_shell_or_print(self):
  entry=next(x for x in self.items(limit=120)['items'] if x['name']=='binary.stl')
  with patch('studio_launch.application',return_value=['/usr/bin/open','-n','-b',studio_launch.BUNDLE]),patch('studio_launch.subprocess.run') as run:
   run.return_value.returncode=0
   s,h,b=self.request('/api/studio/open','POST',{'id':entry['id']},self.headers())
   self.assertEqual(s,200,b);self.assertFalse(json.loads(b)['printing_started'])
   command=run.call_args.args[0];self.assertEqual(command[:4],['/usr/bin/open','-n','-b',studio_launch.BUNDLE]);self.assertEqual(Path(command[-1]),(self.root/'binary.stl').resolve());self.assertNotIn('shell',run.call_args.kwargs)
   self.assertEqual((self.root/'binary.stl').read_bytes(),self.binary)
 def test_invalid_format_path_changed_file_and_origin(self):
  rows=self.items(limit=120)['items'];entry=next(x for x in rows if x['name']=='binary.stl');gltf=next(x for x in rows if x['ext']=='GLTF')
  with patch('studio_launch.subprocess.run') as run:
   for body in [{'path':str(self.root/'binary.stl')},{'id':'../../arbitrary.stl'},{'id':gltf['id']}]:self.assertEqual(self.request('/api/studio/open','POST',body,self.headers())[0],400)
   self.assertEqual(self.request('/api/studio/open','POST',{'id':entry['id']})[0],403)
   self.assertEqual(self.request('/api/studio/open','POST',{'id':entry['id']},{'Origin':'http://foreign.invalid'})[0],403)
   with patch('studio_launch.application',return_value=['/usr/bin/open']):
    (self.root/'binary.stl').write_bytes(b'changed');self.assertEqual(self.request('/api/studio/open','POST',{'id':entry['id']},self.headers())[0],400)
   run.assert_not_called()
 def test_missing_app_and_launch_failure_reported(self):
  entry=next(x for x in self.items(limit=120)['items'] if x['name']=='binary.stl')
  with patch('studio_launch.application',return_value=None):self.assertEqual(self.request('/api/studio/open','POST',{'id':entry['id']},self.headers())[0],400)
  with patch('studio_launch.application',return_value=['/usr/bin/open']),patch('studio_launch.subprocess.run') as run:
   run.return_value.returncode=1;self.assertEqual(self.request('/api/studio/open','POST',{'id':entry['id']},self.headers())[0],400)


class MacLauncherTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name).resolve();self.ident='00000000-0000-0000-0000-000000000001';self.path=self.root/'models'/self.ident/'original.stl';self.path.parent.mkdir(parents=True);self.path.write_bytes(b'synthetic original');(self.root/'visual-catalog').mkdir();self.manifest=self.root/'visual-catalog/ipad-catalog.json';self.save('models/'+self.ident+'/original.stl')
 def tearDown(self):self.temp.cleanup()
 def save(self,path):self.manifest.write_text(json.dumps([{'id':self.ident,'stlFile':path}]))
 def test_known_id_only_resolves_original(self):self.assertEqual(resolve_model(self.root,'modelcatalog://bambu/'+self.ident),self.path)
 def test_arbitrary_urls_paths_and_arguments_refused(self):
  for url in ['https://example.invalid/model.stl','modelcatalog://bambu/../../etc/passwd','modelcatalog://bambu/'+self.ident+'?command=print','modelcatalog://print/'+self.ident,'modelcatalog://bambu/00000000-0000-0000-0000-000000000002']:
   with self.assertRaises(ValueError):resolve_model(self.root,url)
  for path in ['/tmp/other.stl','models/'+self.ident+'/../../other.stl','models/'+self.ident+'/run.py']:
   self.save(path)
   with self.assertRaises(ValueError):resolve_model(self.root,'modelcatalog://bambu/'+self.ident)
 @unittest.skipIf(sys.platform=='win32','Windows symlink privileges vary')
 def test_symlink_and_trashed_original_refused(self):
  self.path.unlink();outside=self.root/'outside.stl';outside.write_bytes(b'outside');self.path.symlink_to(outside)
  with self.assertRaises(ValueError):resolve_model(self.root,'modelcatalog://bambu/'+self.ident)
  self.path.unlink()
  with self.assertRaises(FileNotFoundError):resolve_model(self.root,'modelcatalog://bambu/'+self.ident)

if __name__=='__main__':unittest.main()
