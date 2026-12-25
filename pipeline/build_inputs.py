import openpyxl, csv, glob, pandas as pd
A=lambda f:glob.glob('/mnt/user-data/attachments/*/*'+f)[0]
wb=openpyxl.load_workbook(A('Dataset_Linux_Windows.xlsx'),data_only=True)
gt={float(x['Alert_ID']):x for x in csv.DictReader(open('/home/claude/repo_check/data/alerts_labelled_full.csv'))}
clean=lambda v:'' if v is None or str(v).strip() in ('','-') else str(v).strip()
rows=[];seen=set()
for ws in wb:
    plat='Linux' if ws.title.startswith('Lin') else 'Windows'
    data=list(ws.iter_rows(values_only=True)); h=list(data[0])
    for r in data[1:]:
        if r[0] is None: continue
        d={k:clean(v) for k,v in zip(h,r)}
        aid=float(r[0])
        if aid in seen: continue
        seen.add(aid)
        d['Platform']=plat; d['Alert_ID']=repr(aid)
        d['Split']=gt[aid]['Split']; d['Ground_Truth']=gt[aid]['Ground_Truth']
        d['Researcher_Verdict']=d.pop('Researcher Verdict')
        rows.append(d)
df=pd.DataFrame(rows)
print(len(df), df.Platform.value_counts().to_dict(), df.Split.value_counts().to_dict())
# model-visible columns only (sheet fields minus verdict)
vis=['Alert ID','Timestamp','Rule Level','Rule Description','MITRE Technique','Command Line','Audit Command','Exec Arguments','Sudo Command','Alert Description']
df.to_csv('labels_and_meta.csv',index=False)           # NOT shown to model
df[['Alert_ID','Platform','Split']+[c for c in vis if c!='Alert ID']].to_csv('Classification_Input_LLM_v2.csv',index=False)
# raw cross-check by timestamp
w=pd.read_csv(A('windows_wazuh_alerts_20260702.csv'),low_memory=False); l=pd.read_csv(A('Linux_alerts_20260702.csv'),low_memory=False)
for n,raw in [('Windows',w),('Linux',l)]:
    ts=set(raw['_source.@timestamp'].astype(str)); sub=df[(df.Platform==n)&(df.Timestamp!='')]
    print(n,'sheet rows with timestamp',len(sub),'found in raw',sub.Timestamp.isin(ts).sum(),'| raw rows',len(raw),'| sampled share',round(len(sub)/len(raw),3))
    m=sub.merge(raw[['_source.@timestamp','_source.rule.level']],left_on='Timestamp',right_on='_source.@timestamp')
    print('  rule level agrees', (m['Rule Level'].astype(str).str.replace(r'\.0$','',regex=True)==m['_source.rule.level'].astype(str)).sum(),'of',len(m))
