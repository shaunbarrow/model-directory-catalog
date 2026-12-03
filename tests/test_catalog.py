import hashlib,http.client,json,os,struct,sys,tempfile,threading,time,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import catalog
from scripts.make_demo import create_demo
class ScanTests(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def test_duplicates_nested_variants_and_source_integrity(self):
  create_demo(self.root);before={p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()};r=catalog.scan_directory(self.root);m=[x for x in r['entries'] if x['kind']=='model'];self.assertEqual(len(m),7);self.assertEqual(len({x['id'] for x in m}),7);self.assertNotEqual(next(x['id'] for x in m if x['path']=='Cube.stl'),next(x['id'] for x in m if x['path']=='copies/Cube-copy.stl'));self.assertEqual(before,{p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()})
 def test_binary_stl_metadata_preview_unicode(self):
  f=self.root/'Résumé 🐉';f.mkdir();(f/'shape.stl').write_bytes(b' '*80+struct.pack('<I',2)+b'\0'*100);(f/'shape.png').write_bytes(b'preview');(f/'metadata.json').write_text(json.dumps({'name':'Demo shape','id':'synthetic-id','secret':'not exposed'}));r=catalog.scan_directory(self.root);m=next(x for x in r['entries'] if x['kind']=='model');self.assertEqual(m['triangles'],2);self.assertEqual(m['title'],'Demo shape');self.assertIsNotNone(m['preview_id']);self.assertEqual(m['source_id'],'synthetic-id');self.assertNotIn('secret',m)
 def test_bounded_metadata_inheritance(self):
  (self.root/'metadata.json').write_text('{"name":"Parent model"}');f=self.root/'stl'/'variant';f.mkdir(parents=True);(f/'mesh.stl').write_bytes(b'solid demo\nendsolid');self.assertEqual(catalog.scan_directory(self.root)['entries'][0]['title'],'Parent model')
 def test_invalid_metadata_and_unrelated_files(self):
  (self.root/'metadata.json').write_text('{broken');(self.root/'secret.env').write_text('not cataloged');(self.root/'x.blend').write_bytes(b'example');r=catalog.scan_directory(self.root);self.assertEqual(len(r['entries']),1);self.assertFalse(r['entries'][0]['previewable'])
 @unittest.skipIf(os.name=='nt','Windows symlinks require privileges')
 def test_symlink_escape_and_loop(self):
  with tempfile.TemporaryDirectory() as external:
   out=Path(external)/'outside.stl';out.write_text('outside');(self.root/'escape.stl').symlink_to(out);(self.root/'loop').symlink_to(self.root,target_is_directory=True);self.assertEqual(catalog.scan_directory(self.root)['entries'],[])
   with self.assertRaises(ValueError):catalog.contained(self.root,self.root/'escape.stl')
 def test_cancellation(self):create_demo(self.root);self.assertIsNone(catalog.scan_directory(self.root,cancelled=lambda:True))
class HttpTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);create_demo(self.root);self.binary=b' '*80+struct.pack('<I',1)+b'\0'*50;(self.root/'binary.stl').write_bytes(self.binary);self.state=catalog.Catalog();self.state.start_scan(self.root);self.wait_scan();self.server=catalog.make_server('127.0.0.1',0,self.state);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
 def wait_scan(self):
  end=time.monotonic()+5
  while self.state.status()['scanning'] and time.monotonic()<end:time.sleep(.01)
  self.assertIsNone(self.state.status()['error'])
 def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()
 def request(self,path,method='GET',body=None,headers=None):
  h={**(headers or {})}
  if body is not None:body=json.dumps(body).encode();h.setdefault('Content-Type','application/json');h.setdefault('X-Catalog-Token',self.state.token)
  c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5);c.request(method,path,body,h);r=c.getresponse();b=r.read();answer=(r.status,dict(r.headers),b);c.close();return answer
 def items(self,**q):
  from urllib.parse import urlencode
  s,h,b=self.request('/api/catalog?'+urlencode(q));self.assertEqual(s,200);return json.loads(b)
 def test_pagination_filters_and_duplicates(self):
  a=self.items(limit=2);self.assertEqual(a['total'],8);self.assertEqual(len(a['items']),2);self.assertEqual(self.items(type='STL')['total'],3);self.assertEqual(self.items(folder='copies')['total'],1);self.assertEqual(self.items(kind='image')['total'],1);self.assertEqual(self.items(q='pyramid')['total'],2)
 def test_ranges_and_head(self):
  x=next(x for x in self.items(limit=100)['items'] if x['name']=='binary.stl');p='/api/download?id='+x['id'];s,h,b=self.request(p,headers={'Range':'bytes=0-83'});self.assertEqual(s,206);self.assertEqual(b,self.binary[:84]);self.assertEqual(h['Content-Range'],'bytes 0-83/134');self.assertIn('attachment',h['Content-Disposition']);s,h,b=self.request(p,method='HEAD');self.assertEqual(s,200);self.assertEqual(h['Content-Length'],'134');self.assertEqual(b,b'');s,h,b=self.request(p,headers={'Range':'bytes=-10'});self.assertEqual(s,206);self.assertEqual(b,self.binary[-10:])
  for v in ['bytes=999-','bytes=2-1','bytes=0-1,4-5','bytes=-0']:self.assertEqual(self.request(p,headers={'Range':v})[0],416)
 def test_unindexed_and_traversal(self):
  (self.root/'secret.txt').write_text('not a model')
  for p in ['/api/file?id=../../secret.txt','/../catalog.py','/api/resource/bad/secret.txt','/catalog.py']:self.assertNotEqual(self.request(p)[0],200)
 def test_resources_are_scoped(self):
  m=next(x for x in self.items(limit=100)['items'] if x['ext']=='GLTF');self.assertEqual(self.request('/api/resource/'+m['id']+'/mesh.bin')[0],200);self.assertNotEqual(self.request('/api/resource/'+m['id']+'/..%2F..%2Fsecret.env')[0],200);self.assertNotEqual(self.request('/api/resource/'+m['id']+'/..%2Fmetadata.json')[0],200)
 def test_mutations_origin_and_host(self):
  self.assertEqual(self.request('/api/scan','POST',{'path':str(self.root)},headers={'Origin':'http://foreign.example'})[0],403);self.assertEqual(self.request('/api/scan','POST',{'path':str(self.root)},headers={'X-Catalog-Token':'bad'})[0],403);self.assertEqual(self.request('/api/file','DELETE')[0],405);self.assertEqual(self.request('/api/status',headers={'Host':'foreign.example:'+str(self.server.server_port)})[0],403)
 def test_rescan(self):
  old=next(x for x in self.items(limit=100)['items'] if x['name']=='binary.stl');(self.root/'binary.stl').unlink();(self.root/'new.obj').write_text('v 0 0 0');self.assertEqual(self.request('/api/rescan','POST',{})[0],202);self.wait_scan();self.assertEqual(self.items()['total'],8);self.assertEqual(self.request('/api/file?id='+old['id'])[0],404)
 def test_locked_root(self):
  self.state.locked=True;self.assertEqual(self.request('/api/scan','POST',{'path':str(self.root)})[0],403);self.assertEqual(self.request('/api/browse')[0],403);self.assertEqual(self.request('/api/rescan','POST',{})[0],202);self.wait_scan()
 def test_root_switch_forgets_old_index(self):
  old=self.items()['items'][0]['id'];f=self.root/'empty';f.mkdir();self.assertEqual(self.request('/api/scan','POST',{'path':str(f)})[0],202);self.wait_scan();self.assertEqual(self.items()['total'],0);self.assertEqual(self.request('/api/file?id='+old)[0],404)
 @unittest.skipIf(os.name=='nt','Windows symlinks require privileges')
 def test_symlink_replacement_after_scan(self):
  x=next(x for x in self.items(limit=100)['items'] if x['name']=='binary.stl')
  with tempfile.TemporaryDirectory() as external:
   out=Path(external)/'outside.stl';out.write_text('outside');(self.root/'binary.stl').unlink();(self.root/'binary.stl').symlink_to(out);self.assertNotEqual(self.request('/api/file?id='+x['id'])[0],200)
class PackagingTests(unittest.TestCase):
 def test_only_allowlisted_code_and_fresh_synthetic_demo_are_packaged(self):
  from unittest.mock import patch
  import zipfile
  from scripts import package_release
  with tempfile.TemporaryDirectory() as temporary:
   fake=Path(temporary)/'source';fake.mkdir()
   for name in package_release.FILES:
    p=fake/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('synthetic test source')
   (fake/'package.json').write_text('{"version":"0.1.0"}')
   (fake/'demo').mkdir();(fake/'demo'/'private-model.stl').write_text('PRIVATE-SENTINEL')
   (fake/'.env').write_text('PRIVATE-SENTINEL')
   with patch.object(package_release,'ROOT',fake):archive=package_release.package(Path(temporary)/'out')
   with zipfile.ZipFile(archive) as z:
    self.assertFalse(any('private-model' in n or n.endswith('/.env') for n in z.namelist()))
    self.assertIn('model-directory-catalog/demo/Cube.stl',z.namelist())
    self.assertFalse(any(b'PRIVATE-SENTINEL' in z.read(n) for n in z.namelist()))
if __name__=='__main__':unittest.main()
