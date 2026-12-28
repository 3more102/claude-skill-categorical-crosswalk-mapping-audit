import json,random,subprocess,sys,pathlib,tempfile,copy
script=pathlib.Path(sys.argv[1]).resolve(); rng=random.Random(330092)
def oracle(d):
 S=sorted(d['source_labels']);T=sorted(d['target_labels'])
 rows=[(x['source'],x['target']) for x in d['claims']]
 unique=sorted(set(rows));valid=[(s,t) for s,t in rows if s in S and t in T]
 pairs=sorted(set(valid))
 left={s:sorted(t for ss,t in pairs if ss==s) for s in S}
 right={t:sorted(s for s,tt in pairs if tt==t) for t in T}
 uncovered=[t for t in T if not right[t]]
 f=dict(unknown_source_claims=[{'source':s,'target':t} for s,t in unique if s not in S],unknown_target_claims=[{'source':s,'target':t} for s,t in unique if t not in T],duplicate_claims=[{'source':s,'target':t,'count':rows.count((s,t))} for s,t in unique if rows.count((s,t))>1],missing_sources=[s for s in S if not left[s]],ambiguous_sources=[{'source':s,'targets':left[s]} for s in S if len(left[s])>1],one_to_one_collisions=[{'target':t,'sources':right[t]} for t in T if d['cardinality']=='one-to-one' and len(right[t])>1],required_uncovered_targets=uncovered if d['require_target_coverage'] else [])
 c=dict(declared_sources=len(S),declared_targets=len(T),total_claim_rows=len(rows),valid_claim_rows=len(valid),distinct_valid_pairs=len(pairs),covered_sources=sum(bool(v) for v in left.values()),covered_targets=sum(bool(v) for v in right.values()),uncovered_targets=uncovered)
 return ('fail' if any(f.values()) else 'pass'),f,c
records=[]
with tempfile.TemporaryDirectory() as td:
 f=pathlib.Path(td)/'input.json'
 for i in range(40):
  n=rng.randint(3,15)
  s=[f's{i}-{j}' for j in range(n)];t=[f't{i}-{j}' for j in range(n)]
  rng.shuffle(t)
  many=bool(i%2)
  claims=[{'source':x,'target':t[j//2 if many else j]} for j,x in enumerate(s)]
  rng.shuffle(claims)
  base={'source_labels':s,'target_labels':t,'claims':claims,'cardinality':'many-to-one' if many else 'one-to-one','require_target_coverage':not many}
  for mode in ('exact','remove','unknown','duplicate','ambiguity','invalid'):
   d=copy.deepcopy(base)
   if mode=='remove':d['claims'].pop()
   elif mode=='unknown':d['claims']+=[{'source':'unknown-s','target':'unknown-t'}]
   elif mode=='duplicate':d['claims'].append(d['claims'][0])
   elif mode=='ambiguity':
    row=d['claims'][0];other=next(x for x in t if x!=row['target'])
    d['claims'].append({'source':row['source'],'target':other})
    d['cardinality']='one-to-one';d['require_target_coverage']=True
   elif mode=='invalid':d['require_target_coverage']=1
   expected=2 if mode=='invalid' else (1 if oracle(d)[0]=='fail' else 0)
   f.write_text(json.dumps(d))
   a=subprocess.run([sys.executable,str(script),str(f)],capture_output=True);b=subprocess.run([sys.executable,str(script),str(f)],capture_output=True)
   assert a.returncode==b.returncode==expected and a.stdout==b.stdout,(i,mode,a.returncode,a.stdout,a.stderr)
   rep=json.loads(a.stdout)
   if expected==2:assert rep['status']=='invalid'
   else:
    status,findings,cover=oracle(d)
    assert rep['status']==status and rep['findings']==findings and rep['coverage']==cover,(i,mode,rep,findings,cover)
   records.append({'i':i,'mode':mode,'expected':expected,'report':rep})
print(json.dumps(records,sort_keys=True,separators=(',',':')))
