"""Private same-origin loopback form for frozen v0.7.8 browser prompts and captures."""
import argparse
import html
import json
from http.server import ThreadingHTTPServer
import secrets
from urllib.parse import parse_qs, urlsplit

from scripts.v077_capture_transfer import Transfer
from scripts.v078_llm import capture, prompts


TOKEN = secrets.token_urlsafe(24)
MAX_FORM = 2 * 1024**2


class LocalCapture(Transfer):
    def send_header(self, key, value):
        super().send_header(key, 'same-origin' if key.lower() == 'referrer-policy' else value)

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path != f'/{TOKEN}':
            return self.write_page('<p>Unknown capture session.</p>', 404)
        try:
            turn = int(parse_qs(parts.query).get('turn', ['1'])[0])
            if turn not in (1, 2):
                raise ValueError('Only two registered turns')
            text = html.escape(json.dumps(prompts(turn), ensure_ascii=False))
        except (KeyError, ValueError, OSError) as error:
            return self.write_page('<p>' + html.escape(str(error)) + '</p>', 400)
        return self.write_page(
            '<label for="prompts">Frozen trial prompts</label>'
            f'<textarea id="prompts" readonly rows="7" cols="90">{text}</textarea>'
            f'<form method="post" action="/{TOKEN}">'
            '<label for="evidence">Observed replies JSON</label>'
            '<textarea id="evidence" name="evidence" rows="8" cols="90" required></textarea>'
            '<button type="submit">Save local capture</button></form>'
        )

    def do_POST(self):
        if urlsplit(self.path).path != f'/{TOKEN}':
            return self.write_page('<p>Unknown capture session.</p>', 404)
        if self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}':
            return self.write_page('<p>Same-origin local form required.</p>', 403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= MAX_FORM:
                raise ValueError('Invalid local form size')
            form = parse_qs(self.rfile.read(size).decode('utf-8'), max_num_fields=1, strict_parsing=True)
            rows = json.loads(form['evidence'][0])
            if not isinstance(rows, list) or not 1 <= len(rows) <= 8:
                raise ValueError('Invalid original reply batch')
            capture(rows)
        except (IndexError, KeyError, TypeError, ValueError, OSError) as error:
            return self.write_page('<p>' + html.escape(str(error)) + '</p>', 400)
        return self.write_page(f'<output aria-label="Capture result">Saved {len(rows)} original replies locally.</output>')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), LocalCapture) as http:
        print(f'http://127.0.0.1:{http.server_port}/{TOKEN}', flush=True)
        http.serve_forever()
