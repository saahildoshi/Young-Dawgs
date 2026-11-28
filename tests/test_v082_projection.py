"""Independent fixtures for composition correction and finite morphology."""
from itertools import combinations

import numpy as np
import pytest

from metamaterial_eval.composites.morphology_v073 import describe, limited_gap_run
from scripts.v082_projection import project
from scripts.v077_geometry import topology


def test_binary_projection_matches_exhaustive_assignment():
    scores=np.array([[.2,.8],[.6,.4],[.3,.7],[.9,.1]]).reshape(2,2,2)
    selected=project(scores,[3,1])
    assert np.array_equal(np.bincount(selected.ravel()),[3,1])
    flat=scores.reshape(-1,2)
    actual=sum(flat[i,p] for i,p in enumerate(selected.ravel()))
    alternatives=[sum(flat[i,int(i in choice)] for i in range(4)) for choice in combinations(range(4),1)]
    assert actual==max(alternatives)


def test_three_phase_counts_and_stable_ties():
    scores=np.zeros((4,4,3))
    result=project(scores,[4,7,5])
    assert np.array_equal(result.ravel(),[1]*7+[2]*5+[0]*4)
    assert np.array_equal(project(scores,[4,7,5]),result)
    with pytest.raises(ValueError,match='quota'):
        project(scores,[4,7,6])


def test_finite_gaps_direction_and_path_connectivity():
    assert limited_gap_run([True,False,False,True,False,False,False,True],2)==4
    mask=np.zeros((32,32),dtype=bool)
    mask[3:8,5:25]=True
    row=describe(mask)
    assert row['complete']['preferred_axial_angle_deg']==pytest.approx(0)
    assert row['complete']['axial_order']==pytest.approx(1)
    assert not topology(mask)['jointly_admissible']
    solid=~mask
    assert topology(solid)['jointly_admissible']
