"""Deterministic exact native-phase counts for relaxed differentiable output."""
import numpy as np


def project(scores, counts):
    """Transfer cheapest surplus pixels directly to deficit phases.

    The lexicographic tie order is loss, row-major location, donor, receiver.
    For two phases this maximizes summed assigned score. For three it is an
    approximation because indirect transfers and cycles are excluded.
    """
    scores=np.asarray(scores)
    counts=np.asarray(counts)
    phases=scores.shape[-1]
    if scores.ndim!=3 or phases not in (2,3) or counts.shape!=(phases,):
        raise ValueError('Expected a two-dimensional field with two or three phase channels')
    flat=scores.reshape(-1,phases)
    if (not np.isfinite(flat).all() or not np.issubdtype(counts.dtype,np.integer)
            or counts.sum()!=len(flat) or np.any(counts<0)):
        raise ValueError('Nonfinite scores or invalid exact phase quotas')
    native=np.argmax(flat,axis=1)
    labels=native.copy()
    excess=np.bincount(native,minlength=phases)-counts
    routes={}
    for p in np.flatnonzero(excess>0):
        pixels=np.flatnonzero(native==p)
        for q in np.flatnonzero(excess<0):
            cost=flat[pixels,p]-flat[pixels,q]
            order=np.lexsort((pixels,cost))
            routes[p,q]=(pixels[order],cost[order],0)
    while np.any(excess>0):
        proposal=[]
        for (p,q),(pixels,cost,j) in routes.items():
            if excess[p]<=0 or excess[q]>=0:
                continue
            while j<len(pixels) and labels[pixels[j]]!=p:
                j+=1
            routes[p,q]=(pixels,cost,j)
            if j<len(pixels):
                proposal.append((cost[j],pixels[j],p,q))
        if not proposal:
            raise RuntimeError('Inconsistent phase-transfer state')
        _,i,p,q=min(proposal)
        labels[i]=q
        excess[p]-=1
        excess[q]+=1
    assert np.array_equal(np.bincount(labels,minlength=phases),counts)
    return labels.reshape(scores.shape[:-1]).astype(np.uint8)
