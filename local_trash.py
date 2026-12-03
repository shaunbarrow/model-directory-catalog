"""Recoverable, same-volume file Trash. No permanent deletion operation."""
import json
import os
from pathlib import Path
import secrets
import stat
import time

TRASH = '.model-catalog-trash'


def safe(root, relative, exists=True):
    p = Path(relative)
    if p.is_absolute() or not p.parts or any(x in ('..', TRASH) for x in p.parts):
        raise ValueError('Invalid model path.')
    current = root
    for part in p.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Symbolic links are not allowed for file moves.')
    current.resolve(strict=exists).relative_to(root)
    return current


def fingerprint(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode):
        raise ValueError('Only ordinary model files can be moved.')
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns]


class LocalTrash:
    def __init__(self):
        self.plans = {}

    def control(self, root, create=False):
        base = root / TRASH
        for p in [base, base / 'items', base / 'records']:
            if p.is_symlink() or (p.exists() and not p.is_dir()):
                raise ValueError('Trash location is not a regular directory.')
            if create:
                p.mkdir(exist_ok=True)
        return base

    def rows(self, root):
        base = self.control(root)
        rows = []
        if not (base / 'records').exists():
            return rows
        for p in sorted((base / 'records').glob('*.json')):
            if p.is_symlink() or p.stat().st_size > 65536:
                continue
            try:
                record = json.loads(p.read_text(encoding='utf-8'))
                ident = record['trash_id']
                if not isinstance(ident, str) or len(ident) != 32 or any(c not in '0123456789abcdef' for c in ident) or p.stem != ident:
                    continue
                original = safe(root, record['entry']['path'], exists=False)
                payload = base / 'items' / ident
                if payload.exists() and not payload.is_symlink():
                    fingerprint(payload)
                    rows.append({**record['entry'], 'trash_id': ident, 'trashed_at': record['trashed_at'],
                                 'restore_conflict': original.exists()})
            except (ValueError, OSError, KeyError, TypeError):
                continue
        return rows

    def preview(self, root, entries, action, ids, version, client):
        if action not in ('trash', 'restore') or not isinstance(ids, list) or not 1 <= len(ids) <= 100 or any(not isinstance(x, str) for x in ids) or len(set(ids)) != len(ids):
            raise ValueError('Select between 1 and 100 different model files.')
        base = self.control(root)
        available = {x['id']: x for x in entries if x['kind'] == 'model'} if action == 'trash' else {x['trash_id']: x for x in self.rows(root)}
        rows = []
        for ident in ids:
            if ident not in available:
                raise ValueError('A selected file is unavailable. Scan again.')
            entry = available[ident]
            source = safe(root, entry['path']) if action == 'trash' else base / 'items' / ident
            destination = None if action == 'trash' else safe(root, entry['path'], exists=False)
            if destination and destination.exists():
                raise ValueError('Restore blocked: a file already exists at ' + entry['path'])
            rows.append({'entry': dict(entry), 'fingerprint': fingerprint(source)})
        token = secrets.token_urlsafe(32)
        self.plans = {k: v for k, v in self.plans.items() if v['expires'] > time.monotonic()}
        if len(self.plans) >= 100:
            raise ValueError('Too many pending reviews. Wait a few minutes.')
        self.plans[token] = {'root': root, 'rows': rows, 'action': action, 'version': version, 'client': client, 'expires': time.monotonic() + 300}
        return {'preview_token': token, 'action': action, 'entries': [x['entry'] for x in rows],
                'scope': 'Only the listed model files move. Shared previews, textures, metadata and other files stay in place. Nothing changes in Meshy or any cloud account.'}

    def commit(self, root, token, confirm, version, client):
        if confirm is not True or not isinstance(token, str):
            raise ValueError('Review and confirm the exact file list first.')
        plan = self.plans.pop(token, None)
        if not plan or plan['expires'] <= time.monotonic() or plan['root'] != root or plan['version'] != version or plan['client'] != client:
            raise ValueError('This review expired or the folder changed. Review again.')
        action = plan['action']
        base = self.control(root)
        # Preflight the entire batch before creating any folders or moving files.
        for row in plan['rows']:
            entry = row['entry']
            source = safe(root, entry['path']) if action == 'trash' else base / 'items' / entry['trash_id']
            if fingerprint(source) != row['fingerprint']:
                raise ValueError('A reviewed file changed. Scan and review again.')
            if action == 'restore' and safe(root, entry['path'], exists=False).exists():
                raise ValueError('Restore blocked: the original path already exists.')
        base = self.control(root, create=True)
        moved, failed, warnings = [], [], []
        for row in plan['rows']:
            entry = row['entry']
            ident = secrets.token_hex(16) if action == 'trash' else entry['trash_id']
            source = safe(root, entry['path']) if action == 'trash' else base / 'items' / ident
            destination = base / 'items' / ident if action == 'trash' else safe(root, entry['path'], exists=False)
            try:
                if fingerprint(source) != row['fingerprint']:
                    raise ValueError('The file changed after review.')
                if action == 'trash':
                    record = {'trash_id': ident, 'entry': entry, 'trashed_at': time.time()}
                    with (base / 'records' / (ident + '.json')).open('x', encoding='utf-8') as f:
                        json.dump(record, f); f.flush(); os.fsync(f.fileno())
                else:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    safe(root, entry['path'], exists=False)
                # Hard-link + unlink guarantees no destination overwrite on all platforms.
                # Both names briefly exist; journal + conflict checks make that recoverable.
                os.link(source, destination, follow_symlinks=False)
                if fingerprint(destination) != row['fingerprint']:
                    raise ValueError('The source changed during the move. Both names have been retained.')
                source.unlink()
                moved.append(entry['id'] if action == 'trash' else ident)
            except (OSError, ValueError) as error:
                failed.append({'id': entry['id'], 'path': entry['path'], 'error': str(error)[:200]})
        return {'action': action, 'moved': moved, 'failed': failed, 'warnings': warnings, 'recoverable': True}
