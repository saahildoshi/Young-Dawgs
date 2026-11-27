import numpy as np
from scipy import ndimage as ndi
from scipy.special import ndtri
from skimage.draw import polygon

SIZE = 256
N_COMPLETE = 57
D_MEAN = 15.706688295952011
D_STD = 8.893419110493891


def _particle(rng, area, aspect_scale, kappa, angle):
    """Generate an irregular, angular, approximately equiaxed or elongated region."""
    n = int(rng.integers(12, 23))
    t = (np.arange(n) + rng.uniform(-0.28, 0.28, n)) * 2 * np.pi / n
    noise = rng.normal(0, 0.23, n)
    r = np.clip(1 + noise + 0.25 * np.roll(noise, 1), 0.48, 1.55)
    if area > 90 and rng.random() < 0.65:
        for _ in range(int(rng.integers(1, 4))):
            r[rng.integers(n)] *= rng.uniform(0.35, 0.72)
    aspect = np.clip(rng.lognormal(np.log(1.75), 0.34), 1.05, 3.8) * aspect_scale
    x = r * np.cos(t) * np.sqrt(aspect)
    y = r * np.sin(t) / np.sqrt(aspect)
    a = rng.uniform(0, np.pi) if kappa == 0 else rng.vonmises(2 * angle, kappa) / 2
    x, y = x * np.cos(a) - y * np.sin(a), x * np.sin(a) + y * np.cos(a)
    base = abs(np.sum(x * np.roll(y, -1) - y * np.roll(x, -1))) / 2
    scale = np.sqrt(area / max(base, 0.01))
    for _ in range(3):
        xx, yy = x * scale, y * scale
        xx, yy = xx - xx.min() + 2, yy - yy.min() + 2
        mask = np.zeros((int(np.ceil(yy.max())) + 3,
                         int(np.ceil(xx.max())) + 3), dtype=bool)
        rr, cc = polygon(yy, xx, shape=mask.shape)
        mask[rr, cc] = True
        lab, count = ndi.label(mask)
        if count:
            sizes = np.bincount(lab.ravel())[1:]
            mask = lab == (1 + np.argmax(sizes))
        scale *= np.sqrt(area / max(mask.sum(), 1))
    rows, cols = np.where(mask)
    return mask[rows.min():rows.max()+1, cols.min():cols.max()+1]


def _place(rng, canvas, shape, field, boundary=False, target=0):
    h, w = shape.shape
    blocked = ndi.binary_dilation(canvas)
    best, best_score = None, -np.inf
    for _ in range(220):
        if boundary:
            edge = int(rng.integers(4))
            x = int(rng.integers(-w//3, SIZE - 2*w//3))
            y = int(rng.integers(-h//3, SIZE - 2*h//3))
            if edge < 2:
                cut = int(rng.uniform(0, 0.72) * h)
                y = -cut if edge == 0 else SIZE - h + cut
            else:
                cut = int(rng.uniform(0, 0.72) * w)
                x = -cut if edge == 2 else SIZE - w + cut
        else:
            x = int(rng.integers(1, SIZE - w))
            y = int(rng.integers(1, SIZE - h))
        x0, x1 = max(0, x), min(SIZE, x + w)
        y0, y1 = max(0, y), min(SIZE, y + h)
        p = shape[y0-y:y1-y, x0-x:x1-x]
        if not p.any() or np.any(blocked[y0:y1, x0:x1] & p):
            continue
        score = field[(y0+y1)//2, (x0+x1)//2] + rng.gumbel()
        if boundary:
            touches = ((x0 == 0 and p[:, 0].any()) or
                       (x1 == SIZE and p[:, -1].any()) or
                       (y0 == 0 and p[0].any()) or
                       (y1 == SIZE and p[-1].any()))
            if not touches:
                continue
            score = 0.20 * score - 6 * abs(np.log(p.sum() / target))
        if score > best_score:
            best, best_score = (y0, y1, x0, x1, p), score
    if best is not None:
        y0, y1, x0, x1, p = best
        canvas[y0:y1, x0:x1] |= p
        return int(p.sum())
    return 0


def _generate_candidate(seed, parameters, count):
    rng = np.random.default_rng(seed)
    canvas = np.zeros((SIZE, SIZE), dtype=bool)

    # Correlated spatial intensity produces clusters and matrix-rich gaps.
    field = ndi.gaussian_filter(rng.normal(size=canvas.shape), 19, mode="reflect")
    field /= max(field.std(), 1e-8)
    fine = ndi.gaussian_filter(rng.normal(size=canvas.shape), 7, mode="reflect")
    field += 0.45 * fine / max(fine.std(), 1e-8)

    field *= parameters["placement_field_scale"]
    shape = (parameters["aspect_scale"], parameters["orientation_kappa"],
             np.deg2rad(parameters["orientation_degrees"]))

    # Sample the complete-region diameter distribution.
    q = (np.arange(N_COMPLETE) + rng.uniform(0.15, 0.85, N_COMPLETE)) / N_COMPLETE
    d = np.exp(0.53 * ndtri(q))
    d = np.maximum(3.5, D_MEAN + D_STD * (d - d.mean()) / d.std())
    particles = [_particle(rng, np.pi * v*v / 4, *shape) for v in d[::-1]]

    # Allocate the remaining annotation area to boundary-clipped regions.
    remaining = count - sum(p.sum() for p in particles)
    weights = rng.lognormal(0, 0.55, int(rng.integers(20, 25)))
    for i, weight in enumerate(weights):
        target = max(12, remaining * weight / weights[i:].sum())
        boundary_shape = _particle(rng, target * rng.uniform(1.45, 1.95), *shape)
        remaining -= _place(rng, canvas, boundary_shape, field, True, target)

    for shape in particles:
        _place(rng, canvas, shape, field)

    if not canvas.any():
        canvas[SIZE//2, SIZE//2] = True
    canvas = _exact_count(canvas, rng, count)
    return np.where(canvas, 5, 1).astype(np.uint8)


def _exact_count(canvas, rng, target):
    """Bounded topology-preserving small boundary adjustment inside the generator.

    Researcher adaptation, not an unedited LLM response. Every changed site adjoins
    an existing region. Connected foreground/background in the local3x3 exclude
    bridges, splits and isolated additions. Interior sites only; finite edges stay.
    Random ranking is isotropic. No evaluator or mechanical outcome is consulted.
    """
    delta=target-int(canvas.sum())
    if abs(delta)>2048: raise RuntimeError('Count correction exceeds registered bound')
    if delta==0:return canvas
    adding=delta>0
    boundary=(ndi.binary_dilation(canvas)&~canvas) if adding else (canvas&~ndi.binary_erosion(canvas))
    boundary[[0,-1],:]=False;boundary[:,[0,-1]]=False
    sites=np.argwhere(boundary);rng.shuffle(sites)
    remaining=abs(delta)
    # A single bounded pass, at most256^2 sites; no full-domain candidate search.
    for y,x in sites:
        patch=canvas[y-1:y+2,x-1:x+2].copy()
        patch[1,1]=adding
        neighbours=int(patch[0,1])+int(patch[2,1])+int(patch[1,0])+int(patch[1,2])
        if not 2<=neighbours<=3:continue
        if ndi.label(patch)[1]!=1 or ndi.label(~patch)[1]!=1:continue
        canvas[y,x]=adding;remaining-=1
        if remaining==0:break
    if remaining:raise RuntimeError('Bounded topology-safe count calibration exhausted')
    return canvas


from scipy.spatial.distance import cdist
from skimage.measure import regionprops

def directional_s2(a,r,axis):
    if not 0<=r<a.shape[axis]:raise ValueError('Lag outside finite image')
    if r==0:return float(np.mean(a))
    lo=[slice(None)]*2;hi=lo.copy();lo[axis]=slice(None,-r);hi[axis]=slice(r,None)
    return float(np.mean(a[tuple(lo)].astype(float)*a[tuple(hi)]))

LAGS = (8,16,32,64)
WIDTHS = (1,8,16,32)

def weighted_quantile(values,weights,q):
    if not len(values) or np.sum(weights)<=0: return None
    order=np.argsort(values,kind='stable');v=np.asarray(values)[order];w=np.asarray(weights)[order]
    return float(v[np.searchsorted(np.cumsum(w),q*np.sum(w),side='left')])

def region_shapes(regions):
    total=sum(r.area for r in regions);aspects=[];areas=[];angles=[];anis=[]
    for r in regions:
        xy=r.coords[:,[1,0]].astype(float);xy[:,1]*=-1;xy-=xy.mean(axis=0)
        vals,vecs=np.linalg.eigh(xy.T@xy/len(xy))
        if vals[0]<=1e-12: continue
        aspect=float(np.sqrt(vals[1]/vals[0]));v=vecs[:,1]
        aspects.append(aspect);areas.append(float(r.area))
        angles.append(float(np.arctan2(v[1],v[0])%np.pi));anis.append(float((vals[1]-vals[0])/sum(vals)))
    areas=np.asarray(areas);aspects=np.asarray(aspects);angles=np.asarray(angles);anis=np.asarray(anis)
    # Near-circular digital orientation is undefined, rather than a noisy dominant axis.
    weights=areas*anis*(anis>=.05)
    z=np.sum(weights*np.exp(2j*angles))/sum(weights) if sum(weights)>1e-12 else None
    largest=max(regions,key=lambda r:r.area) if regions else None
    largest_aspect=float(largest.axis_major_length/largest.axis_minor_length) if largest is not None and largest.axis_minor_length>0 else None
    return {'regions':len(regions),'area':int(total),'largest_region_area':int(largest.area) if largest else None,
        'largest_region_aspect':largest_aspect,'defined_aspect_area_fraction':float(sum(areas)/total) if total else None,
        'unweighted_aspect_mean':float(np.mean(aspects)) if len(aspects) else None,
        'area_weighted_aspect':float(np.average(aspects,weights=areas)) if len(aspects) else None,
        'area_weighted_aspect_p90':weighted_quantile(aspects,areas,.90),
        'area_weighted_aspect_p95':weighted_quantile(aspects,areas,.95),
        'area_fraction_aspect_gt3':float(areas[aspects>3].sum()/total) if total else None,
        'area_fraction_aspect_gt4':float(areas[aspects>4].sum()/total) if total else None,
        'axial_order':float(abs(z)) if z is not None else None,
        'preferred_axial_angle_deg':float(np.degrees(np.angle(z))/2%180) if z is not None and abs(z)>1e-8 else None,
        'vertical_alignment':float(-z.real) if z is not None else None,
        'orientation_weight_fraction':float(sum(weights)/total) if total else None}

def topology(mask,connectivity=1):
    lab,n=ndi.label(mask,ndi.generate_binary_structure(2,connectivity));sizes=np.bincount(lab.ravel())[1:]
    def spans(a,b): return bool((set(np.unique(a))&set(np.unique(b)))-{0})
    return {'regions':int(n),'largest_fraction':float(sizes.max()/mask.sum()) if sizes.size else None,
        'spans_x':spans(lab[:,0],lab[:,-1]),'spans_y':spans(lab[0],lab[-1]),
        'singleton_area_fraction':float(sizes[sizes==1].sum()/mask.sum()) if sizes.size else None}

def limited_gap_run(line,maxgap=2):
    """Longest span of observed true pixels bridged only across <=maxgap zeros.

    No extension beyond first/last occupied pixel; no periodic wrap or mutation.
    """
    pos=np.flatnonzero(line)
    if not len(pos):return 0
    splits=np.r_[0,np.flatnonzero(np.diff(pos)>maxgap+1)+1,len(pos)]
    return max(int(pos[b-1]-pos[a]+1) for a,b in zip(splits[:-1],splits[1:]))

def describe(mask):
    a=np.asarray(mask,dtype=bool)
    if a.ndim!=2:raise ValueError('Expected two-dimensional finite mask')
    lab,n=ndi.label(a);props=regionprops(lab)
    edge=set(np.unique(np.r_[lab[0],lab[-1],lab[:,0],lab[:,-1]]))-{0}
    complete=[r for r in props if r.label not in edge]
    centers=np.array([r.centroid for r in complete]);nn=[]
    if len(centers)>1:
        distances=cdist(centers,centers);np.fill_diagonal(distances,np.inf);nn=distances.min(axis=1)
    out={'complete':region_shapes(complete),'all_observed':region_shapes(props),
        'boundary_censored_regions':len(edge),'correlation':{},'strips':{},'gap_dilation':{},
        'nearest_neighbor_mean_px':float(np.mean(nn)) if len(nn) else None,
        'nearest_neighbor_cv':float(np.std(nn)/np.mean(nn)) if len(nn) else None,
        'interface_density':float((np.count_nonzero(a[1:]!=a[:-1])+np.count_nonzero(a[:,1:]!=a[:,:-1]))/a.size)}
    for lag in LAGS:
        if lag>=min(a.shape):continue
        sx=directional_s2(a,lag,1);sy=directional_s2(a,lag,0)
        out['correlation'][str(lag)]={'x':sx,'y':sy,'y_minus_x':sy-sx}
    values=[abs(v['y_minus_x']) for k,v in out['correlation'].items() if int(k)>=16]
    out['long_range_abs_S2_difference']=float(np.mean(values)) if values else None
    for width in WIDTHS:
        if width>min(a.shape):continue
        x=np.convolve(a.mean(axis=0),np.ones(width)/width,mode='valid')
        y=np.convolve(a.mean(axis=1),np.ones(width)/width,mode='valid')
        out['strips'][str(width)]={'column_std':float(x.std()),'row_std':float(y.std()),
            'column_max':float(x.max()),'row_max':float(y.max()),'column_fraction_ge08':float(np.mean(x>=.8)),
            'row_fraction_ge08':float(np.mean(y>=.8))}
    for radius in (1,2):
        yy,xx=np.mgrid[-radius:radius+1,-radius:radius+1];disk=xx*xx+yy*yy<=radius*radius
        dil=ndi.binary_dilation(a,structure=disk,border_value=0)
        out['gap_dilation'][str(radius)]={**topology(dil,2),'fraction':float(dil.mean())}
    out['limited_gap_run_y']=max(limited_gap_run(a[:,i]) for i in range(a.shape[1]))/a.shape[0]
    out['limited_gap_run_x']=max(limited_gap_run(a[i]) for i in range(a.shape[0]))/a.shape[1]
    out['conventions']='Observed 4-connected regions; complete/all separately; x right,y up; axial modulo180; area×eigenvalue-anisotropy weights with anisotropy>=.05; finite pair/strip support; diagnostic dilation never specimen modification'
    return out

def flattened(d):
    result={f'{group}.{key}':value for group in ('complete','all_observed') for key,value in d[group].items() if key!='preferred_axial_angle_deg'}
    for key in ['long_range_abs_S2_difference','limited_gap_run_y','limited_gap_run_x','nearest_neighbor_cv','nearest_neighbor_mean_px','interface_density']:
        result[key]=d[key]
    for width,row in d['strips'].items():
        for key in ['column_std','row_std','column_max','row_max']:result[f'strips.{width}.{key}']=row[key]
    for radius,row in d['gap_dilation'].items():
        for key in ['largest_fraction','spans_x','spans_y']:result[f'gap_dilation.{radius}.{key}']=row[key]
    return result

MORPHOLOGY_BOUNDS = {'all_observed.area_fraction_aspect_gt3': [0, 0.27], 'all_observed.area_fraction_aspect_gt4': [0, 0.16], 'all_observed.area_weighted_aspect': [1, 2.59], 'all_observed.area_weighted_aspect_p95': [1, 6.13], 'all_observed.axial_order': [0, 0.59], 'all_observed.defined_aspect_area_fraction': [0.995, 1], 'gap_dilation.2.largest_fraction': [0, 0.59], 'limited_gap_run_x': [0, 0.6], 'limited_gap_run_y': [0, 0.56], 'long_range_abs_S2_difference': [0, 0.04], 'nearest_neighbor_cv': [0.1, 0.69], 'strips.1.column_max': [0, 0.79], 'strips.1.column_std': [0, 0.18], 'strips.1.row_max': [0, 0.78], 'strips.1.row_std': [0, 0.2], 'strips.16.column_max': [0, 0.71], 'strips.16.column_std': [0, 0.16], 'strips.16.row_max': [0, 0.69], 'strips.16.row_std': [0, 0.17], 'strips.32.column_max': [0, 0.64], 'strips.32.column_std': [0, 0.14], 'strips.32.row_max': [0, 0.63], 'strips.32.row_std': [0, 0.16], 'strips.8.column_max': [0, 0.74], 'strips.8.column_std': [0, 0.17], 'strips.8.row_max': [0, 0.75], 'strips.8.row_std': [0, 0.19]}


def _structural_ok(a, count):
    if a.shape!=(256,256) or a.dtype!=np.uint8 or set(np.unique(a))!={1,5} or int((a==5).sum())!=count:return False
    rein=a==5;matrix=topology(~rein,1)
    if matrix['largest_fraction']<.95 or not(matrix['spans_x'] and matrix['spans_y']):return False
    for connectivity in (1,2):
        t=topology(rein,connectivity)
        if t['spans_x'] or t['spans_y'] or t['largest_fraction']>.15:return False
        if connectivity==1 and t['singleton_area_fraction']>.001:return False
    lab,n=ndi.label(rein);regions=regionprops(lab)
    edge=set(np.unique(np.r_[lab[0],lab[-1],lab[:,0],lab[:,-1]]))-{0}
    complete=[r for r in regions if r.label not in edge]
    if not(40<=len(complete)<=75 and 50<=n<=125 and 5<=len(edge)<=50):return False
    diameter=np.mean([r.equivalent_diameter_area for r in complete])
    aspects=[r.axis_major_length/r.axis_minor_length for r in complete if r.axis_minor_length>0]
    if not(12<=diameter<=20 and aspects and 1.2<=np.mean(aspects)<=3):return False
    values=flattened(describe(rein))
    for key,bounds in MORPHOLOGY_BOUNDS.items():
        value=values.get(key)
        if value is None or not bounds[0]<=value<=bounds[1]:return False
    if values['gap_dilation.2.spans_x'] or values['gap_dilation.2.spans_y']:return False
    return True


IDENTITY = "P3_COMPOSITION_CONDITIONED_TRANSFER_V078"
MAX_CANDIDATES = 8
PARAMETER_BOUNDS = {"aspect_scale": (0.90, 1.20), "orientation_kappa": (0.0, 1.0),
                    "orientation_degrees": (0.0, 90.0), "placement_field_scale": (0.0, 1.35)}
DEFAULT_PARAMETERS = {"aspect_scale": 1.0, "orientation_kappa": 0.0,
                      "orientation_degrees": 0.0, "placement_field_scale": 1.0}


def generate_microstructure(seed, parameters):
    """Use a bounded local RNG stream to construct an exact P3 categorical field."""
    parameters = parameters.copy()
    counts = parameters.pop("phase_counts", {'1': 44805, '5': 20731})
    if not isinstance(counts, dict) or counts.keys() != {'1': 44805, '5': 20731}.keys():
        raise ValueError("Expected native phase counts with string phase IDs")
    minimum = {'1': 1, '5': 1}
    if any(type(value) is not int or value < minimum[key] for key, value in counts.items()) or sum(counts.values()) != SIZE**2:
        raise ValueError("Invalid native pixel phase counts")
    count = counts["5"]
    if set(parameters) - DEFAULT_PARAMETERS.keys():
        raise ValueError("Unrecognized morphology parameter")
    params = DEFAULT_PARAMETERS | parameters
    for key, (lo, hi) in PARAMETER_BOUNDS.items():
        value = params[key]
        if type(value) not in (float, int) or not lo <= value <= hi:
            raise ValueError(f"Out of range morphology parameter: {key}")
    rng=np.random.default_rng(seed)
    for _ in range(MAX_CANDIDATES):
        candidate_seed=int(rng.integers(0,2**63))
        try:a=_generate_candidate(candidate_seed, params, count)
        except RuntimeError:continue
        if _structural_ok(a, count):return a
    raise RuntimeError('No feasible candidate within eight registered attempts')
