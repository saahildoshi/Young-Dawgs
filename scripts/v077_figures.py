"""Render registered F1 outcome plots from compact observed data."""
import argparse
from collections import Counter
from statistics import mean

from matplotlib import pyplot as plt
import numpy as np

from scripts.v070_protocol import read,sha,write
from scripts.v077_analysis import ANALYSIS
from scripts.v077_protocol import V076
from scripts.v077_reporting import COLORS,FIG,LABELS,export
from scripts.v077_targets import TARGETS

METHODS=tuple(LABELS)


def framework():
    fig,ax=plt.subplots(figsize=(11,3.7),layout='constrained')
    ax.axis('off')
    stages=[
        (.17,.70,'Historical P3','Fixed two-phase catalog\nScalar vertical modulus\nRegistered feedback comparison'),
        (.49,.70,'F1 exact-composition catalog','Transverse fiber cross-sections\nExplicit void phase\nIndependent X and Y tests'),
        (.83,.70,'F1 task qualification','Vertical modulus\nDirectional modulus pair\nVertical modulus and matrix stress'),
        (.49,.25,'Common analysis structure','Initial design → four development queries → final recommendation\nSeparate held-out realizations and native verification')]
    for x,y,head,text in stages:
        ax.text(x,y,head+'\n\n'+text,transform=ax.transAxes,ha='center',va='center',fontsize=10,
                bbox={'facecolor':'#edf3f3','edgecolor':COLORS[0],'boxstyle':'round,pad=.65'})
    for x,y,a,b in ((.30,.70,.35,.70),(.63,.70,.69,.70),(.49,.49,.49,.38)):
        ax.annotate('',xy=(a,b),xytext=(x,y),xycoords='axes fraction',
                    arrowprops={'arrowstyle':'->','color':COLORS[0],'linewidth':1.5})
    ax.set_title('Schematic study framework and candidate objectives',fontsize=14)
    export(fig,'01_cross_family_framework')


def trajectory_figures(measured):
    table=measured['primary']
    tasks=list(table['methods'])
    fig,axs=plt.subplots(2,len(tasks),figsize=(4.1*len(tasks),6.2),squeeze=False,sharey=True,layout='constrained')
    for i,task in enumerate(tasks):
        for j,method in enumerate(METHODS):
            rows=[r for r in table['trajectory_rows'] if (r['task'],r['method'])==(task,method)]
            if not rows:continue
            for k,(key,title) in enumerate((('development_query_losses','Development query'),('heldout_decision_losses','Retrospective held-out decision'))):
                a=axs[k,i]
                series=np.asarray([[np.nan if v is None else 100*v for v in row[key]] for row in rows])
                x=np.arange(series.shape[1])+1
                for values in series:a.plot(x,values,color=COLORS[j],lw=.7,alpha=.16)
                counts=np.isfinite(series).sum(axis=0)
                mids=np.divide(np.nansum(series,axis=0),counts,out=np.full(len(counts),np.nan),where=counts>0)
                a.plot(x,mids,'o-',ms=3,color=COLORS[j],label=LABELS[method])
                a.set(xlabel=title,xticks=x,ylim=(0,10.4))
        axs[0,i].set_title(task)
    axs[0,0].set_ylabel('Capped task loss (%)');axs[1,0].set_ylabel('Capped task loss (%)')
    axs[0,-1].legend(frameon=False,fontsize=7)
    export(fig,'07_measured_optimization_trajectories')

    fig,axs=plt.subplots(len(tasks),2,figsize=(10,3.*len(tasks)),squeeze=False,layout='constrained')
    for i,task in enumerate(tasks):
        methods=table['methods'][task]
        names=[m for m in METHODS if m in methods]
        colors=[COLORS[METHODS.index(m)] for m in names]
        labels=[LABELS[m] for m in names]
        for j,(key,label) in enumerate((('mean_final_loss','Mean held-out loss (%)'),('mean_hit2','Joint hit rate (%)'))):
            a=axs[i,j]
            a.barh(labels,[100*methods[m][key] for m in names],color=colors)
            a.invert_yaxis()
            a.set(xlabel=label,title=task)
    export(fig,'08_method_comparison_by_task')


def feedback_figures(measured):
    table=measured['primary']
    effects=table['task_effects']
    pairs=table['matched_pairs']
    fig,axs=plt.subplots(1,len(effects),figsize=(4.*len(effects),4.2),squeeze=False,layout='constrained',sharey=True)
    for i,(task,summary) in enumerate(effects.items()):
        ax=axs[0,i]
        group=[r for r in pairs if r['task']==task]
        y=[100*r['effect'] for r in group]
        ax.axhline(0,color='#666',lw=.8)
        ax.scatter(range(1,len(y)+1),y,color=COLORS[0])
        if summary['estimate'] is not None:ax.axhline(100*summary['estimate'],color=COLORS[1],lw=1.1,ls='--')
        ax.set(title=task,xlabel='Registered pair',xticks=list(range(1,len(y)+1)))
    axs[0,0].set_ylabel('IF minus NF improvement (percentage points)')
    export(fig,'09_matched_feedback_effects')

    names=list(effects)
    vals=[effects[t]['estimate'] for t in names]
    err=[effects[t]['SD'] for t in names]
    contrast=table['complexity_contrast']
    if contrast and contrast['estimate'] is not None:
        names.append('Registered\ncomplexity contrast');vals.append(contrast['estimate']);err.append(None)
    fig,ax=plt.subplots(figsize=(8,3.8),layout='constrained')
    ax.axhline(0,color='#777',lw=.8)
    for i,(value,sd) in enumerate(zip(vals,err)):
        if value is not None:ax.errorbar(i,100*value,yerr=None if sd is None else 100*sd,fmt='o',capsize=4,color=COLORS[0])
    ax.set(xticks=range(len(names)),xticklabels=names,ylabel='Paired effect (percentage points)')
    ax.set_title('Task effects with between-pair standard deviation')
    if not contrast:ax.text(.02,.04,'Three-task contrast unavailable under registered qualification.',transform=ax.transAxes,fontsize=8)
    export(fig,'10_task_dependent_feedback')


def pareto(measured):
    p=measured['primary']
    known=read(TARGETS)['objectives']
    tasks=[t for t in ('T2','T3') if t in known]
    if not tasks:return
    fig,axes=plt.subplots(1,len(tasks),figsize=(5.2*len(tasks),4.7),squeeze=False,layout='constrained')
    data={}
    for ax,task in zip(axes[0],tasks):
        points={}
        for cfg,row in p['catalog_scores'][task].items():
            valid=[r for r in row['attempts'] if r['scored']]
            if not valid:continue
            x=mean(abs(r['ey']) for r in valid)
            y=mean(abs(r['ex']) if task=='T2' else r['violation'] for r in valid)
            points[cfg]=(x,y)
        from scripts.v077_analysis import nondominated
        front=nondominated(points)
        data[task]={'measured_coordinates':points,'nondominated':front,'catalog_scores_complete':measured['empirical_pareto']['catalog_complete']}
        selected=Counter((t['decisions'][-1]) for t in p['trajectory_rows'] if t['task']==task)
        for cfg,(x,y) in points.items():
            ax.scatter(100*x,100*y,s=22+12*selected[cfg],alpha=.68,
                       color=COLORS[1] if cfg in front else COLORS[0],edgecolor='white',lw=.5)
            ax.annotate(cfg,(100*x,100*y),xytext=(4,3),textcoords='offset points',fontsize=7)
        ax.set(xlabel='Mean |vertical relative error| (%)',
               ylabel='Mean |horizontal relative error| (%)' if task=='T2' else 'Mean stress-limit violation (%)',title=task)
    fig.suptitle('Observed finite-catalog fronts and final recommendation counts')
    export(fig,'11_empirical_pareto_tradeoffs')
    write(FIG/'11_MEASURED_FRONT.json',data)


def historical(measured):
    old=read(V076/'analysis/MEASURED_RESULTS.json')['primary']['overall']
    f1=measured['primary']['overall']
    labels=['P3 v0.7.6\nHistorical scalar cohort','F1 v0.7.7\nRegistered tasks']
    fig,ax=plt.subplots(figsize=(7.5,4),layout='constrained')
    values=[old['mean_effect'],f1['estimate']]
    ax.axhline(0,color='#777',lw=.9)
    for i,(number,color) in enumerate(zip(values,COLORS)):
        if number is not None:ax.scatter(i,100*number,s=95,c=color)
    ax.set(xticks=(0,1),xticklabels=labels,xlim=(-.5,1.5),
           ylabel='IF minus NF improvement (percentage points)')
    ax.set_title('Separate historical and current matched estimates')
    ax.text(.02,.045,'Distinct studies and target definitions. Estimates remain separate.',transform=ax.transAxes,fontsize=8)
    export(fig,'14_cross_family_scientific_comparison')
    write(FIG/'14_SOURCE_IDENTITIES.json',{'historical':sha(V076/'analysis/MEASURED_RESULTS.json'),'F1':sha(ANALYSIS)})


def outcomes():
    observed=read(ANALYSIS)
    trajectory_figures(observed)
    feedback_figures(observed)
    pareto(observed)
    historical(observed)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('framework','outcomes'))
    globals()[cli.parse_args().stage]()
