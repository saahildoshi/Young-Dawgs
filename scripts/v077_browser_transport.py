"""Serve the frozen local capture form with same-origin browser referrers."""
import argparse
from http.server import ThreadingHTTPServer

from scripts.v077_capture_transfer import TOKEN,Transfer


class LocalBrowserTransport(Transfer):
    def send_header(self,keyword,value):
        if keyword.lower()=='referrer-policy':
            value='same-origin'
        super().send_header(keyword,value)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--port',type=int,default=0)
    with ThreadingHTTPServer(('127.0.0.1',cli.parse_args().port),LocalBrowserTransport) as server:
        print(f'http://127.0.0.1:{server.server_port}/{TOKEN}',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
