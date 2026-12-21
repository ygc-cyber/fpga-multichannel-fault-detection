"""Actual Icarus RTL verification and Yosys xc7 synthesis for B02."""
from pathlib import Path
import json,os,subprocess,time,sys,re,shutil
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
BIN=Path(os.environ.get('B02_TOOL_BIN',str(ROOT/'tools/local/usr/bin')))
IVLIB=Path(os.environ.get('B02_IVL_LIB',str(ROOT/'tools/local/usr/lib/x86_64-linux-gnu/ivl')))
def tool(name):
    candidate=BIN/name
    resolved=str(candidate) if candidate.exists() else shutil.which(name)
    if resolved is None:raise FileNotFoundError('Install '+name+' on PATH or set B02_TOOL_BIN')
    return resolved
def iv_options():return ['-B',str(IVLIB)] if IVLIB.exists() else []
def vvp_options():return ['-M',str(IVLIB)] if IVLIB.exists() else []
def synthesis_env():
    env=dict(os.environ)
    if BIN.exists():env['PATH']=str(BIN)+os.pathsep+env.get('PATH','')
    datdir=Path(os.environ.get('B02_YOSYS_DATDIR',str(ROOT/'tools/local/usr/share/yosys')))
    if datdir.exists():env['YOSYS_DATDIR']=str(datdir)
    return env
SRC=ROOT/'source'
RUN=ROOT/'hardware';RUN.mkdir(exist_ok=True)
DATA=np.load(ROOT/'data/processed/waveforms.npz')

def build_vectors(channels):
    q=DATA['q16'];lo=DATA['lower_q16'];hi=DATA['upper_q16']
    ncase,nn,ns=q.shape;sites=channels//4
    vals=[];exp=[];record_map=[]
    for batch in range(0,ncase,sites):
        for sample in range(ns):
            for site in range(min(sites,ncase-batch)):
                case=batch+site
                for node in range(4):
                    ch=site*4+node
                    vals.append([ch,int(q[case,node,sample]),int(lo[node,sample]),int(hi[node,sample]),int(sample==0),int(sample==ns-1)])
                    if sample==ns-1:
                        residual=np.maximum(np.maximum(lo[node]-q[case,node],q[case,node]-hi[node]),0)
                        exp.append([ch,int(residual.sum()),len(vals)-1]);record_map.append([case,node])
    vectors=RUN/f'vectors_c{channels}.txt';expected=RUN/f'expected_c{channels}.txt'
    np.savetxt(vectors,np.array(vals),fmt='%d');np.savetxt(expected,np.array(exp),fmt='%d')
    np.savetxt(RUN/f'record_map_c{channels}.txt',np.array(record_map),fmt='%d')
    return vectors,expected,len(vals),len(exp)

TB='''`timescale 1ns/1ps
module tb;
localparam C=CHANNELS;
localparam CHW=$clog2(C);
reg clk=0; always #5 clk=~clk;
reg rst=1;
reg iv=0,first=0,last=0;wire ir,ov;reg ordy=1;
reg [CHW-1:0] ch=0;reg [15:0] x=0,lo=0,hi=0;
wire [CHW-1:0] och;wire [23:0] score;
CORE #(.CHANNELS(C),.DATA_W(16)) dut(clk,rst,iv,ir,ch,x,lo,hi,first,last,ov,ordy,och,score);
integer vectors,expected,outputf,tracef,rc,erc,idx=0,oidx=0,cycle=0;
integer tc,tx,tl,th,tf,tt,ec,es,et;
integer input_time[0:MAXTOKENS];
integer tokens=0,errors=0,stalls=0,accepted=0,finished=0;
integer last_accept=0,first_accept=-1,last_out=0;
initial begin
 vectors=$fopen("VECTORS","r");expected=$fopen("EXPECTED","r");
 outputf=$fopen("OUTPUT","w");tracef=$fopen("TRACE","w");
 $fdisplay(outputf,"output_index,channel,score,accept_cycle,output_cycle,latency_cycles");
 $fdisplay(tracef,"cycle,input_valid,input_ready,output_valid,output_ready,input_channel,output_channel,output_score");
 repeat(3)@(negedge clk);rst=0;
 rc=$fscanf(vectors,"%d %d %d %d %d %d\\n",tc,tx,tl,th,tf,tt);
 while(rc==6)begin
   @(negedge clk);
   iv=1;ch=tc;x=tx;lo=tl;hi=th;first=tf;last=tt;
   @(posedge clk);
   if(ir) begin
     input_time[idx]=cycle;idx=idx+1;
     if(first_accept<0)first_accept=cycle;
     last_accept=cycle;
     rc=$fscanf(vectors,"%d %d %d %d %d %d\\n",tc,tx,tl,th,tf,tt);
   end
 end
 @(negedge clk);iv=0;
 wait(oidx==NOUT);
 repeat(3)@(posedge clk);
 $display("RESULT tokens=%0d outputs=%0d errors=%0d first_accept=%0d last_accept=%0d last_out=%0d stalls=%0d cycles=%0d",idx,oidx,errors,first_accept,last_accept,last_out,stalls,cycle);
 $finish;
end
always @(negedge clk)begin
 if(!rst) begin
   cycle=cycle+1;
   if(STALL)ordy=!(cycle%97<23);else ordy=1;
 end
end
always @(posedge clk)begin
 if(!rst)begin
   if(iv&&!ir)stalls=stalls+1;
   if(cycle<5000)$fdisplay(tracef,"%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d",cycle,iv,ir,ov,ordy,ch,och,score);
   if(ov&&ordy)begin
     erc=$fscanf(expected,"%d %d %d\\n",ec,es,et);
     if(erc!=3||och!=ec||score!=es)begin errors=errors+1;$display("MISMATCH %0d ch=%0d/%0d score=%0d/%0d",oidx,och,ec,score,es);end
     $fdisplay(outputf,"%0d,%0d,%0d,%0d,%0d,%0d",oidx,och,score,input_time[et],cycle,cycle-input_time[et]);
     oidx=oidx+1;last_out=cycle;
   end
   if(cycle>2000000)$fatal(1,"timeout");
 end
end
endmodule
'''

def simulate(core,C,stall):
    vectors,expected,nv,no=build_vectors(C)
    name=f'{core}_c{C}_stall{int(stall)}'
    subs={'MAXTOKENS':str(nv),'CORE':core,'VECTORS':str(vectors),'EXPECTED':str(expected),'OUTPUT':str(RUN/f'{name}_outputs.csv'),'TRACE':str(RUN/f'{name}_trace.csv'),'NOUT':str(no),'STALL':str(int(stall))}
    tb=TB.replace('localparam C=CHANNELS','localparam C='+str(C))
    for k,v in subs.items():tb=tb.replace(k,v)
    (RUN/f'{name}_tb.v').write_text(tb)
    cp=subprocess.run([tool('iverilog'),*iv_options(),'-g2012','-s','tb','-o',str(RUN/f'{name}.vvp'),str(SRC/'envelope_core.v'),str(RUN/f'{name}_tb.v')],capture_output=True,text=True)
    if cp.returncode:raise RuntimeError(cp.stderr)
    cp=subprocess.run([tool('vvp'),*vvp_options(),str(RUN/f'{name}.vvp')],capture_output=True,text=True,timeout=90)
    (RUN/f'{name}.log').write_text(cp.stdout+cp.stderr)
    if cp.returncode:raise RuntimeError(cp.stdout+cp.stderr)
    line=[x for x in cp.stdout.splitlines() if x.startswith('RESULT')][-1]
    vals={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
    if vals['errors']:raise RuntimeError(f"RTL discrepancies {name}: {vals}")
    frames=pd.read_csv(RUN/f'{name}_outputs.csv')
    vals.update({'core':core,'channels':C,'stall':bool(stall),'cycles_to_last_input':vals['last_accept']-vals['first_accept']+1,'cycles_to_last_output':vals['last_out']-vals['first_accept']+1,'mean_terminal_latency_cycles':float(frames.latency_cycles.mean()),'max_terminal_latency_cycles':int(frames.latency_cycles.max()),'min_terminal_latency_cycles':int(frames.latency_cycles.min())})
    vals['accepted_tokens_per_cycle']=vals['tokens']/vals['cycles_to_last_input']
    print(vals,flush=True);return vals

def synthesize(core,C,bits):
    name=f'{core}_c{C}_b{bits}';netlist=RUN/f'{name}_synth.json'
    script=f'read_verilog {SRC/"envelope_core.v"}; chparam -set CHANNELS {C} -set DATA_W {bits} {core}; synth_xilinx -top {core} -family xc7 -noiopad -noclkbuf; stat; write_json {netlist}'
    env=synthesis_env()
    cp=subprocess.run([tool('yosys'),'-Q','-T','-p',script],capture_output=True,text=True,env=env,timeout=120)
    (RUN/f'{name}_synth.log').write_text(cp.stdout+cp.stderr)
    if cp.returncode:raise RuntimeError(cp.stderr+cp.stdout[-1000:])
    d=json.loads(netlist.read_text());counts={}
    for c in d['modules'][core]['cells'].values():counts[c['type']]=counts.get(c['type'],0)+1
    row={'core':core,'channels':C,'data_bits':bits,'LUT':sum(v for k,v in counts.items() if re.fullmatch('LUT[1-6]',k)),'FF':sum(v for k,v in counts.items() if k.startswith('FD')),'CARRY4':counts.get('CARRY4',0),'DSP48E1':counts.get('DSP48E1',0),'BRAM36':counts.get('RAMB36E1',0),'BRAM18':counts.get('RAMB18E1',0),'total_cells':sum(counts.values()),'cell_counts':counts}
    print(row,flush=True);return row

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'all'
    if mode in ('sim','all'):
        rows=[]
        for C in [4,8,16,32]:
            for core in ['envelope_core','serial_core']:rows.append(simulate(core,C,False))
        for core in ['envelope_core','serial_core']:rows.append(simulate(core,16,True))
        pd.DataFrame(rows).to_csv(RUN/'rtl_metrics.csv',index=False)
    if mode in ('synth','all'):
        rows=[]
        for C in [4,8,16,32]:
            for core in ['envelope_core','serial_core']:rows.append(synthesize(core,C,16))
        for bits in [8,12]:rows.append(synthesize('envelope_core',16,bits))
        (RUN/'synthesis_metrics.json').write_text(json.dumps(rows,indent=2))
        pd.DataFrame([{k:v for k,v in r.items() if k!='cell_counts'} for r in rows]).to_csv(RUN/'synthesis_metrics.csv',index=False)
