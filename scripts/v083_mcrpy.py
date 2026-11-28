"""Use pinned, unmodified MCRpy with its native multigrid optimizer."""
import argparse
from hashlib import sha256
import importlib
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np

from v082_mcrpy import DESCRIPTORS, backend, settings

MINIMUM_RESOLUTION = 32
LIMIT = 16


def characterize(source, destination):
    _, mcrpy = backend()
    labels, counts = np.unique(source, return_counts=True)
    if not np.array_equal(labels, np.arange(3)):
        raise ValueError("Expected native phases 0, 1 and 2")
    config = settings(LIMIT)
    config.use_multigrid_descriptor = True
    target = mcrpy.characterize(mcrpy.Microstructure(source, use_multiphase=True, trainable=False), config)
    levels = int(np.floor(np.log2(min(source.shape) / MINIMUM_RESOLUTION)))
    if levels < 2:
        raise ValueError("Expected at least two native reconstruction levels")
    for key in DESCRIPTORS:
        if target[key].shape[1] < levels:
            raise ValueError(f"Missing pooled targets for {key}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(destination, **{key: target[key][:, :levels] for key in DESCRIPTORS},
                        shape=source.shape, counts=counts, levels=levels)


def minimize(target_file, seed, budget, output, *, archive):
    tf, _ = backend()
    from mcrpy.reconstruct import setup_reconstruction
    from mcrpy.src.DMCR import DMCR

    np.random.seed(seed)
    tf.random.set_seed(seed)
    with np.load(target_file, allow_pickle=False) as data:
        target = {key: data[key] for key in DESCRIPTORS}
        shape = tuple(map(int, data['shape']))
        counts = data['counts'].tolist()
        levels = int(data['levels'])
    description = settings(LIMIT)
    description.use_multigrid_descriptor = True
    description.n_phases = len(counts)
    target['settings'] = description
    options = settings(LIMIT, budget)
    options.minimal_resolution = MINIMUM_RESOLUTION
    options.use_multigrid_reconstruction = options.use_multigrid_descriptor = True
    options, desired = setup_reconstruction(target, shape, options, None)
    solver = DMCR(**vars(options))

    sp = importlib.import_module('mcrpy.optimizers.SPOptimizer').sopt
    original_minimize = sp.minimize
    stage = []

    def observe(*args, **kwargs):
        start_stage = perf_counter()
        result = original_minimize(*args, **kwargs)
        stage.append({
            'shape': list(solver.desired_shape_ms), 'mg_level': solver.mg_level,
            'nit': int(result.nit), 'nfev': int(result.nfev), 'njev': int(result.njev),
            'status': int(result.status), 'success': bool(result.success),
            'message': str(result.message), 'final_scipy_objective': float(result.fun),
            'seconds': perf_counter() - start_stage,
        })
        return result

    start = perf_counter()
    with patch.object(sp, 'minimize', observe):
        convergence, structure = solver.reconstruct(desired, shape)
    seconds = perf_counter() - start
    expected = [[n // (2**k) for n in shape] for k in range(levels - 1, -1, -1)]
    if [entry['shape'] for entry in stage] != expected:
        raise ValueError("Native reconstruction used a different hierarchy")
    line = convergence['line_data'].tolist()
    offset = 0
    for entry in stage:
        trace = line[offset:offset + entry['nfev']]
        if len(trace) != entry['nfev']:
            raise ValueError("Cannot reconcile native trace with SciPy calls")
        entry['first_call_loss'] = trace[0][1]
        entry['last_call_loss'] = trace[-1][1]
        offset += entry['nfev']
    if len(line) != offset + 1:
        raise ValueError("Unexpected native trace length")
    scores = structure.x.numpy()[0]
    labels = structure.decode_phases().astype(np.uint8)
    if scores.shape != (*shape, len(counts)) or not np.array_equal(labels, scores.argmax(axis=-1)):
        raise ValueError("Unexpected native categorical decoding")
    if not np.isfinite(scores).all() or not np.isfinite(line).all():
        raise ValueError("Nonfinite optimization result")
    output.mkdir(parents=True, exist_ok=True)
    archive.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(archive, scores=scores)
    np.save(output/'native.npy', labels, allow_pickle=False)
    peak_memory = None
    try:
        import psutil
        peak_memory = getattr(psutil.Process().memory_info(), 'peak_wset', None)
    except ImportError:
        pass
    record = {
        'seed': seed, 'device': 'CPU', 'dtype': str(scores.dtype), 'maxfun_per_level': budget,
        'maxiter_per_level': budget, 'stages': stage, 'seconds': seconds, 'history': line,
        'process_peak_working_set_bytes': peak_memory, 'counts_target': counts,
        'first_callback_loss': line[0][1], 'last_callback_loss': line[-1][1],
        'soft_sum_to_one_abs_mean': float(np.abs(scores.sum(axis=2) - 1).mean()),
        'scores_sha256': sha256(scores.tobytes()).hexdigest(),
        'archive_path': archive.name,
    }
    (output/'execution.json').write_text(json.dumps(record, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    return record


def qualify(output):
    y, x = np.indices((128, 128))
    labels = (((y % 18 - 9)**2 + (x % 18 - 9)**2) <= 25).astype(np.uint8)
    labels[(y - 42)**2 + (x - 67)**2 <= 100] = 2
    target = output/'fixture.npz'
    characterize(labels, target)
    executions = [minimize(target, 12704, 16, output/f'replay_{i}',
                           archive=output/f'replay_{i}/soft.npz') for i in (1, 2)]
    if any(s['final_scipy_objective'] >= s['first_call_loss'] for r in executions for s in r['stages']):
        raise ValueError("Native fixture objective did not decrease at a registered stage")
    if executions[0]['scores_sha256'] != executions[1]['scores_sha256']:
        raise ValueError("Nonidentical native fixture replay")
    (output/'QUALIFICATION.json').write_text(json.dumps(executions, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(dest='stage', required=True)
    q = stages.add_parser('qualify')
    q.add_argument('output', type=Path)
    c = stages.add_parser('characterize')
    c.add_argument('source', type=Path)
    c.add_argument('target', type=Path)
    r = stages.add_parser('minimize')
    r.add_argument('target', type=Path)
    r.add_argument('seed', type=int)
    r.add_argument('budget', type=int)
    r.add_argument('output', type=Path)
    r.add_argument('archive', type=Path)
    opts = parser.parse_args()
    if opts.stage == 'qualify':
        qualify(opts.output)
    elif opts.stage == 'characterize':
        characterize(np.load(opts.source, allow_pickle=False), opts.target)
    else:
        minimize(opts.target, opts.seed, opts.budget, opts.output, archive=opts.archive)
