"""Open an indexed local model in Bambu Studio. Never slice or start a print."""
from pathlib import Path
import subprocess
import sys
from local_trash import safe, fingerprint

SUPPORTED = {'.stl', '.3mf', '.obj', '.step', '.stp', '.amf'}
BUNDLE = 'com.bambulab.bambu-studio'


def application():
    if sys.platform == 'darwin':
        for folder in [Path('/Applications'), Path.home()/'Applications']:
            if (folder/'BambuStudio.app').is_dir():
                return ['/usr/bin/open', '-n', '-b', BUNDLE]
    return None


def status():
    return {'available': application() is not None, 'formats': sorted(x[1:].upper() for x in SUPPORTED),
            'message': 'Opens on the computer running this catalog. No slicing or printing is started.'}


def open_entry(root, entries, ident):
    entry = next((x for x in entries if x['id'] == ident and x['kind'] == 'model'), None)
    if not entry:
        raise ValueError('This model is no longer in the current scan. Scan again.')
    if Path(entry['path']).suffix.lower() not in SUPPORTED:
        raise ValueError('Open an STL, 3MF, OBJ, STEP, STP or AMF file in Bambu Studio.')
    command = application()
    if not command:
        raise ValueError('Bambu Studio was not found on the computer running this catalog.')
    path = safe(root, entry['path'])
    before = fingerprint(path)
    if before[2:] != [entry['bytes'], entry['mtime_ns']]:
        raise ValueError('This file changed since the scan. Scan again before opening it.')
    try:
        result = subprocess.run(command + [str(path)], capture_output=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('Bambu Studio could not be opened. Check the installation and try again.')
    if result.returncode:
        raise ValueError('Bambu Studio could not open the file. Check Studio for a dialog, then try again.')
    return {'opened': True, 'id': entry['id'], 'application': 'Bambu Studio', 'printing_started': False}
