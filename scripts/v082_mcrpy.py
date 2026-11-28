"""Run the official MCRpy characterization and optimization APIs in the isolated environment."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
from time import perf_counter

import numpy as np

for variable,value in {'CUDA_VISIBLE_DEVICES':'-1', 'TF_ENABLE_ONEDNN_OPTS':'0',
                       'TF_NUM_INTRAOP_THREADS':'4','TF_NUM_INTEROP_THREADS':'1',
                       'TF_CPP_MIN_LOG_LEVEL':'2'}.items():
    os.environ[variable]=value

DESCRIPTORS=['FFTCorrelations','Variation','VolumeFractions']
WEIGHTS=[1.,100.,10.]


def backend():
    import tensorflow as tf
    import mcrpy
    tf.get_logger().setLevel('ERROR')
    return tf,mcrpy


def settings(limit,max_iter=None):
    _,mcrpy=backend()
    shared={'descriptor_types':DESCRIPTORS,'limit_to':limit,'use_multiphase':True,
            'periodic':True,'use_multigrid_descriptor':False,'logging_level':logging.ERROR}
    if max_iter is None:
        return mcrpy.CharacterizationSettings(**shared)
    return mcrpy.ReconstructionSettings(**shared,optimizer_type='LBFGSB',loss_type='MSE',
        descriptor_weights=WEIGHTS,max_iter=max_iter,tolerance=1e-12,
        use_multigrid_reconstruction=False,convergence_data_steps=max_iter,
        phase_sum_multiplier=1000.,oor_multiplier=1000.)


def characterize(array,output,limit):
    _,mcrpy=backend()
    labels, counts=np.unique(array,return_counts=True)
    assert np.array_equal(labels,np.arange(len(labels)))
    config=settings(limit)
    target=mcrpy.characterize(mcrpy.Microstructure(array,use_multiphase=True,trainable=False),config)
    output.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(output,**{key:target[key] for key in DESCRIPTORS},
                        n_phases=len(labels),shape=array.shape,counts=counts,limit=limit)
    return target


def run_native(target_file,seed,max_iter,output,*,keep_soft=None):
    tf,mcrpy=backend()
    tf.random.set_seed(seed)
    np.random.seed(seed)
    with np.load(target_file,allow_pickle=False) as data:
        limit=int(data['limit'])
        target={key:data[key] for key in DESCRIPTORS}
        shape=tuple(map(int,data['shape']))
        phases=int(data['n_phases'])
        counts=data['counts']
    # The official API expects only descriptor tensors plus characterization metadata.
    target['settings']=settings(limit)
    target['settings'].n_phases=phases
    reconstruction=settings(limit,max_iter)
    output.mkdir(parents=True,exist_ok=True)
    start=perf_counter()
    history,last=mcrpy.reconstruct(target,shape,reconstruction)
    elapsed=perf_counter()-start
    soft=last.x.numpy()[0]
    naive=last.decode_phases().astype(np.uint8)
    assert soft.shape==(*shape,phases) and naive.shape==shape and np.isfinite(soft).all()
    assert np.array_equal(naive,np.argmax(soft,axis=-1))
    line=history['line_data'].tolist()
    assert np.isfinite(line).all()
    if keep_soft is not None:
        keep_soft.parent.mkdir(parents=True,exist_ok=True)
        np.savez_compressed(keep_soft,scores=soft)
    else:
        np.savez_compressed(output/'soft.npz',scores=soft)
    np.save(output/'native.npy',naive,allow_pickle=False)
    record={'engine':'MCRpy official upstream LBFGSB','iterations_reported':int(line[-1][0]),
            'callback_records':len(line),'max_iter':max_iter,'first_callback_loss':line[0][1],
            'last_callback_loss':line[-1][1],'history':line,'seconds':elapsed,'seed':seed,
            'device':'CPU','dtype':str(soft.dtype),'counts_target':counts.tolist(),
            'soft_phase_sum':[float(x) for x in soft.sum(axis=(0,1))],
            'soft_sum_to_one_abs_mean':float(np.abs(soft.sum(axis=2)-1.).mean()),
            'native_counts':np.bincount(naive.ravel(),minlength=phases).tolist(),
            'scores_sha256':sha256(soft.tobytes()).hexdigest()}
    try:
        import psutil
        info=psutil.Process().memory_info()
        record['process_peak_working_set_bytes']=getattr(info,'peak_wset',None)
    except ImportError:
        record['process_peak_working_set_bytes']=None
    (output/'execution.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
    print('MCRpy',seed,shape,phases,elapsed,'seconds',line[0][1],line[-1][1],flush=True)
    return record


def qualification(out):
    rows,cols=np.indices((32,32))
    particles=((rows%8-4)**2+(cols%8-4)**2<=4).astype(np.uint8)
    stripes=((rows//5)%2).astype(np.uint8)
    void=stripes.copy()
    void[((rows-15)**2+(cols-15)**2)<=5]=2
    summary=[]
    for name,labels in [('particles',particles),('directional',stripes),('fiber_void',void)]:
        target=out/(name+'.npz')
        t=characterize(labels,target,8)['FFTCorrelations']
        phase=labels==len(np.unique(labels))-1
        periodic=float(np.mean(phase & np.roll(phase,1,axis=0)))
        finite=float(np.mean(phase[1:] & phase[:-1]))
        observed=float(t[-1,0,8,7])
        assert np.isclose(observed,periodic,atol=1e-13)
        a=run_native(target,12701,25,out/name)
        b=run_native(target,12701,25,out/(name+'_replay'))
        assert a['last_callback_loss']<a['first_callback_loss']
        assert a['scores_sha256']==b['scores_sha256']
        summary.append({'fixture':name,'phase_count':len(np.unique(labels)),'fft_observed':observed,
                        'periodic_direct':periodic,'finite_direct':finite,'bitwise_cpu_replay':True,
                        **{k:v for k,v in a.items() if k!='history'}})
    (out/'QUALIFICATION.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='stage',required=True)
    q=subs.add_parser('qualify')
    q.add_argument('out',type=Path)
    c=subs.add_parser('characterize')
    c.add_argument('input',type=Path)
    c.add_argument('out',type=Path)
    c.add_argument('--limit',type=int,default=16)
    r=subs.add_parser('reconstruct')
    r.add_argument('target',type=Path)
    r.add_argument('seed',type=int)
    r.add_argument('iterations',type=int)
    r.add_argument('out',type=Path)
    r.add_argument('--soft',type=Path)
    args=parser.parse_args()
    if args.stage=='qualify':
        qualification(args.out)
    elif args.stage=='characterize':
        characterize(np.load(args.input,allow_pickle=False),args.out,args.limit)
    else:
        run_native(args.target,args.seed,args.iterations,args.out,keep_soft=args.soft)
