"""Generate the two report plots from saved analysis tables."""
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, ScalarFormatter
from .common import ROOT, read_csv, read_json
from .enhancement_common import upgrade_plan

plt.rcParams.update({'font.size':8,'axes.titlesize':8,'axes.labelsize':8,'xtick.labelsize':8,'ytick.labelsize':8,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'savefig.bbox':None})


def save(fig,name):
    (ROOT / "figures").mkdir(parents=True, exist_ok=True)
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    artists=[]
    for ax in fig.axes:
        artists.extend(ax.texts)
        if ax.axison:
            artists.extend([*ax.get_xticklabels(),*ax.get_yticklabels(),ax.xaxis.label,ax.yaxis.label])
        legend=ax.get_legend()
        if legend is not None:artists.append(legend)
    artists.extend(fig.legends)
    for artist in artists:
        if hasattr(artist,'get_text') and not artist.get_text():continue
        box=artist.get_window_extent(renderer)
        if box.width and box.height:
            assert box.x0>=-.5 and box.y0>=-.5 and box.x1<=fig.bbox.width+.5 and box.y1<=fig.bbox.height+.5,(name,type(artist).__name__,box)
    for legend in fig.legends:
        for ax in fig.axes:
            assert not legend.get_window_extent(renderer).overlaps(ax.xaxis.label.get_window_extent(renderer)),name
    for ext in ['pdf','png']:
        fig.savefig(ROOT/f'figures/{name}.{ext}',dpi=240)
    plt.close(fig)


def rq1():
    rows=read_csv(ROOT/'data/results_rq1.csv')
    fig,ax=plt.subplots(figsize=(3.45,2.28))
    fig.subplots_adjust(left=.34,right=.96,top=.96,bottom=.40)
    palette=['#167d9a','#b65c38']
    for i,(metric,label) in enumerate([('operation_prevalence','Operation specified'),('linked_safeguard_prevalence','Safeguard given operation')]):
        for j,code in enumerate(['O1','O2','O3','O4']):
            r=next(x for x in rows if x['metric']==metric and x['operation']==code)
            if r['estimate'] == '':
                continue
            p = float(r['estimate']) * 100
            y=j+(-.13 if i==0 else .13)
            if r['ci_low'] != '' and r['ci_high'] != '':
                lo, hi = float(r['ci_low']) * 100, float(r['ci_high']) * 100
                ax.plot([lo,hi],[y,y],color=palette[i],lw=1.4)
            ax.scatter([p],[y],s=19,marker='o' if i==0 else 's',color=palette[i],label=label if j==0 else None,zorder=3)
    ax.set_yticks(range(4),['O1: Execution','O2: Network/API','O3: Secrets','O4: State change'])
    ax.invert_yaxis();ax.set_ylim(3.5,-.5)
    ax.set(xlim=(0,100),xlabel='Weighted percentage (95% CI)')
    ax.set_xticks([0,25,50,75,100]);ax.grid(axis='x',alpha=.16)
    handles,labels=ax.get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',bbox_to_anchor=(.5,.005),ncol=1,frameon=False,fontsize=8,handletextpad=.4,labelspacing=.3)
    save(fig,'report_rq1_operations')


def tail_ticks(maxima,base=(2,5,10)):
    """Log-axis ticks: fixed reference points below the data plus each group's observed maximum."""
    top=max(maxima)
    ticks={t for t in base if t<=top}|set(maxima)
    # Drop a reference tick that would crowd an observed maximum on the log axis.
    return sorted(t for t in ticks if t in maxima or all(abs(np.log10(t/m))>.12 for m in maxima))


def tail():
    rows=read_csv(ROOT/'data/enhanced_intensity_ccdf.csv')
    n=read_json(ROOT/'data/enhanced_intensity_metadata.json')['reused_group_n']
    fig,ax=plt.subplots(figsize=(3.45,2.2))
    fig.subplots_adjust(left=.20,right=.96,bottom=.25,top=.95)
    maxima=[]
    for group,label,color in [('present',f"Safeguard present (n={n['present']})",'#167d9a'),('none',f"None identified (n={n['none']})",'#b65c38')]:
        rs=[r for r in rows if r['group']==group and float(r['weighted_ccdf'])>0]
        maxima.append(max(int(r['n_repos']) for r in rs))
        ax.step([int(r['n_repos']) for r in rs],[float(r['weighted_ccdf']) for r in rs],where='pre',label=label,color=color,lw=1.35,linestyle='-' if group=='present' else '--')
        band=[r for r in rs if r['ci_low'] and float(r['ci_low'])>0]
        ax.fill_between([int(r['n_repos']) for r in band],[float(r['ci_low']) for r in band],[float(r['ci_high']) for r in band],step='pre',color=color,alpha=.10,lw=0)
    ax.set(xscale='log',yscale='log',xlim=(1.8,max(maxima)*1.15),ylim=(.008,1.12),xlabel='Distinct repositories, x',ylabel='Conditional tail probability')
    ax.set_xticks(tail_ticks(maxima));ax.xaxis.set_major_formatter(ScalarFormatter())
    ax.set_yticks([.01,.1,1]);ax.yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
    ax.tick_params(which='minor',bottom=False,left=False)
    ax.legend(loc='upper right',frameon=False,fontsize=8,handlelength=1.3,borderaxespad=.15,labelspacing=.25)
    save(fig,'report_rq2_intensity')


def generate():
    upgrade_plan()
    rq1();tail()
    print('Rendered two paper-size PDF plots; the method diagram is drawn natively by TikZ.')


if __name__=='__main__':generate()
