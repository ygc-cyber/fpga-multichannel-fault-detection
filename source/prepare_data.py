"""Reproducible preparation and detector evaluation for B02.
All input records are public circuit-simulation outputs, frozen by commit.
No generated response is labelled as a physical measurement.
"""
from pathlib import Path
import json, hashlib, re, sys
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, roc_curve, average_precision_score, confusion_matrix

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'data/raw'
OUT=ROOT/'data/processed'
OUT.mkdir(parents=True,exist_ok=True)
N=256
TIME=np.linspace(0,15e-9,N,endpoint=True)
SCALE=65535/5.2
FRACTION=16
COLUMNS=[node+' '+axis for node in ['/net039','/net010','/net09','/net08'] for axis in ['X','Y']]
normal_paths=list((RAW/'ADC/RAW/tempsweep/Non_Anomalous').glob('*.csv'))
fault_paths=sorted((RAW/'ADC/RAW/shorttrans').glob('*/*.csv'))
merged_cases=None
# The compact delivery preserves every selected source value and solver time.
# It can be evaluated offline without restoring the 81 original CSV files.
if not normal_paths or not fault_paths:
    if not ((OUT/'data_split.csv').is_file() and (OUT/'B02_original_selected_nodes.csv').is_file()):
        raise FileNotFoundError(
            'Run source/download_adc.py or place the two compact input CSVs in data/processed.'
        )
    catalog=pd.read_csv(OUT/'data_split.csv')
    catalog['path']=catalog['path'].str.replace('\\','/',regex=False)
    merged=pd.read_csv(OUT/'B02_original_selected_nodes.csv',float_precision='round_trip')
    merged_cases={k:v[COLUMNS].reset_index(drop=True) for k,v in merged.groupby('source_case',sort=False)}
    path_case=dict(zip(catalog['path'],catalog['record_id']))
    normal_paths=[RAW/q for q in catalog['path'] if '/tempsweep/Non_Anomalous/' in q]
    fault_paths=sorted(RAW/q for q in catalog['path'] if '/shorttrans/' in q)

def source_frame(p):
    if merged_cases is None:
        return pd.read_csv(p,usecols=COLUMNS)
    return merged_cases[path_case[p.relative_to(RAW).as_posix()]].copy()

def read_record(p):
    d=source_frame(p)
    ys=[]
    for c,node in enumerate(['/net039','/net010','/net09','/net08']):
        xy=d[[node+' X',node+' Y']].dropna().values
        order=np.argsort(xy[:,0],kind='stable');xy=xy[order]
        # Duplicate times retain the final circuit-solver value.
        _,rev=np.unique(xy[::-1,0],return_index=True)
        xy=xy[np.sort(len(xy)-1-rev)]
        ys.append(np.interp(TIME,xy[:,0],xy[:,1]))
    return np.array(ys),len(d)

normal=[]
for p in normal_paths:
    temp=int(re.search(r'-?\d+',p.stem).group())
    y,n=read_record(p);normal.append((temp,y,n,p))
normal.sort(key=lambda x:x[0])
cal=[r for i,r in enumerate(normal) if i%2==0]
held=[r for i,r in enumerate(normal) if i%2==1]
cal_y=np.stack([r[1] for r in cal]);held_y=np.stack([r[1] for r in held])
lo=cal_y.min(axis=0);hi=cal_y.max(axis=0);mean=cal_y.mean(axis=0)
def score(a,l,h,m,method='Envelope-L1'):
    if method=='Envelope-L1': return np.maximum(np.maximum(l-a,a-h),0).mean(axis=(1,2))
    if method=='Envelope-peak': return np.maximum(np.maximum(l-a,a-h),0).max(axis=(1,2))
    if method=='Mean-L1': return np.abs(a-m).mean(axis=(1,2))
    raise ValueError(method)

methods=['Envelope-L1','Envelope-peak','Mean-L1']
thresholds={};loo_values={}
for method in methods:
    ss=[]
    for i in range(len(cal_y)):
        subset=np.delete(cal_y,i,axis=0)
        ss.append(score(cal_y[i:i+1],subset.min(0),subset.max(0),subset.mean(0),method)[0])
    loo_values[method]=ss
    thresholds[method]=float(np.quantile(ss,.95,method='higher'))

faults=[]
for p in fault_paths:
    y,n=read_record(p)
    z=p.stem.lower().replace('ohm','')
    unit={'k':1e3,'m':1e6,'g':1e9}
    resistance=float(z[:-1])*unit[z[-1]] if z[-1] in unit else float(z)
    faults.append((p.parent.name,resistance,y,n,p))
all_y=np.concatenate([held_y,np.stack([r[2] for r in faults])])
labels=np.r_[np.zeros(len(held),int),np.ones(len(faults),int)]
rows=[]
for i,r in enumerate(held): rows.append({'record_id':f'healthy_{r[0]}C','label':0,'location':'healthy','resistance_ohm':np.nan,'temperature_C':r[0],'split':'test','original_points':r[2],'path':str(r[3].relative_to(RAW))})
for i,r in enumerate(faults):rows.append({'record_id':f'{r[0]}_{r[1]:g}ohm','label':1,'location':r[0],'resistance_ohm':r[1],'temperature_C':np.nan,'split':'test','original_points':r[3],'path':str(r[4].relative_to(RAW))})
data=pd.DataFrame(rows)
metrics=[]
for method in methods:
    s=score(all_y,lo,hi,mean,method); pred=(s>thresholds[method]).astype(int)
    cm=confusion_matrix(labels,pred,labels=[0,1]);tn,fp,fn,tp=cm.ravel()
    data['score_'+method]=s;data['prediction_'+method]=pred
    metrics.append({'method':method,'threshold_V':thresholds[method],'AUROC':float(roc_auc_score(labels,s)), 'AP':float(average_precision_score(labels,s)), 'TP':int(tp),'TN':int(tn),'FP':int(fp),'FN':int(fn),'sensitivity':float(tp/(tp+fn)),'specificity':float(tn/(tn+fp)),'balanced_accuracy':float((tp/(tp+fn)+tn/(tn+fp))/2)})
    fpr,tpr,th=roc_curve(labels,s)
    pd.DataFrame({'false_positive_rate':fpr,'true_positive_rate':tpr,'threshold_V':th}).to_csv(OUT/f'roc_{method}.csv',index=False)

# ADC representation: an offset unsigned range [-0.1,5.1] V, no clipping observed.
def quantize(x,bits):return np.rint((np.clip(x,-.1,5.1)+.1)*((2**bits-1)/5.2)).astype(np.int64)
qrows=[]
float_scores=score(all_y,lo,hi,mean)
for bits in [6,8,10,12,14,16]:
    scale=(2**bits-1)/5.2
    a=quantize(all_y,bits);l=quantize(lo,bits);h=quantize(hi,bits)
    # Lossless integer accumulation, threshold converted to summed code units.
    residual=np.maximum(np.maximum(l-a,a-h),0)
    scores=residual.sum((1,2))/scale/(4*N)
    threshold_sum=int(np.floor(thresholds['Envelope-L1']*scale*4*N))
    pred=(residual.sum((1,2))>threshold_sum)
    qrows.append({'bits':bits,'maximum_score_error_mV':float(np.max(np.abs(scores-float_scores))*1000),'mean_score_error_mV':float(np.mean(np.abs(scores-float_scores))*1000),'decision_disagreements':int(np.sum(pred!=data['prediction_Envelope-L1'].values)),'AUROC':float(roc_auc_score(labels,scores)),'threshold_sum_codes':threshold_sum})
    data[f'score_Q{bits}']=scores

np.savez_compressed(OUT/'waveforms.npz',time_s=TIME,calibration=cal_y,calibration_temperatures_C=np.array([r[0] for r in cal]),signals=all_y,labels=labels,lower=lo,upper=hi,mean=mean,q16=quantize(all_y,16),lower_q16=quantize(lo,16),upper_q16=quantize(hi,16))
data.to_csv(OUT/'record_scores.csv',index=False)
pd.DataFrame(metrics).to_csv(OUT/'detector_metrics.csv',index=False)
pd.DataFrame(qrows).to_csv(OUT/'precision_sweep.csv',index=False)
pd.DataFrame(loo_values).to_csv(OUT/'calibration_leave_one_out.csv',index=False)
pd.DataFrame({'time_ns':TIME*1e9, **{f'lower_node{k}_V':lo[k] for k in range(4)},**{f'upper_node{k}_V':hi[k] for k in range(4)}}).to_csv(OUT/'template.csv',index=False)
calrows=[{'record_id':f'healthy_{r[0]}C','temperature_C':r[0],'split':'calibration','original_points':r[2],'path':str(r[3].relative_to(RAW))} for r in cal]
pd.concat([pd.DataFrame(calrows),data[['record_id','temperature_C','split','original_points','path']]],ignore_index=True).to_csv(OUT/'data_split.csv',index=False)
summary={'n_calibration':len(cal),'n_test_healthy':len(held),'n_fault_cases':len(faults),'n_total_unique_cases':len(cal)+len(held)+len(faults),'n_nodes':4,'samples_per_node':N,'source_time_ns':[0,15],'source_record_points_min':min([r[2] for r in normal]+[r[3] for r in faults]),'source_record_points_max':max([r[2] for r in normal]+[r[3] for r in faults]),'normal_temperatures_C':[r[0] for r in normal],'calibration_temperatures_C':[r[0] for r in cal],'test_temperatures_C':[r[0] for r in held],'fault_locations':sorted(set(r[0] for r in faults)),'resistances_ohm':sorted(set(r[1] for r in faults)),'source_voltage_range_V':[float(min(cal_y.min(),all_y.min())),float(max(cal_y.max(),all_y.max()))],'metrics':metrics,'precision':qrows,'protocol':'Deterministic alternating normal-temperature calibration and test split. Test faults are never used in fitting or threshold selection. All four nodes from one case stay in one partition. Nominal 27 C duplicate excluded.'}
(ROOT/'results_data.json').write_text(json.dumps(summary,indent=2))
raw_frames=[]
for temp,y,n,p in normal:
    d=source_frame(p)
    d.insert(0,'source_case',f'healthy_{temp}C');raw_frames.append(d)
for location,resistance,y,n,p in faults:
    d=source_frame(p)
    d.insert(0,'source_case',f'{location}_{resistance:g}ohm');raw_frames.append(d)
pd.concat(raw_frames,ignore_index=True).to_csv(OUT/'B02_original_selected_nodes.csv',index=False)
print(json.dumps(summary,indent=2))
