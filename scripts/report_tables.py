"""Formules communes aux tableaux LaTeX et aux exemples du rapport."""
import math
import numpy as np


def median_interval(samples):
    """Intervalle bilatéral par rangs, couverture minimale de 95 % si i.i.d. continues."""
    n = len(samples)
    if n < 6:
        return '', ''
    tail = 0
    # Si n < 6, même les deux valeurs extrêmes ne couvrent pas 95 %.
    for k in range(n // 2):
        tail += math.comb(n, k)
        if 40 * tail > 2**n:
            break
    ordered = np.sort(samples)
    return ordered[k-1], ordered[-k]


def write_tables(folder, names, pixels, tables):
    def number(x, digits=3):
        return f'{x:.{digits}f}'.replace('.', ',')

    def save(name, rows):
        text = ''.join(' & '.join(row) + r' \\' + '\n' for row in rows)
        (folder/f'{name}.tex').write_text(text + '\\bottomrule\n', encoding='utf-8')

    (_, _, labels, samples), (_, _, apple, arm) = tables
    b = np.median(samples, axis=-1)
    m = np.median(arm, axis=-1)

    def highlighted(values, minimum):
        return [r'\textbf{' + number(v, 4) + '}' if v == low else number(v, 4)
                for v, low in zip(values, minimum)]

    save('medianes-barn', [[label, *highlighted(row, b[:-1].min(axis=0))]
                           for label, row in zip(labels[:-1], b[:-1])])
    save('medianes-mac', [[name, *highlighted(row, [min(row)]*len(row))]
                          for name, row in zip(names, m.T)])
    save('hybride', [[name, number(b[3,i],4), number(b[8,i],4), number(b[10,i],4),
                      number(b[3,i]/b[10,i],2), number(b[8,i]/b[10,i],2)]
                     for i,name in enumerate(names)])
    save('part-cuda', [[name, number(k*1000, 2), number(t, 4), number(100*k/t, 2)+r'\,\%']
                       for name, k, t in zip(names, b[-1], b[-2])])
    save('dispersion', [[labels[j], number(b[j,-1]), number(samples[j][-1].mean()),
                          number(samples[j][-1].std(ddof=1)),
                          number(100*samples[j][-1].std(ddof=1)/samples[j][-1].mean(),2)+r'\,\%']
                         for j in (0, 8, 11)])
    for key, _, versions, data in tables:
        rows = []
        for label, series in zip(versions, data):
            x = series[-1]
            lo, hi = median_interval(x)
            q1, med, q3 = np.percentile(x, [25, 50, 75])
            rows.append([label, *[number(v) if v != '' else '--' for v in
                                  (q1, med, q3, lo, hi, max(x))]])
        save('incertitude-'+key, rows)

    # Valeurs nommées pour les exemples numériques dans le texte.
    values = {'hybrideTemps':number(b[10,-1],4),'hybrideAvx':number(b[3,-1]/b[10,-1],2),
              'hybrideOmp':number(b[8,-1]/b[10,-1],2),'hybrideSeq':number(b[0,-1]/b[10,-1],2),
              'hybridePetite':number(b[3,0]/b[10,0],2),
              'hybrideVictoires':str(int(np.sum(b[10]<np.minimum(b[3],b[8]))))}
    for i, key in enumerate(('petite','montagne','ordi','grande')):
        for suffix, mat, versions, start, stop in [('B', b, labels, 4, 10), ('M', m, apple, 1, 6)]:
            col = mat[:, i]
            best = start + np.argmin(col[start:stop])
            values[key+suffix+'threads'] = versions[best].split()[-1]
            values[key+suffix+'gain'] = number(col[0]/col[best], 2)
            values[key+suffix+'temps'] = number(col[best], 4)
            values[key+suffix+'seq'] = number(col[0], 4)
        win = np.argmin(b[:-1, i])
        values[key+'gagnant'] = labels[win]
        values[key+'gain'] = number(b[0,i]/b[win,i],2)
    for j,key in ((1,'short'), (2,'int'), (3,'char')):
        values[key+'debit'] = number(pixels[-1]/1000/b[j,-1],0)
        values[key+'petite'] = number(b[j,0]*1000,2)
    for key, value, digits in [
        ('ordiChar',b[3,2],4), ('ordiDebit',pixels[2]/1000/b[3,2],0),
        ('rapportAVX',b[2,-1]/b[3,-1],2), ('tempsChar',b[3,-1],4),
        ('gainGPU',b[0,-1]/b[11,-1],2), ('tempsGPU',b[11,-1],4),
        ('kernel',b[-1,-1],5), ('partGPU',100*b[-1,-1]/b[11,-1],2),
        ('horsGPU',b[11,-1]-b[-1,-1],3), ('ratioMac',b[7,-1]/m[4,-1],2),
        ('macHuit',m[4,-1],4), ('barnHuit',b[7,-1],4),
        ('macGain',m[0,-1]/m[4,-1],2), ('barnGain',b[0,-1]/b[7,-1],2),
        ('macDouze',m[5,-1],4), ('seize',b[8,-1],4), ('trenteDeux',b[9,-1],4),
        ('gainSeize',b[0,-1]/b[8,-1],2), ('efficacite',100*b[0,-1]/b[8,-1]/16,1),
        ('economie',100*(1-b[8,-1]/b[0,-1]),1),
        ('moySeize',samples[8][-1].mean(),4), ('moyGPU',samples[11][-1].mean(),4),
        ('maxGPU',max(samples[11][-1]),3), ('moyMac',arm[4][-1].mean(),4)]:
        values[key] = number(value, digits)
    (folder/'valeurs.tex').write_text(''.join(
        r'\expandafter\def\csname mesure'+k+r'\endcsname{'+v+'}\n'
        for k,v in values.items()), encoding='utf-8')
