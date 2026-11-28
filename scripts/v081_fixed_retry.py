"""Test topology-constrained ranked void placement under unchanged fiber anchors."""
import numpy as np

from scripts.v078_cohort import COHORT
from scripts.v078_structure import eligible, field_bounds, reference_labels, visible
from scripts.v079_discovery import csv_write
from scripts.v081_controls import attempt, constrained_ranked, fiber_delta, save
from scripts.v081_native import PLAN, RUN
from scripts.v080_evidence import sha
from scripts.v080_recalculate import ROOT, read, write
from pathlib import Path

STAGE='fixed_fiber_counterfactuals'
FOLLOWUP=RUN/'protocol/QUALIFICATION_FOLLOWUP.json'


def run():
    cfg=read(FOLLOWUP)['fixed_fiber']
    archived=RUN/STAGE/'GEOMETRY.json'
    base=read(archived)['observations']
    fields=read(COHORT)['sampled_fields']
    rows=[]
    native=[]
    for field in cfg['fields']:
        ref=reference_labels(fields[field])
        counts={str(i):int((ref==i).sum()) for i in range(3)}
        bounds=field_bounds(ref)
        target=visible(ref)
        pairs=[]
        for seed in cfg['seeds']:
            anchor=next(r for r in base if r['field']==field and r['seed']==seed and r['arm']=='FIXED_NEUTRAL')
            neutral=np.load(ROOT/anchor['array'],allow_pickle=False)
            assert sha(ROOT/anchor['array'])==anchor['sha256']
            fiber=neutral==1
            notes=[]
            completed=None
            for attempt_id in range(cfg['whole_mask_candidates']):
                rng=np.random.default_rng(np.random.SeedSequence([seed,781,attempt_id]))
                void,error=attempt(lambda:constrained_ranked(rng,fiber,counts['2'],
                    target['void.count4'],target['void.diameter_mean_px'] or 0,1.,
                    cfg['component_candidates']))
                if error:
                    notes.append([error])
                    continue
                candidate=fiber.astype(np.uint8)
                candidate[void]=2
                assert np.array_equal(fiber,candidate==1)
                failures=eligible(candidate,counts,bounds)
                notes.append(failures)
                if not failures:
                    completed=candidate
                    break
            active=save(STAGE,field,'FIXED_RANKED_GATED',seed,completed,ref,
                        None if completed is not None else 'NO_TOPOLOGY_ADMISSIBLE_FIXED_FIBER_VOID_SET')
            rows.append(active | {'anchor_sha256':anchor['fiber_sha256'],'attempt_failures':notes}
                       | (fiber_delta(neutral,completed) if completed is not None else {}))
            if anchor['eligible'] and active['eligible']:
                pairs.append((anchor,active))
        if pairs:
            native.extend(pairs[0])
    spec={'registration_sha256':sha(PLAN),'followup_sha256':sha(FOLLOWUP),
          'source_sha256':sha(Path(__file__)),'original_slots_sha256':sha(archived)}
    write(RUN/STAGE/'TOPOLOGY_GATED.json',spec | {'observations':rows})
    csv_write(RUN/STAGE/'TOPOLOGY_GATED.csv',rows)
    write(RUN/STAGE/'NATIVE_COHORT_GATED.json',spec | {'observations':native})
    print('Additional fixed-fiber admissible ranked slots:',sum(r['eligible'] for r in rows),'/',len(rows),flush=True)


if __name__=='__main__':
    run()
