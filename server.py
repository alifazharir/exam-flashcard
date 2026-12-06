"""Exam Flashcard • server HTTP lokal."""
import argparse
from email import policy
from email.parser import BytesParser
import ipaddress
import json
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import secrets
import socket
import threading
from urllib.parse import urlsplit
import webbrowser

from backend import library, tryouts
from backend.pdf_import import parse_files

ROOT = library.ROOT
ASSETS = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/index.html': ('index.html', 'text/html; charset=utf-8'),
    **{'/frontend/' + name: ('frontend/' + name, mime) for name, mime in (
        ('style.css', 'text/css'), ('app.js', 'text/javascript'), ('image-tools.js', 'text/javascript'),
        ('tryout.js', 'text/javascript'), ('tryout.css', 'text/css'),
        ('sample.js', 'text/javascript'), ('study.webp', 'image/webp'))}
}
MAX_BODY = 35 * 1024 * 1024


def read_pdf_pair(body, content_type):
    header = ('Content-Type: ' + content_type + '\r\nMIME-Version: 1.0\r\n\r\n').encode()
    fields = {}
    for part in BytesParser(policy=policy.default).parsebytes(header + body).iter_parts():
        name = part.get_param('name', header='content-disposition')
        if name in ('soal', 'kunci'):
            fields[name] = (part.get_filename() or 'Paket latihan', part.get_payload(decode=True))
    if any(not fields.get(name) or not fields[name][1] for name in ('soal', 'kunci')):
        raise ValueError('Pilih PDF soal dan PDF kunci jawaban.')
    title = re.split(r'[/\\]', fields['soal'][0])[-1]
    title = re.sub(r'\.pdf$', '', title, flags=re.I)
    try:
        result = parse_files(fields['soal'][1], fields['kunci'][1])
    except ValueError:
        raise
    except RuntimeError:
        raise ValueError('PDF gagal dibaca. Periksa apakah file dapat dibuka.') from None
    return title, result


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(45)

    def respond(self, data, status=200, mime='application/json; charset=utf-8'):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if getattr(self, 'fresh', False):
            self.send_header('Set-Cookie', f'exam_profile={self.owner}; Path=/; Max-Age=157680000; HttpOnly; SameSite=Strict')
        self.end_headers()
        self.wfile.write(raw)

    def prepare(self):
        port = self.server.server_port
        host = self.headers.get('Host', '')
        bind_ip = self.server.server_address[0]
        names = (bind_ip, 'localhost') if bind_ip == '127.0.0.1' else (bind_ip,)
        allowed = {f'{name}:{port}' for name in names}
        if port == 80:
            allowed.update(names)
        if host not in allowed or self.headers.get('Origin', 'http://' + host) != 'http://' + host:
            self.respond({'error': 'Gunakan alamat lokal aplikasi.'}, 403)
            return False
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get('Cookie', ''))
        except cookies.CookieError:
            pass
        value = jar['exam_profile'].value if 'exam_profile' in jar else ''
        self.fresh = not re.fullmatch('[0-9a-f]{64}', value)
        self.owner = secrets.token_hex(32) if self.fresh else value
        return True

    def route(self):
        if not self.prepare():
            return
        path = urlsplit(self.path).path
        if self.command == 'GET':
            if path in ASSETS:
                filename, mime = ASSETS[path]
                return self.respond((ROOT / filename).read_bytes(), mime=mime)
            if path == '/api/health':
                return self.respond({'ok': True, 'app': 'Exam Flashcard'})
            if path == '/api/decks':
                return self.respond(library.summaries(self.owner))
            if path == '/api/templates':
                return self.respond(tryouts.templates(self.owner))
            match = re.fullmatch(r'/api/decks/([a-f0-9]{32})/(modes|setup)', path)
            if match:
                return self.respond(tryouts.modes(self.owner, match[1], count_keys=match[2] == 'setup'))
            match = re.fullmatch(r'/api/tryouts/([a-f0-9]{32})(/state)?', path)
            if match:
                return self.respond(tryouts.get(self.owner, match[1], include_questions=not match[2]))
            if re.fullmatch(r'/api/decks/[a-f0-9]{32}', path):
                return self.respond(library.get(self.owner, path.rsplit('/', 1)[1]))
        if self.command == 'POST':
            length = int(self.headers.get('Content-Length', '0'))
            limit = MAX_BODY if path in ('/api/import', '/api/packages') else 65536
            if not 0 <= length <= limit:
                return self.respond({'error': 'Ukuran unggahan melebihi batas.'}, 413)
            body = self.rfile.read(length)
            if path == '/api/sample':
                script = (ROOT / 'frontend/sample.js').read_text('utf-8')
                questions = json.loads(script.removeprefix('window.sampleQuestions = ').rstrip(';\n'))
                return self.respond({'id': library.create(self.owner, 'CF2 · Agustus 2025', 'sample', questions)})
            if path == '/api/import' and self.headers.get_content_type() == 'multipart/form-data':
                title, result = read_pdf_pair(body, self.headers['Content-Type'])
                deck_id = library.create(self.owner, title, 'pdf', result['questions'])
                return self.respond({'id': deck_id, 'warnings': result['warnings']}, 201)
            if self.headers.get_content_type() == 'application/json':
                data = json.loads(body)
                if path == '/api/templates':
                    return self.respond(tryouts.save_template(self.owner, data))
                match = re.fullmatch(r'/api/decks/([a-f0-9]{32})/tryouts', path)
                if match:
                    return self.respond(tryouts.start(self.owner, match[1], data))
                match = re.fullmatch(r'/api/tryouts/([a-f0-9]{32})/(answers|finish)', path)
                if match:
                    return self.respond(tryouts.update(self.owner, match[1], data, submit=match[2] == 'finish'))
                if path == '/api/packages':
                    questions = library.validate_package(data)
                    return self.respond({'id': library.create(self.owner, data.get('title'), 'json', questions)}, 201)
                if re.fullmatch(r'/api/decks/[a-f0-9]{32}/progress', path):
                    return self.respond(library.save(self.owner, path.split('/')[3], data))
        return self.respond({'error': 'Tidak ditemukan.'}, 404)

    def handle_request(self):
        try:
            self.route()
        except (ValueError, UnicodeError, RecursionError) as exc:
            self.respond({'error': str(exc) or 'Data tidak dapat dibaca.'}, 400)
        except KeyError:
            self.respond({'error': 'Paket tidak ditemukan di profil ini.'}, 404)
        except library.Conflict:
            self.respond({'error': 'Progres berubah di tab lain. Muat ulang halaman untuk membuka versi tersimpan.'}, 409)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.log_error('Terjadi kesalahan saat memproses permintaan.')
            self.respond({'error': 'Gagal memproses permintaan. Periksa penyimpanan dan coba lagi.'}, 500)

    do_GET = do_POST = handle_request


def lan_address(requested):
    private = [ipaddress.ip_network(cidr) for cidr in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')]
    if requested == 'auto':
        addresses = [item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    else:
        addresses = [requested]
    for address in addresses:
        if any(ipaddress.IPv4Address(address) in network for network in private):
            return address
    raise ValueError('Gunakan alamat IPv4 privat komputer pada Wi-Fi yang sama dengan ponsel.')


def main():
    parser = argparse.ArgumentParser(description='Exam Flashcard')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--lan', nargs='?', const='auto', metavar='IP',
                        help='Buka web di jaringan lokal untuk ponsel. Opsional: alamat IPv4 komputer.')
    args = parser.parse_args()
    try:
        host = lan_address(args.lan) if args.lan else '127.0.0.1'
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    library.initialize()
    tryouts.initialize()
    with ThreadingHTTPServer((host, args.port), Handler) as server:
        address = f'http://{host}:{server.server_port}'
        print('Exam Flashcard |', address, '| Ctrl+C untuk berhenti.', flush=True)
        if args.lan:
            print('Android: sambungkan ke Wi-Fi yang sama, lalu buka alamat di atas di browser ponsel.', flush=True)
        if not args.no_browser:
            threading.Timer(0.5, webbrowser.open, (address,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()

