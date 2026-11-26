"""Portable, opt-in public-data classifiers; no sklearn dependency at runtime."""
import json
import math
from pathlib import Path

PPG_FEATURES = ['periodicity', 'diff_rms', 'kurtosis', 'crest',
                'crossings', 'segment_variation', 'baseline_fraction', 'flat_fraction']


def ppg_features(values, rate=100):
    """Ten seconds, resampled to 30 Hz. Offset/scale/polarity independent."""
    if len(values) < rate * 9.9 or not all(math.isfinite(v) for v in values):
        return None
    values = list(values)[-int(rate * 10):]
    x = []
    for j in range(300):
        t = j * rate / 30
        i = min(int(t), len(values)-1)
        f = t-i
        x.append(values[i]*(1-f)+values[min(i+1,len(values)-1)]*f)
    n = len(x)
    center = sum(x)/n
    slope = sum((i-(n-1)/2)*(v-center) for i,v in enumerate(x))/sum((i-(n-1)/2)**2 for i in range(n))
    x = [v-center-slope*(i-(n-1)/2) for i,v in enumerate(x)]
    total = sum(v*v for v in x)/n
    if total < 1e-20:
        return dict(zip(PPG_FEATURES, [0,0,0,0,0,0,0,1]))
    baseline = [sum(x[max(0,i-15):min(n,i+16)])/len(x[max(0,i-15):min(n,i+16)]) for i in range(n)]
    y = [v-b for v,b in zip(x,baseline)]
    rms = math.sqrt(sum(v*v for v in y)/n)
    y = [v/max(rms,1e-12) for v in y]
    correlations=[]
    for lag in range(9,46):
        a,b=y[:-lag],y[lag:]
        den=math.sqrt(sum(v*v for v in a)*sum(v*v for v in b))
        correlations.append(sum(v*w for v,w in zip(a,b))/den if den else 0)
    segments=[math.sqrt(sum(v*v for v in y[i:i+60])/60) for i in range(0,n,60)]
    vals=[max(correlations), math.sqrt(sum((a-b)**2 for a,b in zip(y,y[1:]))/(n-1)),
          sum(v**4 for v in y)/n, max(abs(v) for v in y),
          sum(a*b<0 for a,b in zip(y,y[1:]))/(n-1),
          math.sqrt(sum((v-sum(segments)/5)**2 for v in segments)/5),
          sum(v*v for v in baseline)/n/total,
          sum(abs(a-b)<1e-5 for a,b in zip(y,y[1:]))/(n-1)]
    return dict(zip(PPG_FEATURES, vals))


class PublicForest:
    def __init__(self,path):
        self.data=json.loads(Path(path).read_text(encoding='utf-8'))
        if self.data.get('format')!='stem-public-forest-1':
            raise ValueError('Unsupported public model format')

    def predict(self,features):
        keys=self.data['features']
        if features is None or not all(isinstance(features.get(k),(float,int)) and math.isfinite(features[k]) for k in keys):
            return None,0
        x=[features[k] for k in keys]
        votes=[0.0]*len(self.data['classes'])
        for tree in self.data['trees']:
            i=0
            while tree['left'][i]!=-1:
                i=tree['left'][i] if x[tree['feature'][i]]<=tree['threshold'][i] else tree['right'][i]
            for j,v in enumerate(tree['value'][i]):votes[j]+=v
        scores=[v/len(self.data['trees']) for v in votes]
        j=max(range(len(scores)),key=scores.__getitem__)
        return self.data['classes'][j],scores[j]
