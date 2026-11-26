"""Loopback-only transfer of frozen prompts and observed responses for UI collection."""
import argparse
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlsplit

from metamaterial_eval.simulation.mesh_artifacts import artifact_root
from scripts.v070_protocol import REPO,read,sha,write
from scripts.v077_trials import REGISTERED,ROOT,TRANSCRIPT,scheduled_trials,verify
from scripts.v077_protocol import now

INCOMING=artifact_root()/'v077_browser_capture'
TOKEN=secrets.token_urlsafe(24)
LIMIT=2*1024**2


def payload(turn):
    if not REGISTERED.exists():
        return {'status':'No frozen experimental prompts yet','prompts':[]}
    manifest=verify()
    prompts=[]
    for trial in scheduled_trials(manifest,turn):
        folder=ROOT/trial
        if (folder/f'DECISION_{turn}.json').exists():
            continue
        if turn>1 and not (folder/f'PACKET_{turn}.json').exists():
            continue
        task=manifest['trial_task'][trial]
        evidence=manifest['initial_prompts'][task] if turn==1 else read(folder/f'PACKET_{turn}.json')
        path=REPO/evidence['path']
        if sha(path)!=evidence['sha256']:
            raise ValueError('Frozen prompt has changed')
        prior=read(folder/'DECISION_1.json')['conversation_id'] if turn>1 else None
        previous=[]
        for i in range(1,turn):
            receipt=read(TRANSCRIPT/trial/f'TURN_{i}.json')
            packet=manifest['initial_prompts'][task] if i==1 else read(folder/f'PACKET_{i}.json')
            previous.append({'prompt':(REPO/packet['path']).read_text(encoding='utf-8'),
                             'prompt_sha256':packet['sha256'],'response_text':receipt['response_text']})
        prompts.append({'trial_id':trial,'turn':turn,'sha256':evidence['sha256'],
                        'prompt':path.read_text(encoding='utf-8'),'original_conversation_id':prior,
                        'previous_turns':previous})
    return {'status':'Ready for ordinary ChatGPT UI delivery','prompts':prompts}


class Transfer(BaseHTTPRequestHandler):
    def log_message(self,*args):
        # No experiment payloads in generic HTTP logs.
        pass

    def write_page(self,body,code=200):
        page=('<!doctype html><html lang="en"><head><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width,initial-scale=1">'
              '<title>F1 Local Evidence Transfer</title></head><body>'
              '<main><h1>F1 local evidence transfer</h1>'+body+'</main></body></html>').encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(page)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self):
        part=urlsplit(self.path)
        if part.path!=f'/{TOKEN}':
            return self.write_page('<p>Unknown capture session.</p>',404)
        try:
            turn=int(parse_qs(part.query).get('turn',['1'])[0])
            if turn not in (1,2,3,4,5):
                raise ValueError('Invalid turn')
            visible=html.escape(json.dumps(payload(turn),ensure_ascii=False))
        except (KeyError,ValueError,OSError) as error:
            return self.write_page('<p>'+html.escape(str(error))+'</p>',400)
        markup=(f'<p>Study turn {turn}</p><label for="prompts">Frozen trial prompts</label>'
                f'<textarea id="prompts" readonly rows="7" cols="100">{visible}</textarea>'
                f'<form method="post" action="/{TOKEN}"><label for="evidence">Observed replies JSON</label>'
                '<textarea id="evidence" name="evidence" rows="7" cols="100" required></textarea>'
                '<button type="submit">Save local capture</button></form>')
        self.write_page(markup)

    def do_POST(self):
        if urlsplit(self.path).path!=f'/{TOKEN}':
            return self.write_page('<p>Unknown capture session.</p>',404)
        if self.headers.get('Origin') not in (f'http://127.0.0.1:{self.server.server_port}',
                                             f'http://localhost:{self.server.server_port}'):
            return self.write_page('<p>Local form origin required.</p>',403)
        try:
            extent=int(self.headers.get('Content-Length','0'))
            if not 0<extent<=LIMIT:
                raise ValueError('Invalid local capture body length')
            form=parse_qs(self.rfile.read(extent).decode('utf-8'),max_num_fields=1,strict_parsing=True)
            rows=json.loads(form['evidence'][0])
            if not isinstance(rows,list) or not 1<=len(rows)<=36:
                raise ValueError('Invalid observed capture batch size')
            reg=verify()
            if any(not isinstance(item,dict) or item['trial_id'] not in reg['trial_task']
                   or item['turn'] not in (1,2,3,4,5) for item in rows):
                raise ValueError('Only registered trial IDs and turns are accepted')
            ids={(item['trial_id'],item['turn']) for item in rows}
            if len(ids)!=len(rows):
                raise ValueError('Repeated decision within local batch')
            INCOMING.mkdir(parents=True,exist_ok=True)
            name=f'{now().replace(":","-")}_{secrets.token_hex(5)}.json'
            destination=INCOMING/name
            write(destination,rows)
            print('CAPTURE',destination,sha(destination),len(rows),flush=True)
        except (KeyError,ValueError,OSError,TypeError) as error:
            return self.write_page('<p>'+html.escape(str(error))+'</p>',400)
        self.write_page(f'<p>Saved {len(rows)} displayed responses to local staging.</p>'
                        f'<output aria-label="Saved batch">{html.escape(name)}</output>')


def serve(port):
    server=ThreadingHTTPServer(('127.0.0.1',port),Transfer)
    print(f'http://127.0.0.1:{server.server_port}/{TOKEN}',flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--port',type=int,default=0)
    serve(cli.parse_args().port)
