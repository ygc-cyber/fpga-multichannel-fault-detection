"""Scientific figures from the frozen B02 data and actual RTL/synthesis outputs."""
from pathlib import Path
import json,subprocess
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap,TwoSlopeNorm
from PIL import Image

ROOT=Path(__file__).resolve().parents[1];FIG=ROOT/'figures';FIG.mkdir(exist_ok=True)
FD=ROOT/'figure_source_data';FD.mkdir(exist_ok=True)
import os
fontdir=Path(os.environ.get('B02_FONT_DIR','/home/agent/.local/share/fonts/ei_01_02'))
for name in ['Times.TTF','Timesbd.TTF','Timesi.TTF','Timesbi.TTF']:
    if (fontdir/name).exists():font_manager.fontManager.addfont(str(fontdir/name))
font_manager.findfont('Times New Roman',fallback_to_default=False)
plt.rcParams.update({'font.family':'Times New Roman','mathtext.fontset':'custom','mathtext.rm':'Times New Roman','mathtext.it':'Times New Roman:italic','mathtext.bf':'Times New Roman:bold','font.size':9.5,'axes.labelsize':10,'xtick.labelsize':9,'ytick.labelsize':9,'legend.fontsize':8.6,'axes.linewidth':.7,'lines.linewidth':1.35,'svg.fonttype':'none','pdf.fonttype':42,'axes.spines.top':False,'axes.spines.right':False,'axes.labelcolor':'black','xtick.color':'black','ytick.color':'black','text.color':'black','figure.facecolor':'white','axes.facecolor':'white','savefig.facecolor':'white'})
COL={'Elastic':'#335F87','Serial':'#BB795F','Envelope-L1':'#335F87','Envelope-peak':'#598F88','Mean-L1':'#BB795F'}
D=np.load(ROOT/'data/processed/waveforms.npz');S=pd.read_csv(ROOT/'data/processed/record_scores.csv');M=json.loads((ROOT/'results_data.json').read_text())
RTL=pd.read_csv(ROOT/'hardware_complete/rtl_metrics.csv');SYN=pd.read_csv(ROOT/'hardware_complete/synthesis_metrics.csv')
meta=[]
def save(fig,key):
    fig.savefig(FIG/(key+'.png'),dpi=600)
    fig.savefig(FIG/(key+'.svg'))
    with Image.open(FIG/(key+'.png')) as im:im.convert('RGB').save(FIG/(key+'.tiff'),compression='tiff_lzw',dpi=(600,600))
    plt.close(fig)
def panel(key,label,zh,en):
    return {'label':label,'title_zh':zh,'title_en':en,'png':str(FIG/(key+'.png')),'tiff':str(FIG/(key+'.tiff')),'svg':str(FIG/(key+'.svg'))}
def axes(width=3.15,height=2.6):
    f,a=plt.subplots(figsize=(width,height));f.subplots_adjust(left=.18,right=.97,bottom=.22,top=.93);a.tick_params(direction='out',length=3,width=.65);return f,a
def grid(a):a.grid(axis='y',color='#d8dde1',lw=.45,alpha=.65,zorder=0)

# Graphviz computes the compact two-row data-path layout; circuit glyphs are rendered from those positions.
import sys
subprocess.run([sys.executable,str(ROOT/'source/make_method.py')],check=True)
meta.append({'number':1,'caption_zh':'通道标记弹性故障检测架构','caption_en':'Channel-tagged elastic fault detection architecture','kind':'method','layout':'single','panels':[panel('B02_F1','','','')],'source':'B02_architecture.dot; B02_architecture_layout.txt; envelope_core.v; detector_top.v','software':'Graphviz layout and Matplotlib circuit-symbol rendering'})

# Fig. 2: response evidence, two independent image objects.
t=D['time_s']*1e9;caltemp=D['calibration_temperatures_C'];fig,ax=axes();fig.subplots_adjust(top=.80,right=.94)
ax.fill_between(t,D['lower'][0],D['upper'][0],color='#D4DFE6',alpha=.8,label='Healthy envelope',linewidth=0)
for temp,c,ls in [(-40,'#335F87','-'),(27,'#598F88','--'),(125,'#BB795F',':')]:
    ix=np.flatnonzero(caltemp==temp)[0];ax.plot(t,D['calibration'][ix,0],color=c,ls=ls,label=f'{temp} °C',lw=1)
ax.set(xlabel='Source time (ns)',ylabel='Node 0 voltage (V)',xlim=(0,15),ylim=(-.15,5.8));ax.legend(loc='upper left',bbox_to_anchor=(.01,1.22),ncol=2,frameon=False,columnspacing=.7,handlelength=1.8);grid(ax)
save(fig,'B02_F2a');pd.DataFrame({'time_ns':t,'lower_V':D['lower'][0],'upper_V':D['upper'][0],**{f'{int(temp)}C_V':D['calibration'][i,0] for i,temp in enumerate(caltemp)}}).to_csv(FD/'B02_F2a.csv',index=False)
idx=int(S.index[S.record_id=='4thbitmux_100000ohm'][0]);fig,ax=axes();fig.subplots_adjust(top=.80,right=.94)
ax.fill_between(t,D['lower'][2],D['upper'][2],color='#D4DFE6',alpha=.8,label='Healthy envelope',linewidth=0)
ax.plot(t,D['signals'][idx,2],'-o',ms=2.6,markevery=np.arange(105,131),color='#BB795F',label='MUX4, 100 kΩ',lw=1.25)
ax.set(xlabel='Source time (ns)',ylabel='Node 2 voltage (V)',xlim=(5.8,8.0),ylim=(-.15,5.8));ax.legend(loc='upper left',bbox_to_anchor=(.01,1.2),frameon=False);grid(ax)
save(fig,'B02_F2b');pd.DataFrame({'time_ns':t,'lower_V':D['lower'][2],'upper_V':D['upper'][2],'fault_V':D['signals'][idx,2]}).to_csv(FD/'B02_F2b.csv',index=False)
meta.append({'number':2,'caption_zh':'正常温度包络与局部故障响应','caption_en':'Healthy temperature envelopes and localized fault responses','kind':'result','panels':[panel('B02_F2a','a','温度变化下的输出响应','Output responses across temperature'),panel('B02_F2b','b','局部跃迁偏移','Localized transition shift')]})

# Fig. 3: ROC and location-resistance score map.
fig,ax=axes();styles=['-','--',':']
for method,ls in zip(['Envelope-L1','Envelope-peak','Mean-L1'],styles):
    d=pd.read_csv(ROOT/f'data/processed/roc_{method}.csv');auc=next(x['AUROC'] for x in M['metrics'] if x['method']==method)
    ax.plot(d.false_positive_rate,d.true_positive_rate,drawstyle='steps-post',color=COL[method],ls=ls,label=f'{method}  {auc:.4f}',lw=1.5)
ax.plot([0,1],[0,1],color='#B7BDC2',ls='--',lw=.7);ax.set(xlabel='False-positive rate (–)',ylabel='True-positive rate (–)',xlim=(-.015,1.02),ylim=(-.015,1.04));ax.legend(loc='lower right',frameon=False,fontsize=8);grid(ax);save(fig,'B02_F3a')
pd.concat([pd.read_csv(ROOT/f'data/processed/roc_{method}.csv').assign(method=method) for method in COL if method.startswith('Envelope') or method=='Mean-L1']).to_csv(FD/'B02_F3a.csv',index=False)
z=S[S.label==1].pivot(index='location',columns='resistance_ohm',values='score_Envelope-L1');ratio=np.log10(np.maximum(z.values,1e-8)/M['metrics'][0]['threshold_V'])
fig,ax=plt.subplots(figsize=(3.15,2.6));fig.subplots_adjust(left=.25,right=.81,bottom=.25,top=.96)
cmap=LinearSegmentedColormap.from_list('score_map',['#416A89','#D7E3E9','#F3F1E7','#D8A48A','#9B594F'])
im=ax.imshow(ratio,aspect='auto',cmap=cmap,norm=TwoSlopeNorm(vmin=-4,vcenter=0,vmax=2),interpolation='nearest')
ax.set_yticks(range(5),['Bit1','MUX1','AND3','AND4','MUX4']);ax.set_xticks(range(9),['5']+[r'$10^{'+str(k)+'}$' for k in range(2,10)],rotation=45,ha='right');ax.set(xlabel='Injected resistance (Ω)',ylabel='Fault location')
for r,c in np.argwhere(ratio<0):ax.plot(c,r,'o',ms=4,mfc='none',mec='black',mew=.8)
cb=fig.colorbar(im,ax=ax,fraction=.05,pad=.035);cb.set_label(r'$\log_{10}(s/\tau)$',fontsize=9);cb.ax.tick_params(labelsize=8)
save(fig,'B02_F3b');z.to_csv(FD/'B02_F3b.csv')
meta.append({'number':3,'caption_zh':'故障判别与参数分布','caption_en':'Fault discrimination and parameter distributions','kind':'result','panels':[panel('B02_F3a','a','受试者工作特征曲线','Receiver operating characteristic curves'),panel('B02_F3b','b','故障分数分布','Distribution of fault scores')]})

# Fig. 4: exact score-error distribution, all test cases.
fig,ax=axes(6.3,2.65);fig.subplots_adjust(left=.10,right=.98,bottom=.23,top=.95)
errrows=[];colors=['#A56C60','#AE9B66','#689486','#557DA0','#494F78']
for bits,c in zip([8,10,12,14,16],colors):
    errors=np.abs(S[f'score_Q{bits}']-S['score_Envelope-L1'])*1e6
    for i,e in enumerate(errors):errrows.append({'bits':bits,'record_id':S.record_id.iloc[i],'absolute_error_uV':e})
    e=np.sort(np.maximum(errors,1e-4));y=np.arange(1,len(e)+1)/len(e)
    ax.step(e,y,where='post',color=c,label=f'{bits} bit',lw=1.5)
ax.set_xscale('log');ax.set(xlabel='Absolute fixed-point score error (µV)',ylabel='Empirical cumulative probability (–)',ylim=(0,1.05),xlim=(1e-3,1e3));ax.legend(frameon=False,loc='upper left',ncol=5,columnspacing=1.3);grid(ax)
save(fig,'B02_F4');pd.DataFrame(errrows).to_csv(FD/'B02_F4.csv',index=False)
meta.append({'number':4,'caption_zh':'定点残差误差分布','caption_en':'Distributions of fixed-point residual error','kind':'result','layout':'single','panels':[panel('B02_F4','','','')]})

# Fig. 5: capacity and observed batch completion time.
rows=[]
for C in [4,8,16,32]:
    for method,prefix in [('Elastic','elastic'),('Serial','serial')]:
        rr=RTL[(RTL.architecture==method)&(RTL.channels==C)&(~RTL.backpressure)].iloc[0]
        ff=pd.read_csv(ROOT/f'hardware_complete/{prefix}_c{C}_stall0_e1_p0_outputs.csv')
        rows.append({'channels':C,'architecture':method,'per_channel_Msamples_s_at100MHz':100*rr.throughput_samples_per_cycle/C,'first_batch_latency_us_at100MHz':float(ff.iloc[C//4-1].output_cycle)*.01})
sc=pd.DataFrame(rows);sc.to_csv(FD/'B02_F5.csv',index=False)
for key,y,label in [('B02_F5a','per_channel_Msamples_s_at100MHz','Per-channel rate (MSamples/s)'),('B02_F5b','first_batch_latency_us_at100MHz','Batch latency at 100 MHz (µs)')]:
    fig,ax=axes()
    for method,marker,ls in [('Elastic','o','-'),('Serial','s','--')]:
        d=sc[sc.architecture==method];ax.plot(d.channels,d[y],ls=ls,marker=marker,color=COL[method],ms=4,mfc='white',mew=1.2,label=method)
    ax.set(xlabel='Configured channels (–)',ylabel=label,xticks=[4,8,16,32]);ax.set_xlim(2,35);ax.margins(y=.14);ax.legend(frameon=False,loc='upper right' if key.endswith('a') else 'upper left');grid(ax);save(fig,key)
meta.append({'number':5,'caption_zh':'通道扩展下的处理能力','caption_en':'Processing capacity across channel configurations','kind':'result','panels':[panel('B02_F5a','a','单通道采样处理率','Per-channel sample processing rate'),panel('B02_F5b','b','批次处理延迟','Batch completion latency')]})

# Fig. 6: cycle-accurate interface trace and latency distribution.
tr=pd.read_csv(ROOT/'hardware_complete/elastic_c16_stall1_e1_p0_trace.csv');bad=tr[(tr.output_valid==1)&(tr.output_ready==0)]
start=int(bad.cycle.iloc[0])-8;stop=start+45;tr=tr[(tr.cycle>=start)&(tr.cycle<=stop)];tr.to_csv(FD/'B02_F6a.csv',index=False)
fig,ax=axes(3.15,2.55);fig.subplots_adjust(left=.23,right=.97,bottom=.22,top=.94)
for j,(col,label,c) in enumerate([('input_ready','Input ready','#335F87'),('output_valid','Output valid','#BB795F'),('output_ready','Output ready','#598F88')]):
    ax.step(tr.cycle,tr[col]+j*1.7,where='post',color=c,lw=1.35)
    ax.hlines(j*1.7,[start],[stop],color='#BBC2C7',lw=.4)
ax.set_yticks([.5,2.2,3.9],['Input ready','Output valid','Output ready']);ax.set(xlabel='Clock cycle (–)',ylim=(-.35,4.75),xlim=(start,stop));ax.tick_params(axis='y',length=0);ax.spines['left'].set_visible(False)
ax.set_xticks(np.arange((start//10+1)*10,stop,10));save(fig,'B02_F6a')
fig,ax=axes();latrows=[]
for prefix,label,c,ls in [('elastic_c16_stall1_e1_p0','Elastic','#335F87','-'),('serial_c16_stall1_e1_p0','Serial','#BB795F','--'),('elastic_c16_stall1_e1_p1','Elastic, shuffled','#598F88',':')]:
    d=pd.read_csv(ROOT/f'hardware_complete/{prefix}_outputs.csv');v=np.sort(d.latency_cycles);ax.step(v,np.arange(1,len(v)+1)/len(v),where='post',label=label,color=c,ls=ls,lw=1.5)
    latrows.extend([{'architecture':label,'latency_cycles':int(x)} for x in d.latency_cycles])
ax.set(xlabel='Terminal latency (cycles)',ylabel='Empirical cumulative probability (–)',xlim=(0,29),ylim=(0,1.05));ax.legend(frameon=False,loc='lower right',fontsize=8);grid(ax);save(fig,'B02_F6b');pd.DataFrame(latrows).to_csv(FD/'B02_F6b.csv',index=False)
meta.append({'number':6,'caption_zh':'背压控制与输出时延','caption_en':'Backpressure control and output latency','kind':'result','panels':[panel('B02_F6a','a','接口握手时序','Interface handshake timing'),panel('B02_F6b','b','终端时延分布','Terminal latency distributions')]})

# Fig. 7: real mapped xc7 resources, no fitted or fabricated utilization.
for key,y,label in [('B02_F7a','LUT','Mapped LUTs (count)'),('B02_F7b','FF','Mapped flip-flops (count)')]:
    fig,ax=axes()
    for method,mark,ls in [('Elastic','o','-'),('Serial','s','--')]:
        d=SYN[(SYN.architecture==method)&(SYN.data_bits==16)];ax.plot(d.channels,d[y],color=COL[method],marker=mark,ls=ls,ms=4.2,mfc='white',mew=1.1,label=method)
    ax.set(xlabel='Configured channels (–)',ylabel=label,xticks=[4,8,16,32],xlim=(2,35));ax.margins(y=.16);ax.legend(frameon=False,loc='upper left');grid(ax);save(fig,key)
SYN.to_csv(FD/'B02_F7.csv',index=False)
meta.append({'number':7,'caption_zh':'逻辑资源随通道数的变化','caption_en':'Logic resources across channel configurations','kind':'result','panels':[panel('B02_F7a','a','查找表开销','Look-up table cost'),panel('B02_F7b','b','寄存器开销','Flip-flop cost')]})
for m in meta:
    for p in m['panels']:
        with Image.open(p['png']) as im:p['pixels']=list(im.size)
        p['dpi']=600
    m.setdefault('software','Matplotlib')
(ROOT/'figures_metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
print(json.dumps({'figures':len(meta),'groups':sum(len(x['panels'])>1 for x in meta),'panels':sum(len(x['panels']) for x in meta)},indent=2))
