import json,os,sys,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import catalog
from catalog_features import normalized_name,visual_groups
from local_trash import LocalTrash,TRASH
import test_catalog as base

class FeatureTests(unittest.TestCase):
 setUp=base.HttpTests.setUp
 tearDown=base.HttpTests.tearDown
 wait_scan=base.HttpTests.wait_scan
 request=base.HttpTests.request
 items=base.HttpTests.items
 def plan(self,ids=None,action='trash'):
  if ids is None:ids=[x['id'] for x in self.items(limit=120)['items'] if x['name']=='binary.stl']
  s,h,b=self.request('/api/trash/preview','POST',{'action':action,'ids':ids},self.headers())
  self.assertEqual(s,200,b);return json.loads(b)
 def headers(self):return {'Origin':'http://127.0.0.1:'+str(self.server.server_port)}
 def commit(self,plan):
  s,h,b=self.request('/api/trash/commit','POST',{'preview_token':plan['preview_token'],'confirm':True},self.headers());self.wait_scan();return s,json.loads(b)
 def trash(self):
  s,h,b=self.request('/api/trash');self.assertEqual(s,200);return json.loads(b)['items']
 def test_preview_cancel_no_mutations(self):
  p=self.plan();self.assertEqual(len(p['entries']),1);self.assertFalse((self.root/TRASH).exists())
  self.assertEqual(self.request('/api/trash/commit','POST',{'preview_token':p['preview_token'],'confirm':False},self.headers())[0],400)
  self.assertFalse((self.root/TRASH).exists());self.assertEqual(self.trash(),[])
 def test_move_restart_restore_preserves_bytes(self):
  p=self.plan();entry=p['entries'][0];self.assertEqual(self.commit(p)[0],200);self.assertFalse((self.root/entry['path']).exists());self.assertEqual(self.items()['total'],7)
  rows=self.trash();self.assertEqual(len(rows),1);self.assertEqual((self.root/TRASH/'items'/rows[0]['trash_id']).read_bytes(),self.binary)
  self.state.trash=LocalTrash();restore=self.plan([rows[0]['trash_id']],'restore');self.assertEqual(self.commit(restore)[0],200);self.assertEqual((self.root/entry['path']).read_bytes(),self.binary);self.assertEqual(self.trash(),[]);self.assertEqual(self.items()['total'],8)
 def test_expiry_changed_file_and_replay(self):
  p=self.plan();self.state.trash.plans[p['preview_token']]['expires']=0;self.assertEqual(self.commit(p)[0],400)
  p=self.plan();(self.root/'binary.stl').write_bytes(b'changed');self.assertEqual(self.commit(p)[0],400);self.assertFalse((self.root/TRASH).exists())
  self.state.start_scan(self.root);self.wait_scan();p=self.plan();self.assertEqual(self.commit(p)[0],200);self.assertEqual(self.commit(p)[0],400)
 def test_restore_conflict_never_overwrites(self):
  p=self.plan();self.commit(p);(self.root/'binary.stl').write_bytes(b'new-file');row=self.trash()[0];self.assertTrue(row['restore_conflict'])
  self.assertEqual(self.request('/api/trash/preview','POST',{'action':'restore','ids':[row['trash_id']]},self.headers())[0],400);self.assertEqual((self.root/'binary.stl').read_bytes(),b'new-file');self.assertTrue((self.root/TRASH/'items'/row['trash_id']).exists())
 def test_partial_failure_reports_preserved_files(self):
  ids=[x['id'] for x in self.items(limit=120)['items'] if x['ext']=='STL'];link=os.link
  def fail(src,dst,**kwargs):
   if Path(src).name=='binary.stl':raise OSError('Simulated cross-volume error')
   return link(src,dst,**kwargs)
  with patch('local_trash.os.link',side_effect=fail):s,result=self.commit(self.plan(ids))
  self.assertEqual(s,200);self.assertEqual(len(result['moved']),2);self.assertEqual(len(result['failed']),1);self.assertEqual((self.root/'binary.stl').read_bytes(),self.binary);self.assertEqual(len(self.trash()),2)
 def test_invalid_ids_origin_token_and_read_only_trash(self):
  ident=self.plan()['entries'][0]['id']
  for ids in [[],[ident,ident],['../outside'],['x']*101,[None]]:self.assertEqual(self.request('/api/trash/preview','POST',{'action':'trash','ids':ids},self.headers())[0],400)
  body={'action':'trash','ids':[ident]}
  self.assertEqual(self.request('/api/trash/preview','POST',body,{'Origin':'http://foreign.invalid'})[0],403)
  self.assertEqual(self.request('/api/trash/preview','POST',body,{**self.headers(),'X-Catalog-Token':'bad'})[0],403)
  self.assertEqual(self.request('/api/trash/preview','POST',body)[0],403)
  self.state.read_only=True;self.assertEqual(self.request('/api/trash/preview','POST',body,self.headers())[0],403);self.assertFalse((self.root/TRASH).exists())
 def test_root_change_invalidates_review(self):
  p=self.plan();empty=self.root/'empty';empty.mkdir();self.state.start_scan(empty);self.wait_scan();self.assertEqual(self.commit(p)[0],400);self.assertTrue((self.root/'binary.stl').exists())
 @unittest.skipIf(os.name=='nt','Windows symlink privileges vary')
 def test_symlink_control_and_source_cannot_escape(self):
  p=self.plan();(self.root/'binary.stl').unlink();(self.root/'binary.stl').symlink_to(self.root/'Cube.stl');self.assertEqual(self.commit(p)[0],400)
  with tempfile.TemporaryDirectory() as outside:
   (self.root/TRASH).symlink_to(outside,target_is_directory=True)
   self.assertEqual(self.request('/api/trash/preview','POST',{'action':'trash','ids':[x['id'] for x in self.items()['items'] if x['name']=='Cube.stl']},self.headers())[0],400);self.assertEqual(list(Path(outside).iterdir()),[])
 def test_exact_file_review_preserves_originals(self):
  self.assertEqual(self.request('/api/review/exact','POST',{})[0],202)
  end=time.monotonic()+5
  while self.state.review['running'] and time.monotonic()<end:time.sleep(.01)
  rows=self.items(review='exact_group')['items'];self.assertGreaterEqual(len(rows),2);self.assertEqual(len({x['exact_group'] for x in rows}),1);self.assertTrue((self.root/'Cube.stl').exists())
 def test_categories_names_sort_and_prompts(self):
  self.assertEqual(normalized_name('The Dragon Pot Designs'),normalized_name('Dragon Pot design'))
  (self.root/'Dragon Pot design.obj').write_text('v 0 0 0');(self.root/'Dragon Pot designs.obj').write_text('v 0 0 1');self.state.start_scan(self.root);self.wait_scan()
  rows=self.items(category='pots',review='name_group',sort='name')['items'];self.assertEqual(len(rows),2);self.assertEqual(len({x['name_group'] for x in rows}),1)
 def test_visual_review_stale_and_pairwise(self):
  (self.root/'preview.jpg').write_bytes(b'synthetic-preview');self.state.start_scan(self.root);self.wait_scan();rows=[x for x in self.items(limit=120)['items'] if x['preview_id']]
  signatures=[{'id':x['id'],'hash':'1234567812345678','ratio':1} for x in rows]
  s,h,b=self.request('/api/review/visual','POST',{'version':self.state.generation,'signatures':signatures});self.assertEqual(s,200,b);self.assertGreaterEqual(json.loads(b)['groups'],1)
  self.assertEqual(self.request('/api/review/visual','POST',{'version':-1,'signatures':signatures})[0],409)
  self.assertEqual(visual_groups([('a',0,1),('b',0,2)]),{});self.assertEqual(visual_groups([('a',0,1),('b',2**64-1,1)]),{})
 def test_reserved_trash_excluded_scan(self):
  self.commit(self.plan());result=catalog.scan_directory(self.root);self.assertFalse(any(TRASH in x['path'] for x in result['entries']))
  with self.assertRaises(ValueError):self.state.start_scan(self.root/TRASH)
  self.assertEqual(self.request('/api/file?id='+catalog.file_id('binary.stl'))[0],404)

if __name__=='__main__':unittest.main()
