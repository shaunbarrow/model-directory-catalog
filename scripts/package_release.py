"""Build a release from explicit app files and a fresh synthetic demo only."""
from pathlib import Path
import argparse,hashlib,json,sys,tempfile,zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.make_demo import create_demo
FILES=['catalog.py','studio_launch.py','scripts/install_mac_launcher.py','tests/test_studio.py','catalog_features.py','local_trash.py','compose.trash.yaml','tests/test_features.py','README.md','LICENSE','THIRD_PARTY_NOTICES.txt','Start-Windows.bat','Start-Mac.command','start-linux.sh','Dockerfile','compose.yaml','.dockerignore','.gitignore','package.json','package-lock.json','src/viewer.js','web/index.html','web/style.css','web/app.js','web/viewer.bundle.js','web/viewer.bundle.js.LEGAL.txt','scripts/make_demo.py','scripts/package_release.py','tests/test_catalog.py','.github/workflows/checks.yml','.github/workflows/release.yml']
def package(destination=None):
 version=json.loads((ROOT/'package.json').read_text())['version']
 target=Path(destination) if destination else ROOT/'releases';target.mkdir(parents=True,exist_ok=True)
 archive=target/('model-directory-catalog-v'+version+'.zip');prefix='model-directory-catalog/'
 for name in FILES:
  if not (ROOT/name).is_file():raise RuntimeError('Missing release file: '+name)
 with tempfile.TemporaryDirectory() as temporary,zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
  for name in FILES:
   info=zipfile.ZipInfo(prefix+name);info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=(0o100755 if name in ['catalog.py','Start-Mac.command','start-linux.sh'] else 0o100644)<<16;info.create_system=3;z.writestr(info,(ROOT/name).read_bytes())
  demo=create_demo(Path(temporary)/'demo')
  for p in sorted(demo.rglob('*')):
   if p.is_file():z.writestr(prefix+'demo/'+p.relative_to(demo).as_posix(),p.read_bytes())
 digest=hashlib.sha256(archive.read_bytes()).hexdigest();(target/'SHA256SUMS.txt').write_text(digest+'  '+archive.name+'\n')
 print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'sha256':digest}))
 return archive
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--output');args=parser.parse_args();package(args.output)
