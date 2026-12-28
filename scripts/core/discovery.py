"""First-walk retrieval. Leads are candidate interfaces, never claims or authority."""
import re,math
from collections import Counter,defaultdict
def words(s):
    stop=set('about after any and before build current each for from have how into more next one only our out over that than the their them then there these they this use using what when where which who will with work you your'.split())
    return {w for w in re.findall(r'[^\W_]{3,}',s.casefold()) if w not in stop}
def suggest(records,routes,cues):
    idx=defaultdict(set)
    for name,r in routes.items():
        for w in words(name+' '+r.get('purpose','')+' '+' '.join(i['input'] for i in r.get('inputs',[]))):idx[w].add(name)
    leads=[];fields={}
    for loc,items in records.items():
        cols=Counter()
        for at,row in items.items():
            cols.update(row.keys())
            text=' '.join((str(k)+' ' if k!='text' else '')+str(v) for k,v in row.items())
            hits=defaultdict(list);signals=defaultdict(list)
            for w in sorted(words(text)):
                for name in idx.get(w,()):hits[name].append(w)
            for name,phrases in cues.items():
                if name in routes:
                    signals[name]=[term for term in phrases if term.casefold() in text.casefold()]
                    if signals[name]:hits.setdefault(name,[])
            def rank(k):
                return (-len(signals[k]),-sum(math.log((len(routes)+1)/len(idx[w])) for w in hits[k]),k)
            ranks=sorted(hits,key=rank)
            leads.append(dict(source=loc,at=at,review=[dict(route=k,terms=hits[k],cues=signals[k]) for k in ranks[:5]],more=max(0,len(ranks)-5)))
        fields[loc]=dict(cols)
    return dict(fields=fields,leads=leads)
