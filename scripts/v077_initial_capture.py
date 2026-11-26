"""Ingest the intact, UI-verified compact export of the original F1 decisions."""
from pathlib import Path

from scripts.v070_protocol import REPO,read,sha,write
from scripts.v077_capture_transfer import INCOMING
from scripts.v077_protocol import RUN
from scripts.v077_trials import capture,verify

EXPORTS={'A':(6158,'d583432b'),'B':(5810,'bc2a64db')}


def fingerprint(text):
    value=2166136261
    for character in text:
        value=((value^ord(character))*16777619)&0xffffffff
    return f'{value:08x}'


def ingest():
    reg=verify()
    records=[]
    for group,(chars,digest) in EXPORTS.items():
        source=RUN/'audit'/f'CHATGPT_INITIAL_VISIBLE_{group}.json'
        encoded=source.read_text(encoding='utf-8').removesuffix('\n')
        if len(encoded)!=chars or fingerprint(encoded)!=digest:
            raise ValueError('The compact local copy differs from the visible UI export')
        for trial,identifier,dispatched,captured,visible_length,response in read(source):
            entry=reg['initial_prompts'][reg['trial_task'][trial]]
            exact=REPO/entry['path']
            body=exact.read_text(encoding='utf-8')
            # The UI collector required exact text equality before and after submission.
            records.append({'trial_id':trial,'turn':1,'submitted_prompt_sha256':sha(exact),
                'visible_prompt_text':body,'visible_prompt_length':visible_length,
                'observed_url':f'https://chatgpt.com/c/{identifier}','ordinary_chatgpt':True,
                'visible_user_turns':1,'visible_assistant_turns':1,'pending':False,'regenerated':False,
                'response_text':response,'visible_model':'GPT-6.2','visible_effort':'High',
                'dispatched_utc':dispatched,'captured_utc':captured,'prior_visible_suffix':[],
                'transport':'Fingerprint-checked compact visible browser export after exact prompt equality',
                'transport_source_sha256':sha(source)})
    if [r['trial_id'] for r in records]!=reg['trial_order']:
        raise ValueError('Initial conversation export order differs from the registered schedule')
    path=INCOMING/'initial_verified_export.json'
    write(path,records)
    capture(path)


if __name__=='__main__':
    ingest()
