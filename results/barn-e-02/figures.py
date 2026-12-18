"""Depuis ce dossier, python3 figures.py. Entrée en ms, une ligne par image."""
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

root = Path(__file__).parent
data = np.loadtxt(root/'medianes.csv', delimiter=',', skiprows=1, usecols=range(1,13))
seq, short, integer, char, *rest = data.T
gpu, kernel = rest[-2:]
speed = seq[:,None] / data[:,:11]
names = ['image1','MontagneFoncee','Ordi-1970','stavrovouni']
sizes = ['221 × 221','640 × 480','1 316 × 1 344','5 177 × 2 912']
ink = '#162C42'
colors = ['#006F82','#DC642D','#644DB4','#22834F']
plt.rcParams.update({'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink,
                     'font.size':11,'axes.spines.top':False,'axes.spines.right':False,
                     'axes.spines.left':False,'axes.spines.bottom':False,'axes.axisbelow':True})

def panel(title,subtitle):
    fig,ax=plt.subplots(figsize=(13,6.6))
    fig.subplots_adjust(left=.18,right=.96,top=.76,bottom=.22)
    fig.text(.045,.9,title,fontsize=22,weight='bold')
    fig.text(.045,.84,subtitle,fontsize=12)
    fig.text(.045,.048,'BARN-E-02    /    2 × Xeon E5-2620 v4   •   GTX 1080 (GPU 0)   •   Ubuntu 22.04.5   /   30 mesures par configuration   •   médianes',fontsize=10,color='#44617A')
    return fig,ax

def save(fig,key):
    for ext in ['png','svg']:
        fig.savefig(root/f'{key}.{ext}',dpi=180)
    plt.close(fig)

def rows(ax):
    ax.set_yticks(range(4),[n+'\n'+s for n,s in zip(names,sizes)])
    ax.tick_params(length=0,pad=10)

fig,ax=panel('Accélération par rapport au séquentiel','Temps séquentiel ÷ temps de traitement. Au-dessus de 1×, la variante est plus rapide. CUDA inclut les transferts et les extrema.')
cmap=LinearSegmentedColormap.from_list('ratio',['#BA4017','#F9C6A7','#F6F7F9','#8AD1CA','#00626D'])
z=np.log2(speed)
lim=max(1,abs(z).max())
ax.imshow(z,cmap=cmap,vmin=-lim,vmax=lim,aspect='auto')
rows(ax)
ax.set_xticks(range(11),['Séq.','short','int','char','1','2','4','8','16','32','CUDA'])
for j,label in [(2,'AVX 256 bits'),(6.5,'OpenMP   /   threads')]:
    ax.text(j,4.4,label,ha='center',weight='bold')
for x in [.5,3.5,9.5]:
    ax.axvline(x,color='white',lw=3)
for i,j in np.ndindex(speed.shape):
    ax.text(j,i,f'{speed[i,j]:.2f}×',ha='center',va='center',weight='bold',color='white' if abs(z[i,j])>.7*lim else ink)
save(fig,'comparaison')

fig,ax=panel('OpenMP  /  effet du nombre de threads','Chaque courbe suit une image. La ligne pointillée indique le temps du séquentiel. Les deux processeurs totalisent 16 cœurs physiques.')
for i in range(4):
    ax.plot(range(6),speed[i,4:10],marker='o',label=names[i],color=colors[i],lw=2.5)
ax.axhline(1,ls='--',color=ink,lw=1)
ax.set_xticks(range(6),[1,2,4,8,16,32])
ax.set_ylabel('Accélération (×)')
ax.set_ylim(bottom=0)
ax.grid(axis='y',color='#DDE4EC')
ax.legend(loc='upper center',bbox_to_anchor=(.5,-.13),ncol=4,frameon=False)
save(fig,'openmp')

for key,title,subtitle,values,labels in [
 ('avx','AVX  /  influence du type de stockage','Débit en millions de pixels par seconde. Une barre plus longue indique un traitement plus rapide.',np.array([221**2,640*480,1316*1344,5177*2912])[:,None]/data[:,1:4]/1000,['short','int','char']),
 ('cuda','CUDA  /  du kernel au traitement complet','Temps en millisecondes sur une échelle logarithmique. Le kernel est inclus dans le total CUDA.',np.column_stack([seq,gpu,kernel]),['Séquentiel','CUDA total','Kernel seul'])]:
    fig,ax=panel(title,subtitle)
    rows(ax)
    ax.set_ylim(3.55,-.55)
    for j,label in enumerate(labels):
        y=np.arange(4)+(j-1)*.25
        v=values[:,j]
        if key=='cuda':
            ax.set_xscale('log')
            ax.scatter(v,y,s=60,color=colors[j],label=label)
        else:
            ax.barh(y,v,height=.21,color=colors[j],label=label)
        for a,b in zip(v,y):
            ax.annotate(f'{a:.4g}',(a,b),xytext=(8,0),textcoords='offset points',va='center',fontsize=10)
    ax.margins(x=.13)
    ax.grid(axis='x',color='#DDE4EC')
    ax.legend(loc='upper center',bbox_to_anchor=(.5,-.12),ncol=3,frameon=False)
    save(fig,key)
