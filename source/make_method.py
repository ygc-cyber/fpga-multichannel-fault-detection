"""Graphviz layout of the actual processing path, rendered as circuit symbols."""
from pathlib import Path
import subprocess,shlex
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle,Polygon,Circle,FancyArrowPatch
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];FIG=ROOT/'figures'
import os
fontdir=Path(os.environ.get('B02_FONT_DIR','/home/agent/.local/share/fonts/ei_01_02'))
for name in ['Times.TTF','Timesbd.TTF','Timesi.TTF','Timesbi.TTF']:
    if (fontdir/name).exists():font_manager.fontManager.addfont(str(fontdir/name))
font_manager.findfont('Times New Roman',fallback_to_default=False)
plt.rcParams.update({'font.family':'Times New Roman','font.size':9.5,'svg.fonttype':'none'})
dot='''digraph architecture {
 graph [rankdir=TB,nodesep=.38,ranksep=.6,splines=ortho];
 node [shape=box,width=1.8,height=1.2,fixedsize=true,label=""];
 {rank=same;adc;serializer;residual;}
 {rank=same;decision;site;state;decision -> site -> state [style=invis,weight=100];}
 adc -> serializer -> residual;
 residual -> state [weight=100];
 adc -> decision [style=invis,weight=100];
 serializer -> site [style=invis,weight=100];
 state -> site -> decision [constraint=false,weight=0];
}'''
(ROOT/'source/B02_architecture.dot').write_text(dot)
result=subprocess.run(['dot','-Tplain',str(ROOT/'source/B02_architecture.dot')],capture_output=True,text=True,check=True).stdout
(ROOT/'source/B02_architecture_layout.txt').write_text(result)
pos={}
for line in result.splitlines():
    a=shlex.split(line)
    if a and a[0]=='node':pos[a[1]]=(float(a[2]),float(a[3]))
# Preserve the actual three-column graph layout; reorder lower-row coordinates
# according to the graph's directed edges for the read direction.
xs=sorted(set(round(v[0],3) for v in pos.values()))
yt=max(v[1] for v in pos.values());yb=min(v[1] for v in pos.values())
fig,ax=plt.subplots(figsize=(6.5,3.7));fig.subplots_adjust(left=.03,right=.97,bottom=.04,top=.96)
ax.set_xlim(min(v[0] for v in pos.values())-1.10,max(v[0] for v in pos.values())+1.10)
ax.set_ylim(yb-1.0,yt+.85);ax.axis('off')
def line(points,**kw):ax.plot(*zip(*points),color='black',lw=.85,**kw)
def arrow(a,b,dashed=False):ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=8,lw=.85,ls='--' if dashed else '-',color='black'))
def text(x,y,s,size=9.5,**kw):ax.text(x,y,s,ha='center',va='center',fontsize=size,**kw)
def rect(x,y,w,h):ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,facecolor='white',edgecolor='black',lw=.9))

x,y=pos['adc'];text(x,y+.65,'ADC output channels',10)
rect(x,y,1.45,.95)
for k in range(4):
    yy=y+.3-k*.2;text(x-.61,yy,str(k),8)
    tx=np.array([-.45,-.28,-.28,-.08,-.08,.16,.16,.43]);wy=np.array([0,0,.09,.09,0,0,.09,.09])
    line(list(zip(x+tx,yy+wy-.045)))
    line([(x+.73,yy),(x+.9,yy)])
text(x,y-.65,'Transient response records',9)

x,y=pos['serializer'];text(x,y+.65,'Tagged sample stream',10)
ax.add_patch(Polygon([(x-.42,y+.5),(x+.26,y+.32),(x+.26,y-.32),(x-.42,y-.5)],closed=True,fill=False,edgecolor='black',lw=.9))
for yy in [-.3,-.1,.1,.3]:line([(x-.78,y+yy),(x-.42,y+yy)])
line([(x+.26,y),(x+.65,y)])
for k,lab in enumerate(['x','ch','F','L']):
    rect(x-.51+k*.34,y-.69,.32,.23);text(x-.51+k*.34,y-.69,lab,8)
text(x,y+.06,'MUX',9)

x,y=pos['residual'];text(x,y+.65,'Envelope residual stage',10)
for dx,sgn in [(-.48,'L - x'),(.06,'x - U')]:
    ax.add_patch(Polygon([(x+dx-.2,y+.3),(x+dx-.2,y-.12),(x+dx+.2,y+.09)],closed=True,fill=False,edgecolor='black',lw=.9));text(x+dx-.06,y+.08,sgn,7)
ax.add_patch(Circle((x+.58,y+.08),.2,fill=False,lw=.9));text(x+.58,y+.08,'max',8)
line([(x-.88,y+.09),(x-.74,y+.09),(x-.74,y+.49),(x-.2,y+.49),(x-.2,y+.09),(x-.14,y+.09)])
line([(x-.74,y+.09),(x-.69,y+.09)])
line([(x-.28,y+.09),(x-.25,y+.09),(x-.25,y-.2),(x+.58,y-.2)])
arrow((x+.58,y-.2),(x+.58,y-.12))
line([(x+.26,y+.09),(x+.38,y+.09)])
text(x+.58,y+.54,'0',8);arrow((x+.58,y+.43),(x+.58,y+.29))
for k,lab in enumerate(['r','ch','F','L']):rect(x-.51+k*.34,y-.43,.32,.25);text(x-.51+k*.34,y-.43,lab,8)
line([(x+.78,y+.08),(x+.93,y+.08),(x+.93,y-.65),(x-.51,y-.65)])
arrow((x-.51,y-.65),(x-.51,y-.555));text(x,y-.80,'Synchronized residual and tag',9)

x,y=pos['state'];text(x,y+.64,'Channel accumulation',10)
ax.add_patch(Circle((x-.48,y+.04),.22,fill=False,lw=.9));text(x-.48,y+.04,'+',14)
rect(x+.32,y+.03,.93,.82)
for k in range(1,4):line([(x-.145,y-.38+k*.205),(x+.785,y-.38+k*.205)])
line([(x+.12,y-.38),(x+.12,y+.44)]);text(x+.45,y+.12,'24 bit',9);text(x+.45,y-.07,'sum',9)
for k in range(4):text(x-.02,y+.33-k*.205,str(k),7.5)
arrow((x-.26,y+.04),(x-.15,y+.04))
line([(x+.79,y-.12),(x+.95,y-.12),(x+.95,y-.55),(x-.48,y-.55)])
arrow((x-.48,y-.55),(x-.48,y-.19));text(x,y-.79,'Independent channel state',9)

x,y=pos['site'];text(x,y+.64,'Four-node site aggregation',10)
for k in range(4):rect(x-.51+k*.34,y+.22,.32,.25);text(x-.51+k*.34,y+.22,str(k),8)
ax.add_patch(Circle((x-.43,y-.27),.18,fill=False,lw=.9));text(x-.43,y-.27,'+',12)
rect(x+.28,y-.27,.92,.3);text(x+.28,y-.27,'26-bit sum',9)
arrow((x-.24,y-.27),(x-.18,y-.27));text(x,y-.77,'Completion mask = 1111',9)

x,y=pos['decision'];text(x,y+.64,'Fault decision and output',10)
ax.add_patch(Polygon([(x-.68,y+.28),(x-.68,y-.2),(x-.16,y+.04)],closed=True,fill=False,edgecolor='black',lw=.9));text(x-.48,y+.05,'S > T',8.5)
rect(x+.37,y+.04,.94,.52);line([(x+.13,y-.22),(x+.13,y+.3)]);text(x+.02,y+.04,'ID',8);text(x+.49,y+.15,'score',8);text(x+.49,y-.08,'flag',8)
arrow((x-.16,y+.04),(x-.10,y+.04));text(x,y-.57,'Stable while blocked',9)

# Data flow follows Graphviz's directed positions; ready feedback closes the loop.
for a,b in [('adc','serializer'),('serializer','residual')]:
    xa,ya=pos[a];xb,yb1=pos[b];arrow((xa+.91,ya),(xb-.9,yb1))
xr,yr=pos['residual'];xs1,ys1=pos['state'];arrow((xr,yr-.91),(xs1,ys1+.8))
for a,b in [('state','site'),('site','decision')]:
    xa,ya=pos[a];xb,yb1=pos[b];arrow((xa-.91,ya),(xb+.91,yb1))
xd,yd=pos['decision'];xm,ym=pos['serializer'];low=yd-.93;left=xd-1.03
line([(xd,yd-.72),(xd,low),(left,low),(left,ym-.98),(xm,ym-.98)],ls='--')
arrow((xm,ym-.98),(xm,ym-.83),True);text((xd+xm)/2,low-.01,'ready / valid backpressure',9,bbox={'facecolor':'white','edgecolor':'none','pad':1.4})
fig.savefig(FIG/'B02_F1.png',dpi=600);fig.savefig(FIG/'B02_F1.svg');plt.close(fig)
with Image.open(FIG/'B02_F1.png') as im:im.convert('RGB').save(FIG/'B02_F1.tiff',compression='tiff_lzw',dpi=(600,600))
print(pos)
