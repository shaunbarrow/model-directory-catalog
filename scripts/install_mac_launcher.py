"""Install an optional URL handler for a catalog hosted on another computer.

The handler accepts only IDs in the chosen archive inventory, never arbitrary
paths, commands or network download URLs. Requires Python 3.9+ and Bambu Studio.
"""
from pathlib import Path
import argparse
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

UUID = re.compile(r'^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$')


def resolve_model(root, url):
    parsed = urlsplit(url)
    ident = parsed.path.strip('/')
    if parsed.scheme != 'modelcatalog' or parsed.netloc != 'bambu' or parsed.query or parsed.fragment or not UUID.fullmatch(ident):
        raise ValueError('This is not a valid Model Catalog model link.')
    root = Path(root).expanduser().resolve(strict=True)
    inventory = root/'visual-catalog/ipad-catalog.json'
    if inventory.is_symlink() or inventory.stat().st_size > 16*1024*1024:
        raise ValueError('The archive inventory is unavailable.')
    inventory.resolve(strict=True).relative_to(root)
    rows = json.loads(inventory.read_text(encoding='utf-8'))
    entry = next((x for x in rows if x.get('id') == ident), None)
    relative = entry.get('stlFile') if entry else None
    if not isinstance(relative, str):
        raise ValueError('This entry has no local STL.')
    p = Path(relative)
    if p.is_absolute() or p.parts[:2] != ('models', ident) or '..' in p.parts or p.suffix.lower() != '.stl':
        raise ValueError('The archive STL path is invalid.')
    path = root
    for part in p.parts:
        path = path/part
        if path.is_symlink():
            raise ValueError('Symbolic links cannot be used for this model handoff.')
    path.resolve(strict=True).relative_to(root)
    if not path.is_file():
        raise ValueError('The original STL is unavailable. Mount the model share, or restore it from Trash.')
    return path


def launch(config, url):
    path = resolve_model(json.loads(Path(config).read_text())['root'], url)
    result = subprocess.run(['/usr/bin/open', '-n', '-b', 'com.bambulab.bambu-studio', str(path)], capture_output=True, timeout=15)
    if result.returncode:
        raise ValueError('Bambu Studio could not open the file. Check that it is installed.')


def install(root, destination):
    if sys.platform != 'darwin':
        raise ValueError('This optional launcher is for macOS.')
    root = Path(root).expanduser().resolve(strict=True)
    rows = json.loads((root/'visual-catalog/ipad-catalog.json').read_text(encoding='utf-8'))
    if not isinstance(rows, list) or not any(isinstance(x, dict) and x.get('stlFile') for x in rows):
        raise ValueError('Choose the raw archive containing visual-catalog/ipad-catalog.json.')
    app = Path(destination).expanduser().absolute()
    if app.exists():
        raise ValueError('The launcher destination already exists. Choose a new destination.')
    app.parent.mkdir(parents=True, exist_ok=True)
    resources = app/'Contents/Resources'
    helper = resources/'studio_launcher.py'
    config = resources/'archive.json'
    command = ' '.join(shlex.quote(str(x)) for x in [Path(sys.executable).resolve(), helper, '--config', config, '--open-url']) + ' '
    source = 'on open location incomingURL\ntry\ndo shell script '+json.dumps(command, ensure_ascii=False)+' & quoted form of incomingURL\non error errorMessage\ndisplay alert "Could not open the model" message errorMessage\nend try\nend open location\n'
    subprocess.run(['/usr/bin/osacompile', '-o', str(app), '-e', source], check=True, capture_output=True)
    resources.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(__file__, helper)
    config.write_text(json.dumps({'root':str(root)}), encoding='utf-8')
    os.chmod(config, 0o600)
    info = app/'Contents/Info.plist'
    data = plistlib.loads(info.read_bytes())
    data.update(CFBundleIdentifier='local.modeldirectorycatalog.launcher',CFBundleName='Model Catalog Launcher',CFBundleVersion='1',CFBundleURLTypes=[{'CFBundleURLName':'Model Catalog model handoff','CFBundleURLSchemes':['modelcatalog']}])
    info.write_bytes(plistlib.dumps(data))
    subprocess.run(['/usr/bin/codesign', '--force', '--deep', '--sign', '-', str(app)], check=True, capture_output=True)
    subprocess.run(['/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister', '-f', str(app)], check=True, capture_output=True)
    print('Installed Model Catalog Launcher. Keep this app in its installed location.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root')
    parser.add_argument('--destination', default=str(Path.home()/'Applications/Model Catalog Launcher.app'))
    parser.add_argument('--config')
    parser.add_argument('--open-url')
    args=parser.parse_args()
    try:
        if args.open_url and args.config:
            launch(args.config,args.open_url)
        elif args.root:
            install(args.root,args.destination)
        else:
            parser.error('Supply --root with the mounted raw archive directory.')
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as error:
        print(str(error),file=sys.stderr);sys.exit(1)

if __name__=='__main__':main()
