"""Conversion PGM vers PNG des entrées et sorties réelles du séquentiel."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, shutil
import numpy as np
from PIL import Image
root=Path(__file__).resolve().parent
def read(p):
    with p.open() as f:
        assert f.readline().strip()=='P2'
        line=f.readline()
        while line.startswith('#'): line=f.readline()
        w,h=map(int,line.split())
        assert int(f.readline())==255
        return np.fromstring(f.read(),dtype=np.uint8,sep=' ').reshape(h,w)
import matplotlib.pyplot as plt
fig,axes=plt.subplots(2,2,figsize=(11,4.7),layout='constrained')
with TemporaryDirectory() as tmp:
    for ax,name in zip(axes.flat,['image1','MontagneFoncee','Ordi-1970','stavrovouni']):
        p=Path(tmp)/(name+'.pgm')
        shutil.copy(root.parent/'img'/p.name,p)
        subprocess.run([root.parent/'build/code_sequentiel',p],check=True,stdout=subprocess.DEVNULL)
        for tag,path in [('in',p),('out',Path(str(p)+'_new.pgm'))]:
            a=read(path)
            print(name,tag,a.shape,a.min(),a.max(),a.size)
            ax.stairs(np.histogram(a,bins=np.arange(0,257,8))[0]*100/a.size,np.arange(0,257,8),label='Original' if tag=='in' else 'Sortie',color='#006F82' if tag=='in' else '#d95f2a',lw=2)
            ax.set_title(name,loc='left',weight='bold')
            ax.set_xlim(0,256)
            ax.set_ylabel('Pixels (%)')
            ax.set_xticks([0,64,128,192,255])
            ax.spines[['right','top']].set_visible(False)
            im=Image.fromarray(a)
            im.thumbnail((1200,850))
            im.save(root/'figures'/f'{name}-{tag}.png')

axes[0,0].legend(frameon=False)
fig.supxlabel('Niveau de gris  •  classes de huit valeurs')
fig.savefig(root/'figures/histogrammes.pdf')
