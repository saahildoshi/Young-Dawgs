"""Validated plane-strain acceptance extension for the existing native route."""
import re

import numpy as np

from scripts.v077_mechanics import extract_verified
from metamaterial_eval.simulation.three_phase_elastic import source_solid


def source(mesh, properties, steps):
    deck=source_solid(mesh,properties,steps)
    assert deck.count('KEYOPT,1,3,3')==1
    return deck.replace('KEYOPT,1,3,3','KEYOPT,1,3,2')


def strain_and_out_of_plane_stress(stress, modulus, poisson):
    sx,sy,tau=np.asarray(stress).T
    sz=poisson*(sx+sy)
    elastic=np.column_stack(((sx-poisson*(sy+sz))/modulus,
                              (sy-poisson*(sx+sz))/modulus,
                              2*(1+poisson)*tau/modulus))
    return elastic,sz


def extract(directory, reopened, mesh, properties, expected, identity):
    record=extract_verified(directory,reopened,mesh,properties,expected,identity)
    values=np.loadtxt(reopened/'fields.csv',delimiter=',',ndmin=2)
    checks=record['checks']
    del checks['native_plane_stress']
    inventory=(directory/'inventory.txt').read_text(errors='replace')
    checks['native_plane_strain']=bool(re.search(r'KEYOPT\(\s*1-\s*6\)=\s*0\s+0\s+2\s+0\s+0\s+0',inventory))
    for mid, props in properties.items():
        active=values[values[:,1]==mid]
        if not len(active):
            continue
        eps, stress_z=strain_and_out_of_plane_stress(active[:,2:5],props['E_MPa'],props['nu'])
        rel=float(np.max(np.abs(eps-active[:,6:9]))/max(np.max(np.abs(active[:,6:9])),1e-12))
        zz=float(np.max(np.abs(stress_z-active[:,9]))/max(np.max(np.abs(active[:,2:4])),1e-12))
        checks[f'phase_{mid}_native_constitutive']=rel<1e-4 and zz<1e-4
        record['phase_results'][str(mid)]['constitutive_relative_error']=rel
        record['phase_results'][str(mid)]['out_of_plane_stress_relative_error']=zz
    return record | {'accepted':all(checks.values()),'constitutive_assumption':'ordinary plane strain'}
