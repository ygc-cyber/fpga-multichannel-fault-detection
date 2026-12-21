"""Complete hardware tests and synthesis: all scores, tags and fault flags."""
from pathlib import Path
import json,os,subprocess,re,sys
import numpy as np
import pandas as pd
import run_hardware as base
ROOT=base.ROOT;RUN=ROOT/'hardware_complete';RUN.mkdir(exist_ok=True)
BIN=base.BIN;SRC=base.SRC;IVLIB=base.IVLIB;DATA=base.DATA
THRESHOLD=int(np.floor(json.loads((ROOT/'results_data.json').read_text())['metrics'][0]['threshold_V']*65535/5.2*1024))

def simulate(serial,C,stall,elastic=1,permute=False):
    original,_,ntok,_=base.build_vectors(C)
    vec=np.loadtxt(original,dtype=int)
    if permute:
        # Randomize each complete sample-round; retain per-node sample ordering.
        rng=np.random.default_rng(20261114)
        offset=0
        ncases=DATA['q16'].shape[0];nphase=DATA['q16'].shape[2]
        for batch in range(0,ncases,C//4):
            active=4*min(C//4,ncases-batch)
            for phase in range(nphase):
                start=offset+phase*active;stop=start+active
                vec[start:stop]=vec[start:stop][rng.permutation(active)]
            offset+=active*nphase
    name=f'{"serial" if serial else "elastic"}_c{C}_stall{int(stall)}_e{elastic}_p{int(permute)}'
    vp=RUN/f'{name}_vectors.txt';np.savetxt(vp,vec,fmt='%d')
    # Scoreboard follows four-node completion masks, not arrival order.
    acc=np.zeros(C,dtype=np.int64);site=np.zeros(C//4,dtype=np.int64);mask=np.zeros(C//4,int);expected=[]
    for i,(ch,x,lo,hi,first,last) in enumerate(vec):
        r=max(int(lo-x),int(x-hi),0)
        acc[ch]=(0 if first else acc[ch])+r
        if last:
            st=ch//4;site[st]+=acc[ch];mask[st]|=1<<(ch%4)
            if mask[st]==15:
                expected.append([st,site[st],i]);mask[st]=0;site[st]=0
    ep=RUN/f'{name}_expected.txt';np.savetxt(ep,np.array(expected),fmt='%d')
    tb=base.TB.replace('localparam C=CHANNELS','localparam C='+str(C))
    tb=tb.replace('wire [23:0] score;','wire [25:0] score;wire fault;')
    tb=tb.replace('CORE #(.CHANNELS(C),.DATA_W(16)) dut(clk,rst,iv,ir,ch,x,lo,hi,first,last,ov,ordy,och,score);',f'detector_top #(.CHANNELS(C),.DATA_W(16),.SERIAL({serial}),.ELASTIC({elastic}),.THRESHOLD({THRESHOLD})) dut(clk,rst,iv,ir,ch,x,lo,hi,first,last,ov,ordy,och,score,fault);')
    tb=tb.replace('score!=es)','score!=es||fault!=(es>'+str(THRESHOLD)+'))')
    tb=tb.replace('output_cycle,latency_cycles','output_cycle,latency_cycles,fault')
    tb=tb.replace('$fdisplay(outputf,"%0d,%0d,%0d,%0d,%0d,%0d",oidx,och,score,input_time[et],cycle,cycle-input_time[et]);','$fdisplay(outputf,"%0d,%0d,%0d,%0d,%0d,%0d,%0d",oidx,och,score,input_time[et],cycle,cycle-input_time[et],fault);')
    tb=tb.replace('integer tokens=0,errors=0','reg held=0;reg [25:0] held_score;reg [5:0] held_ch;reg held_fault;\ninteger tokens=0,errors=0')
    tb=tb.replace('if(iv&&!ir)stalls=stalls+1;',f'if(held && {elastic} && (!ov||score!=held_score||och!=held_ch||fault!=held_fault))errors=errors+1;\n held=(ov&&!ordy);held_score=score;held_ch=och;held_fault=fault;\n if(iv&&!ir)stalls=stalls+1;')
    if not elastic:
        tb=tb.replace('wait(oidx==NOUT);','repeat(500)@(posedge clk);')
        tb=re.sub(r'if\(erc!=3\|\|och!=ec.*?end\n', '', tb)
    subs={'MAXTOKENS':str(ntok),'VECTORS':str(vp),'EXPECTED':str(ep),'OUTPUT':str(RUN/f'{name}_outputs.csv'),'TRACE':str(RUN/f'{name}_trace.csv'),'NOUT':str(len(expected)),'STALL':str(int(stall))}
    for k,v in subs.items():tb=tb.replace(k,v)
    tp=RUN/f'{name}_tb.v';tp.write_text(tb)
    cp=subprocess.run([base.tool('iverilog'),*base.iv_options(),'-g2012','-s','tb','-o',str(RUN/f'{name}.vvp'),str(SRC/'envelope_core.v'),str(SRC/'detector_top.v'),str(tp)],capture_output=True,text=True)
    if cp.returncode:raise RuntimeError(cp.stderr)
    cp=subprocess.run([base.tool('vvp'),*base.vvp_options(),str(RUN/f'{name}.vvp')],capture_output=True,text=True,timeout=60)
    (RUN/f'{name}.log').write_text(cp.stdout+cp.stderr)
    if cp.returncode:raise RuntimeError(cp.stdout+cp.stderr)
    line=[x for x in cp.stdout.splitlines() if x.startswith('RESULT')][-1]
    v={k:int(x) for k,x in re.findall(r'(\w+)=(\d+)',line)}
    if v['errors']:raise RuntimeError(f'{name}: {v}')
    frames=pd.read_csv(RUN/f'{name}_outputs.csv')
    v.update({'architecture':'Serial' if serial else 'Elastic','channels':C,'backpressure':stall,'elastic_enabled':bool(elastic),'permuted_channel_order':permute,'expected_records':len(expected),'dropped_records':len(expected)-v['outputs'],'cycles_to_last_input':v['last_accept']-v['first_accept']+1,'cycles_to_last_output':v['last_out']-v['first_accept']+1,'mean_terminal_latency_cycles':float(frames.latency_cycles.mean()),'max_terminal_latency_cycles':int(frames.latency_cycles.max()),'min_terminal_latency_cycles':int(frames.latency_cycles.min()),'fault_outputs':int(frames.fault.sum()),'throughput_samples_per_cycle':v['tokens']/(v['last_accept']-v['first_accept']+1)})
    if not elastic:
        for key in ['errors','mean_terminal_latency_cycles','max_terminal_latency_cycles','min_terminal_latency_cycles']:
            v[key]=None
        v['verification_status']='Transfer-count ablation; fault flags and terminal latency are not matched after output loss'
    else:v['verification_status']='All record scores, site tags, flags and blocked-output stability verified'
    print(v,flush=True);return v

def synthesize(serial,C,bits):
    name=f'{"serial" if serial else "elastic"}_c{C}_b{bits}';netlist=RUN/f'{name}_synth.json'
    threshold=int(np.floor(json.loads((ROOT/'results_data.json').read_text())['metrics'][0]['threshold_V']*(2**bits-1)/5.2*1024))
    script=f'read_verilog {SRC/"envelope_core.v"} {SRC/"detector_top.v"}; chparam -set CHANNELS {C} -set DATA_W {bits} -set SERIAL {serial} -set THRESHOLD {threshold} detector_top; synth_xilinx -top detector_top -family xc7 -flatten -noiopad -noclkbuf; stat; write_json {netlist}'
    env=base.synthesis_env()
    cp=subprocess.run([base.tool('yosys'),'-Q','-T','-p',script],capture_output=True,text=True,env=env,timeout=120)
    (RUN/f'{name}_synth.log').write_text(cp.stdout+cp.stderr)
    if cp.returncode:raise RuntimeError(cp.stderr+cp.stdout[-1000:])
    d=json.loads(netlist.read_text());counts={}
    for c in d['modules']['detector_top']['cells'].values():counts[c['type']]=counts.get(c['type'],0)+1
    row={'architecture':'Serial' if serial else 'Elastic','channels':C,'data_bits':bits,'LUT':sum(v for k,v in counts.items() if re.fullmatch('LUT[1-6]',k)),'FF':sum(v for k,v in counts.items() if k.startswith('FD')),'CARRY4':counts.get('CARRY4',0),'DSP48E1':counts.get('DSP48E1',0),'BRAM36':counts.get('RAMB36E1',0),'BRAM18':counts.get('RAMB18E1',0),'total_cells':sum(counts.values()),'cell_counts':counts}
    print(row,flush=True);return row

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'all'
    if mode in ('sim','all'):
        rows=[]
        for C in [4,8,16,32]:
            for serial in [0,1]:rows.append(simulate(serial,C,False))
        for serial in [0,1]:rows.append(simulate(serial,16,True))
        rows.append(simulate(0,16,True,elastic=0))
        rows.append(simulate(0,16,True,permute=True))
        pd.DataFrame(rows).to_csv(RUN/'rtl_metrics.csv',index=False)
    if mode in ('synth','all'):
        rows=[]
        for C in [4,8,16,32]:
            for serial in [0,1]:rows.append(synthesize(serial,C,16))
        for bits in [8,12]:rows.append(synthesize(0,16,bits))
        (RUN/'synthesis_metrics.json').write_text(json.dumps(rows,indent=2))
        pd.DataFrame([{k:v for k,v in r.items() if k!='cell_counts'} for r in rows]).to_csv(RUN/'synthesis_metrics.csv',index=False)
