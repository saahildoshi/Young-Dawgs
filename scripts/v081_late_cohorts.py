"""Seal exact derived native slots before opening their response values."""
from copy import deepcopy
from pathlib import Path
from scripts.v078_cohort import COHORT
from scripts.v080_evidence import sha
from scripts.v080_recalculate import read, write
from scripts.v081_native import PLAN, RUN, slot


def run():
    base={'registration_sha256':sha(PLAN),'source_sha256':sha(Path(__file__))}
    history=read(RUN/'protocol/HISTORICAL_NATIVE_COHORT.json')['observations']
    root=RUN/'fixed_fiber_counterfactuals'
    combined={}
    for name in ('NATIVE_COHORT.json','NATIVE_COHORT_GATED.json'):
        for row in read(root/name)['observations']:
            combined[row['field'],row['arm'],row['seed']]=row
    write(root/'NATIVE_COHORT_COMBINED.json',base|{'observations':list(combined.values())})
    cases=[r for r in history if r['seed']==11000]
    write(RUN/'mesh_verification/NATIVE_COHORT.json',base|{'observations':[
        deepcopy(r)|{'mesh':3} for r in cases]})
    field='F1_EXT_02'
    source=read(COHORT)['sampled_fields'][field]
    ref=slot(field,'REF',0,source['categorical_array_path'],source['categorical_array_sha256'],True,0.,reference=True)
    write(RUN/'constitutive_sensitivity/NATIVE_COHORT.json',base|{'observations':[
        ref,*[r for r in cases if r['field']==field]]})


if __name__=='__main__':
    run()
