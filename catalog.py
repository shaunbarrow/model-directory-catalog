#!/usr/bin/env python3
"""Read-only directory catalog. Python 3.9+, no runtime packages required."""
import argparse
import hashlib
import ipaddress
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit, quote
import webbrowser
import zipfile

APP = Path(__file__).resolve().parent
MODELS = {'.stl', '.obj', '.glb', '.gltf', '.3mf', '.ply', '.fbx', '.meshy',
          '.blend', '.step', '.stp', '.iges', '.igs', '.3ds', '.dae', '.usd', '.usdz', '.amf'}
LIVE = {'.stl', '.obj', '.glb', '.gltf', '.3mf', '.ply', '.fbx'}
IMAGES = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif'}
RESOURCES = IMAGES | {'.bin', '.mtl', '.tga', '.ktx2', '.basis', '.hdr'}
MAX_SCAN = 250000
MAX_MODEL_PREVIEW = 256 * 1024 * 1024


def contained(root, candidate):
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root.resolve(strict=True))
        return resolved
    except (ValueError, OSError, RuntimeError):
        raise ValueError('The file is outside the chosen folder or is unavailable.')


def file_id(relative):
    # Paths, never content hashes: copies and variants get separate entries.
    return hashlib.sha256(relative.encode('utf-8', 'surrogatepass')).hexdigest()[:24]


def scan_directory(root, progress=lambda count: None, cancelled=lambda: False):
    root = Path(root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Choose an existing directory.')
    entries, errors, resources, visited, skipped = [], [], set(), 0, 0
    def on_error(error):
        errors.append({'path': str(Path(error.filename).relative_to(root)) if error.filename else '',
                       'error': 'Cannot read this directory.'})
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=on_error):
        linked_dirs = [d for d in dirs if Path(directory, d).is_symlink()]
        skipped += len(linked_dirs)
        dirs[:] = sorted([d for d in dirs if d not in linked_dirs], key=str.casefold)
        for name in sorted(files, key=str.casefold):
            if cancelled():
                return None
            visited += 1
            if visited > MAX_SCAN:
                raise ValueError('Scan exceeds 250,000 files. Choose a smaller directory.')
            if visited % 200 == 0:
                progress(visited)
            path = Path(directory, name)
            if path.is_symlink():
                skipped += 1
                continue
            ext = path.suffix.lower()
            if ext not in MODELS | IMAGES | RESOURCES:
                continue
            try:
                real = contained(root, path)
                stat = real.stat()
                if not real.is_file():
                    continue
                rel = path.relative_to(root).as_posix()
                if ext in RESOURCES:
                    resources.add(rel)
                if ext not in MODELS | IMAGES:
                    continue
                item = {'id': file_id(rel), 'name': name, 'title': path.stem,
                        'path': rel, 'folder': path.parent.relative_to(root).as_posix(),
                        'ext': ext[1:].upper(), 'kind': 'model' if ext in MODELS else 'image',
                        'bytes': stat.st_size, 'modified': datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                        'mtime_ns': stat.st_mtime_ns, 'previewable': ext in LIVE,
                        'triangles': None, 'preview_id': None, 'source_id': None}
                if ext == '.stl' and stat.st_size >= 84:
                    with real.open('rb') as source:
                        header = source.read(84)
                    count = struct.unpack('<I', header[80:84])[0]
                    if count > 0 and 84 + count * 50 == stat.st_size:
                        item['triangles'] = count
                if ext == '.3mf':
                    try:
                        with zipfile.ZipFile(real) as archive:
                            item['previewable'] = sum(x.file_size for x in archive.infolist()) <= MAX_MODEL_PREVIEW
                            if not item['previewable']:
                                item['preview_note'] = 'Expanded 3MF exceeds the 256 MB viewer limit. Download to open in your slicer.'
                    except (OSError, zipfile.BadZipFile):
                        item['previewable'] = False
                        item['preview_note'] = 'This 3MF archive could not be inspected.'
                entries.append(item)
            except (OSError, ValueError, struct.error) as error:
                errors.append({'path': str(path.relative_to(root)), 'error': str(error)[:160]})
    by_path = {x['path'].casefold(): x for x in entries}
    metadata_cache = {}
    def metadata(directory):
        if directory not in metadata_cache:
            data = {}
            candidate = directory / 'metadata.json'
            try:
                if not candidate.is_symlink() and candidate.is_file() and candidate.stat().st_size <= 1024 * 1024:
                    parsed = json.loads(contained(root, candidate).read_text(encoding='utf-8'))
                    if isinstance(parsed, dict):
                        data = parsed
            except (OSError, ValueError, UnicodeError):
                pass
            metadata_cache[directory] = data
        return metadata_cache[directory]
    for entry in entries:
        if entry['kind'] != 'model':
            continue
        file = root / entry['path']
        directory = file.parent
        meta = {}
        candidates = [directory / (file.stem + suffix) for suffix in ['.png', '.jpg', '.jpeg', '.webp', '_preview.png', '_thumb.png', '.avif']]
        for _ in range(5):
            found = metadata(directory)
            if found and not meta:
                meta = found
            for image in ['result__previewUrl.png', 'preview.png', 'preview.jpg', 'thumbnail.png', 'thumbnail.jpg', 'cover.png', 'cover.jpg']:
                candidates.append(directory / image)
            if directory == root:
                break
            directory = directory.parent
        for candidate in candidates:
            key = candidate.relative_to(root).as_posix().casefold()
            image = by_path.get(key)
            if image and image['kind'] == 'image':
                entry['preview_id'] = image['id']
                break
        title = meta.get('name') or meta.get('title')
        if isinstance(title, str) and title.strip():
            entry['title'] = title.strip()[:200]
        if isinstance(meta.get('id'), str):
            entry['source_id'] = meta['id'][:200]
        if isinstance(meta.get('phase'), str):
            entry['phase'] = meta['phase'][:40]
        if entry['bytes'] > MAX_MODEL_PREVIEW:
            entry['previewable'] = False
            entry['preview_note'] = 'This file exceeds the 256 MB viewer limit. Download it to open locally.'
    entries.sort(key=lambda x: x['path'].casefold())
    progress(visited)
    return {'root': root, 'entries': entries, 'index': {x['id']: x for x in entries},
            'resources': resources, 'errors': errors, 'visited': visited, 'skipped_symlinks': skipped}


class Catalog:
    def __init__(self, locked=False):
        self.lock = threading.RLock()
        self.token = secrets.token_urlsafe(32)
        self.locked = locked
        self.generation = 0
        self.scan_id = 0
        self.root = None
        self.result = None
        self.state = {'scanning': False, 'visited': 0, 'error': None, 'version': 0}

    def start_scan(self, folder):
        root = Path(folder).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Choose an existing directory.')
        with self.lock:
            self.scan_id += 1
            scan_id = self.scan_id
            self.root = root
            # Never serve previous-folder entries with a new folder root.
            self.result = None
            self.state = {'scanning': True, 'visited': 0, 'error': None, 'version': self.generation}
        def progress(n):
            with self.lock:
                if scan_id == self.scan_id:
                    self.state['visited'] = n
        def work():
            try:
                result = scan_directory(root, progress, lambda: scan_id != self.scan_id)
                with self.lock:
                    if scan_id == self.scan_id and result is not None:
                        self.result = result
                        self.generation += 1
                        self.state.update(scanning=False, error=None, version=self.generation)
            except Exception as error:
                with self.lock:
                    if scan_id == self.scan_id:
                        self.state.update(scanning=False, error=str(error)[:200])
        threading.Thread(target=work, daemon=True).start()

    def status(self):
        with self.lock:
            result = self.result
            entries = result['entries'] if result else []
            types = sorted({x['ext'] for x in entries if x['kind'] == 'model'})
            return {**self.state, 'root_name': self.root.name if self.root else None,
                    'models': sum(x['kind'] == 'model' for x in entries),
                    'images': sum(x['kind'] == 'image' for x in entries), 'types': types,
                    'errors': result['errors'] if result else [],
                    'skipped_symlinks': result['skipped_symlinks'] if result else 0,
                    'locked': self.locked}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'ModelDirectoryCatalog/0.1'

    @property
    def catalog(self):
        return self.server.catalog

    def log_message(self, message, *args):
        # Requests never log query strings, directory names, or file names.
        pass

    def local(self):
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False

    def valid_host(self):
        host = self.headers.get('Host', '')
        try:
            client = ipaddress.ip_address(self.client_address[0])
            if not client.is_loopback and (not self.server.lan or not client.is_private):
                return False
        except ValueError:
            return False
        try:
            parsed = urlsplit('http://' + host)
            if parsed.username or parsed.password or parsed.port != self.server.server_port:
                return False
            if parsed.hostname == 'localhost':
                return True
            address = ipaddress.ip_address(parsed.hostname or '')
            return address.is_loopback or (self.server.lan and address.is_private)
        except ValueError:
            return False

    def send_headers(self, status, content_type, length, extra=None):
        self.send_response(status)
        for key, value in {'Content-Type': content_type, 'Content-Length': str(length),
                           'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                           'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin',
                           'X-Frame-Options': 'DENY',
                           'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self' blob: data:; worker-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
                           **(extra or {})}.items():
            self.send_header(key, value)
        self.end_headers()

    def json(self, status, data):
        body = json.dumps(data, ensure_ascii=True).encode('utf-8')
        self.send_headers(status, 'application/json; charset=utf-8', len(body))
        if self.command != 'HEAD':
            self.wfile.write(body)

    def fail(self, status, message):
        self.json(status, {'error': message})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            if not self.valid_host():
                return self.fail(403, 'Use the localhost address or the server’s home-network IP address.')
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if url.path == '/api/session':
                return self.json(200, {'token': self.catalog.token, 'can_choose': self.local() and not self.catalog.locked})
            if url.path == '/api/status':
                return self.json(200, self.catalog.status())
            if url.path == '/api/browse':
                if not self.local() or self.catalog.locked:
                    return self.fail(403, 'Choose folders on the computer running the catalog.')
                folder = Path(query.get('path', [str(self.catalog.root or Path.home())])[0]).expanduser().resolve(strict=True)
                if not folder.is_dir():
                    return self.fail(400, 'Not a directory.')
                children = []
                with os.scandir(folder) as stream:
                    for item in stream:
                        if item.is_dir(follow_symlinks=False):
                            children.append({'name': item.name, 'path': str(Path(item.path))})
                return self.json(200, {'path': str(folder), 'parent': str(folder.parent), 'children': sorted(children, key=lambda x: x['name'].casefold())})
            if url.path == '/api/catalog':
                with self.catalog.lock:
                    result = self.catalog.result
                    entries = list(result['entries']) if result else []
                    root_name = self.catalog.root.name if self.catalog.root else None
                kind = query.get('kind', ['model'])[0]
                search = query.get('q', [''])[0][:300].casefold()
                extension = query.get('type', [''])[0].upper()
                folder = query.get('folder', [''])[0].casefold().strip('/')
                entries = [x for x in entries if x['kind'] == kind and
                           (not extension or x['ext'] == extension) and
                           (not search or search in (x['title'] + ' ' + x['path'] + ' ' + (x['source_id'] or '')).casefold()) and
                           (not folder or x['folder'].casefold() == folder or x['folder'].casefold().startswith(folder + '/'))]
                size = min(120, max(1, int(query.get('limit', ['48'])[0])))
                page = max(1, int(query.get('page', ['1'])[0]))
                return self.json(200, {'items': entries[(page-1)*size:page*size], 'total': len(entries),
                                       'page': page, 'limit': size, 'root_name': root_name,
                                       'version': self.catalog.generation})
            if url.path in ['/api/file', '/api/download']:
                file_id_value = query.get('id', [''])[0]
                with self.catalog.lock:
                    result = self.catalog.result
                    entry = result['index'].get(file_id_value) if result else None
                    root = result['root'] if result else None
                if not entry:
                    return self.fail(404, 'This file is not in the current scan.')
                file = contained(root, root / entry['path'])
                content_type = mimetypes.guess_type(file.name)[0] if entry['kind'] == 'image' else 'application/octet-stream'
                return self.send_file(file, content_type or 'application/octet-stream',
                                      entry['name'] if url.path == '/api/download' else None)
            if url.path.startswith('/api/resource/'):
                parts = url.path.split('/', 4)
                if len(parts) != 5:
                    return self.fail(404, 'Resource not found.')
                with self.catalog.lock:
                    result = self.catalog.result
                    entry = result['index'].get(parts[3]) if result else None
                if not entry or entry['kind'] != 'model':
                    return self.fail(404, 'Resource not found.')
                relative = unquote(parts[4])
                if len(relative) > 2000 or '\\' in relative or '\x00' in relative:
                    return self.fail(400, 'Invalid resource path.')
                target = contained(result['root'], result['root'] / Path(entry['path']).parent / relative)
                target_rel = target.relative_to(result['root']).as_posix()
                if target_rel not in result['resources'] or target.suffix.lower() not in RESOURCES:
                    return self.fail(404, 'This resource is not part of the current scan.')
                return self.send_file(target, mimetypes.guess_type(target.name)[0] or 'application/octet-stream')
            static = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css',
                      '/viewer.bundle.js': 'viewer.bundle.js', '/viewer.bundle.js.LEGAL.txt': 'viewer.bundle.js.LEGAL.txt'}
            if url.path not in static:
                return self.fail(404, 'Not found.')
            file = APP / 'web' / static[url.path]
            if not file.is_file():
                return self.fail(503, 'The 3D viewer is not built. Download the ready-to-run release ZIP, or run npm ci && npm run build.')
            return self.send_file(file, mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (ValueError, FileNotFoundError, PermissionError, NotADirectoryError):
            self.fail(400, 'The path or request is invalid, outside the scanned directory, or no longer available.')
        except OSError:
            self.fail(503, 'This file or folder is temporarily unavailable.')

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 1 or length > 8192:
                self.close_connection = True
                return self.fail(413, 'Invalid request size.')
            payload = self.rfile.read(length)
            if not self.valid_host() or self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                return self.fail(403, 'Use the catalog’s controls.')
            origin = self.headers.get('Origin')
            if origin and origin != 'http://' + self.headers.get('Host', ''):
                return self.fail(403, 'Cross-origin actions are not allowed.')
            if not secrets.compare_digest(self.headers.get('X-Catalog-Token', ''), self.catalog.token):
                return self.fail(403, 'Reload the catalog to refresh its session.')
            data = json.loads(payload)
            if not isinstance(data, dict):
                return self.fail(400, 'Invalid request.')
            if self.path == '/api/scan':
                if not self.local() or self.catalog.locked:
                    return self.fail(403, 'Choose folders on the computer running the catalog.')
                if set(data) != {'path'} or not isinstance(data['path'], str):
                    return self.fail(400, 'Enter a directory path.')
                self.catalog.start_scan(data['path'])
                return self.json(202, {'scanning': True})
            if self.path == '/api/rescan':
                if data or not self.catalog.root:
                    return self.fail(400, 'Choose a directory first.')
                self.catalog.start_scan(self.catalog.root)
                return self.json(202, {'scanning': True})
            return self.fail(404, 'Not found.')
        except (ValueError, OSError, UnicodeError):
            self.fail(400, 'Enter an existing, readable directory path.')

    def do_DELETE(self):
        self.fail(405, 'This catalog is read-only.')

    do_PUT = do_DELETE
    do_PATCH = do_DELETE

    def send_file(self, path, content_type, download=None):
        with path.open('rb') as source:
            stat = os.fstat(source.fileno())
            size = stat.st_size
            start, end, status = 0, size - 1, 200
            extra = {'Accept-Ranges': 'bytes'}
            if download:
                extra['Content-Disposition'] = "attachment; filename=\"model-download" + path.suffix.lower() + "\"; filename*=UTF-8''" + quote(download, safe='')
            value = self.headers.get('Range')
            if value:
                match = re.fullmatch(r'bytes=(\d*)-(\d*)', value.strip())
                if not match or size == 0 or not any(match.groups()):
                    self.send_headers(416, content_type, 0, {'Content-Range': 'bytes */' + str(size)})
                    return
                first, last = match.groups()
                if first:
                    start = int(first)
                    end = min(size-1, int(last)) if last else size-1
                else:
                    start = max(0, size-int(last))
                if start >= size or start > end or (not first and int(last) == 0):
                    self.send_headers(416, content_type, 0, {'Content-Range': 'bytes */' + str(size)})
                    return
                status = 206
                extra['Content-Range'] = 'bytes {}-{}/{}'.format(start, end, size)
            self.send_headers(status, content_type, max(0, end-start+1), extra)
            if self.command == 'HEAD':
                return
            source.seek(start)
            left = end-start+1
            while left > 0:
                data = source.read(min(65536, left))
                if not data:
                    break
                self.wfile.write(data)
                left -= len(data)


def make_server(host, port, catalog):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.catalog = catalog
    server.lan = host not in ['127.0.0.1', 'localhost', '::1']
    return server


def main():
    parser = argparse.ArgumentParser(description='Browse a 3D model directory without modifying its files.')
    parser.add_argument('directory', nargs='?', help='Folder to scan; alternatively choose one in the browser')
    parser.add_argument('--root', help='Folder to scan (same as the positional directory)')
    parser.add_argument('--host', default='127.0.0.1', help='Default: localhost. Use 0.0.0.0 for trusted home Wi-Fi.')
    parser.add_argument('--port', type=int, default=8068)
    parser.add_argument('--no-open', action='store_true', help='Do not open a browser automatically')
    parser.add_argument('--locked-root', action='store_true', help='Disable choosing another folder; useful for Docker')
    parser.add_argument('--demo', action='store_true', help='Scan the included synthetic demo')
    args = parser.parse_args()
    catalog = Catalog(args.locked_root)
    if args.demo:
        from scripts.make_demo import create_demo
        create_demo(APP / 'demo')
    folder = args.root or args.directory or (str(APP/'demo') if args.demo else None)
    try:
        if folder:
            catalog.start_scan(folder)
        server = make_server(args.host, args.port, catalog)
    except (OSError, ValueError) as error:
        parser.exit(1, 'Cannot start catalog: {}\n'.format(error))
    url = 'http://127.0.0.1:{}/'.format(server.server_port)
    print('\nModel Directory Catalog\nOpen: '+url+'\nRead-only: source files are never changed.\n', flush=True)
    if server.lan:
        print('Home Wi-Fi access enabled on port {}. Use this computer’s private IP address on your iPad.\nFolder changes remain available only on this computer.\n'.format(server.server_port), flush=True)
    if not args.no_open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nCatalog stopped.')
    finally:
        server.server_close()

if __name__ == '__main__':
    main()
