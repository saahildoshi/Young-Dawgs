"""Controlled F1 digital fixtures and native extractor conventions."""
import numpy as np
import pytest

from scripts.v077_catalog import POLICY, feasible
from scripts.v077_geometry import GENERATOR_LOCK, describe, finite_correlation, load_generator, regions, stable_candidates, topology
from scripts.v077_mechanics import control_array, load_frame, weighted_quantile
from scripts.v077_protocol import REFERENCE, SOURCE, read


def test_reference_and_bounded_exact_generator():
    ref=np.load(REFERENCE/'evaluation_only_labels.npy',allow_pickle=False)
    counts=read(SOURCE)['phase_counts']
    assert counts=={'0':34585,'1':29668,'2':1283}
    assert describe(ref)['phase_counts']==counts
    assert feasible(describe(ref),read(POLICY))==[]
    generator=load_generator()
    assert generator.MAX_CANDIDATES==read(GENERATOR_LOCK)['max_candidate_packings']
    assert generator.MAX_VOID_FIELDS==24
    parameters=stable_candidates()['F00']
    a=generator.generate_microstructure(8990,parameters)
    assert a.dtype==np.uint8 and a.shape==(256,256)
    assert describe(a)['phase_counts']==counts
    assert np.array_equal(a,generator.generate_microstructure(8990,parameters))
    assert not np.array_equal(a,generator.generate_microstructure(8991,parameters))
    for invalid in ({'void_dispersion':1.5},{'fiber_size_spread':True},
                    {'fiber_organization':'periodic'},{'new_knob':1}):
        with pytest.raises(ValueError):
            generator.generate_microstructure(8990,invalid)


def test_disconnected_and_corner_only_solids_rejected():
    checker=np.eye(3,dtype=bool)
    proof=topology(checker)
    assert proof['solid_components_4']==3 and proof['solid_components_8']==1
    assert proof['corner_only_contacts_between_components']==2
    assert not proof['jointly_admissible']
    slab=np.ones((8,8),bool)
    slab[:,4]=False
    assert not topology(slab)['jointly_admissible']
    slab[4,4]=True
    assert topology(slab)['jointly_admissible']


def test_circular_region_size_censoring_and_nearest_neighbors():
    y,x=np.ogrid[:56,:56]
    full=(x-10)**2+(y-10)**2<=9
    clone=(x-24)**2+(y-10)**2<=9
    clip=(x-1)**2+(y-40)**2<=9
    obs=regions(full|clone|clip)
    assert obs['complete']==2 and obs['boundary_censored']==1
    assert obs['diameter_mean_px']==pytest.approx(2*np.sqrt(29/np.pi))
    assert obs['centroid_nn_mean_px']==14
    assert obs['aspect_q90']==pytest.approx(1)
    assert regions(np.zeros((9,9),bool))['diameter_mean_px'] is None


def test_spatial_descriptors_transpose_and_do_not_wrap():
    mask=np.zeros((8,8),bool)
    mask[:,0]=True
    mask[:,-1]=True
    assert finite_correlation(mask,1,'x')==0.
    assert finite_correlation(mask,1,'y')==.25
    assert finite_correlation(mask.T,1,'x')==.25
    assert finite_correlation(mask,8,'x') is None


def test_controlled_void_shapes_and_known_fiber_void_separation():
    a=np.zeros((256,256),np.uint8)
    a[80:83,40:50]=2
    a[80,52]=1
    obs=describe(a)
    assert obs['fiber_void']['fiber_to_void_distance_median_px']==3
    assert obs['fiber_void']['fiber_pixels_within_2px_of_void_fraction']==0.
    assert obs['void']['aspect_q90']>3.
    assert obs['void']['max_bbox_x_px']==10 and obs['void']['max_bbox_y_px']==3
    b=a.T.copy()
    assert describe(b)['void']['max_bbox_y_px']==10
    a[128,:]=2
    assert describe(a)['void']['spans_x']


def test_x_frame_and_h3_preserve_pixels_and_no_void_elements():
    a=np.zeros((16,16),np.uint8)
    a[:,12:]=1
    a[2:6,2:6]=2
    x,frame=load_frame(a,'X',1)
    assert np.array_equal(x['source'],np.rot90(a))
    centers=x['nodes'][x['quads']].mean(axis=1)
    assert np.all(x['materials'][centers[:,1]>.75]==2)
    h3,_=load_frame(a,'X',3)
    assert len(h3['quads'])==16*len(x['quads'])
    assert len(h3['pins'])==1 and frame['refinement_per_source_axis']==1
    for direction in ('X','Y'):
        control, props, expected=control_array('parallel_two_solids',direction)
        sl,_=load_frame(control,direction,1)
        assert expected==5500 and props[1]['nu']==0
        assert np.all(sl['source'][:,:16]==1)
        assert np.all(sl['source'][:,16:]==0)


def test_area_weighted_matrix_percentile_and_uniform_equivalence():
    assert weighted_quantile([3,1,2],[1,100,2],.95)==1
    assert weighted_quantile([3,1,2],[1,1,1],.95)==3
    assert weighted_quantile([5,5,5],[2,1,4],.95)/5==1
    with pytest.raises(ValueError):
        weighted_quantile([1,2],[1,0],.95)
