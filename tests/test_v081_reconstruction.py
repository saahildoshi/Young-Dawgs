"""Qualification for the fixed-composition direct comparator and control metrics."""
import numpy as np

from scripts.v081_baseline import anneal, correlations, delta, exact_counts, integer_counts, neighbours, pairs
from scripts.v081_controls import constrained_ranked, fiber_delta
from scripts.v081_strain import strain_and_out_of_plane_stress


def test_local_delta_matches_direct_count_including_neighbor_swap():
    layout=np.random.default_rng(2).integers(0,3,(12,12),dtype=np.uint8)
    n=layout.size
    lags=[1,2,4]
    adjacent=neighbours(12,lags)
    pixels=np.append(layout.ravel(),np.uint8(255))
    options=np.random.default_rng(8).integers(n,size=(100,2))
    for a,b in [*options,(0,1),(0,12),(143,142)]:
        c,d=int(pixels[a]),int(pixels[b])
        if c==d:
            continue
        da,db=delta(pixels,adjacent,a,b,c,d)
        old=pairs(layout,[c,d],lags)
        swapped=layout.copy()
        swapped.flat[a],swapped.flat[b]=d,c
        assert np.array_equal(pairs(swapped,[c,d],lags)-old,np.array([da,db]))


def test_finite_pool_and_exact_count_replay():
    rng=np.random.default_rng(12)
    count=integer_counts([.56,.40,.04],256)
    a=exact_counts(None,count,rng).reshape(16,16)
    target=correlations(a,[0,1,2],[1,2,4])
    b=exact_counts(a,count,np.random.default_rng(11)).reshape(16,16)
    outputs=[anneal(b,target,[1,2,4],100,(.001,.00001),np.random.default_rng(44)) for _ in range(2)]
    assert np.array_equal(outputs[0][0],outputs[1][0])
    assert np.array_equal(np.bincount(outputs[0][0].ravel()),count)
    s=np.zeros((5,5),dtype=np.uint8)
    s[0,0]=s[0,-1]=1
    assert correlations(s,[1],[1])[0,0]==0


def test_fixed_fiber_support_and_identity():
    rng=np.random.default_rng(43)
    fiber=np.zeros((256,256),dtype=bool)
    fiber[80:85,90:95]=True
    void=constrained_ranked(rng,fiber,30,2,4.5,1,64)
    assert int(void.sum())==30 and not np.any(void&fiber)
    neutral=fiber.astype(np.uint8)
    ranked=neutral.copy()
    ranked[void]=2
    observed=fiber_delta(neutral,ranked)
    assert observed['fiber_hamming']==0 and observed['mean_symmetric_nearest_center_distance_px']==0
    assert observed['void_hamming']==30/(256**2)


def test_plane_strain_inverts_isotropic_stiffness_for_two_materials():
    target=np.array([[-.005,.001,.002],[.0003,-.003,-.0007]])
    for modulus,poisson in ((1000.,.30),(10000.,.30)):
        lame=modulus*poisson/((1+poisson)*(1-2*poisson))
        shear=modulus/(2*(1+poisson))
        volume=target[:,:2].sum(axis=1)
        stress=np.column_stack((2*shear*target[:,0]+lame*volume,
                                2*shear*target[:,1]+lame*volume,shear*target[:,2]))
        reconstructed, normal=strain_and_out_of_plane_stress(stress,modulus,poisson)
        assert np.allclose(reconstructed,target)
        assert np.allclose(normal,lame*volume)
