"""Slide 15: why 263,633 present copies have no sync events, and the bounds on the update rate.

Run: PYTHONPATH=src .venv/bin/python scripts/skill_genealogy/analysis/24_unchecked_updates.py
"""
import sys, duckdb, pandas as pd, time
from skill_genealogy.assign_families import read_copy_histories
d='src/data/skill_genealogy/'
c=duckdb.connect();c.execute("set memory_limit='6GB'");c.execute('set threads=8')
u=c.execute(f'''with p as (select * from '{d}copy_files.parquet' where presence='present'),
e as (select distinct repo,path,lineage_id from '{d}sync_events.parquet')
select p.repo,p.path,p.lineage_id,s.held_basis,s.copy_state from p join '{d}copy_staleness.parquet' s using(repo,path,lineage_id) anti join e using(repo,path,lineage_id)''').df()
v=c.execute(f"select lineage_id,blob,version_seq from '{d}lineage_versions.parquet'").df()
t=time.time()
h=read_copy_histories(False, u[['repo','path']])
print('hist rows',len(h),time.time()-t, file=sys.stderr)
h=h.merge(u[['repo','path','lineage_id']],on=['repo','path']).merge(v,on=['lineage_id','blob'],how='left',suffixes=('','_rel'))
g=h.groupby(['repo','path']).agg(rows=('commit','size'),rel=('version_seq_rel',lambda s:s.notna().sum()),
  rel_inh=('version_seq_rel',lambda s: 0),).reset_index()
h['relinh']=h.version_seq_rel.notna()&h.inherited
h['relown']=h.version_seq_rel.notna()&~h.inherited
x=h.groupby(['repo','path']).agg(rows=('commit','size'),relinh=('relinh','sum'),relown=('relown','sum'),
   nrel_inh=('version_seq_rel',lambda s: s[h.loc[s.index,'inherited']].nunique())).reset_index()
r=u.merge(x,on=['repo','path'],how='left')
r['cls']=r.apply(lambda q:'no history rows' if pd.isna(q.rows) else ('release only in inherited commits' if q.relinh>0 and q.relown==0 else ('release in own commit' if q.relown>0 else 'no release text in history')),axis=1)
print(r.groupby(['held_basis','cls']).size())
ri=r[r.cls=='release only in inherited commits']
print('inherited: >1 distinct release seen', (ri.nrel_inh>1).sum(), 'of', len(ri))
print(ri.groupby('copy_state').size())
print(ri[ri.nrel_inh>1].head(5)[['repo','path','lineage_id','nrel_inh','copy_state']].to_string())
print('repos', ri.repo.nunique())
y=h[h.blob.notna()].groupby(['repo','path']).agg(texts=('blob','nunique'),own_texts=('blob',lambda s: s[~h.loc[s.index,'inherited']].nunique())).reset_index()
r=r.merge(y,on=['repo','path'],how='left')
r['changed']=r.texts.fillna(0)>=2
r['nohist']=r.rows.isna()
print('unchecked',len(r),'text changed >=2',int(r.changed.sum()),'no history rows',int(r.nohist.sum()))
print(r.groupby(['held_basis','changed']).size())
print('inh clones changed', int(r[r.cls=='release only in inherited commits'].changed.sum()))
print('own texts>=2', int((r.own_texts.fillna(0)>=2).sum()))
