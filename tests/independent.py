"""Independent synthetic CLI tests. Usage: python tests/independent.py ."""
import csv, json, subprocess, sys, tempfile, hashlib
from decimal import Decimal as D
from pathlib import Path
from itertools import product as X
APP = Path(sys.argv[1]).resolve()
results = []
def check(name, value, actual):
    results.append((name, bool(value)))
    print('PASS' if value else 'FAIL', name, str(actual)[:210])
def common(k):
    return dict(dataset='SYNTHETIC',dgp=k,propensity='path',estimator='hajek')
def ev(ids=('A','B'),passes=('copula',),**extra):
    x={f:'attestation_'+f for f in 'run version split definitions initial reward costs weighting sample reference'.split()}
    return dict(plugin=x,target=x.copy(),ids=list(ids),passes=list(passes),variant='copula',**extra)
def raw(k='test/n500',p=('-0.1','-0.3'),c=('-0.35','-0.20'),g=('-0.50','-0.32'),keys='AB'):
    return [dict(**common(k),source='copula',group=grp,propensity_rows='trajectory',policy_id=i,mean=v,gold=ref)
            for grp,vals in [('plugin',p),('posterior',c)] for i,v,ref in zip(keys,vals,g)]
def ranking(k,loss,norm=(None,None),n=3,ties=0):
    return [dict(**common(k),variant=v,regret=x,regret_norm=y,n_policies=n,n_true_ties=ties)
            for v,x,y in zip(('plugin','copula'),loss,norm)]
def storecsv(path,rows):
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)
def run(rows,e=None,flags=(),plan=None):
    with tempfile.TemporaryDirectory(prefix='paired review ') as dirname:
        d=Path(dirname)
        file=d/'in.csv'
        storecsv(file,rows)
        args=[sys.executable,'-B',str(APP/'src'),str(file),'--out',str(d/'out'),*flags]
        if e is not None:
            ee=d/'decl.json'
            ee.write_text(json.dumps(e),encoding='utf8')
            args+=['--evidence',str(ee)]
        if plan: plan(d);args+=['--run',str(d)]
        def digest():
            return {p.relative_to(d):hashlib.sha256(p.read_bytes()).hexdigest() for p in d.rglob('*') if p.is_file() and 'out' not in p.relative_to(d).parts}
        before=digest()
        p=subprocess.run(args,cwd=d,capture_output=True)
        assert before==digest()
        if p.returncode not in (0,3): raise RuntimeError(p.stderr)
        data=json.loads((d/'out/audit.json').read_text(encoding='utf8'))
        return {x['dgp']:x for x in data['leaves']},data['summary']
def brief(r):
    return {k:r[k] for k in ('status','reason','switch','benefit','delta','delta_low','delta_high','tie_mode','reference_conflict') if k in r}
def custom():
    rows=[];e={}
    def add(k,r,expect=True):
        rows.extend(r)
        if expect:e[k]=ev()
    add('win',raw('win')); add('loss',raw('loss',g=('-.32','-.50')))
    add('offset',raw('offset',p=('3.9','3.7'),c=('3.65','3.8')))
    add('renamed',raw('renamed',keys='XY'),False)
    add('tie',raw('tie',p=(-1,-1),c=(-1,-1))[:2]+raw('tie',p=(-1,-1),c=(-1,-1))[:1:-1])
    add('equal',raw('equal',g=(-1,-1)))
    for k,flip in [('removed',True),('unknown',False)]:
        r=raw(k,p=(3,2,4),c=(1,2,4),g=(1,2,3),keys='ABC')
        add(k,[b for b in r if b['policy_id']!='C'],False)
        if flip:e[k]=ev('ABC')
    for k,field,x,y in [('id','policy_id','A','C'),('split','split','S1','S2'),('source','source','copula','clt'),
            ('reward','reward','a','b'),('gold','gold','-.32','-.8'),
            ('def','policy_hash','one','two'),('action','action','labA','labB'),
            ('features','features','base,labA','base,labB'),('DGP','dgp_id','X','Y'),
            ('path','n_on_path','1','2'),('draws','n_draws','1','0')]:
        r=raw(k);i=0 if field in ('policy_id','gold','source') else 2
        if k=='gold':r[1]['gold']=y
        elif field in ('policy_id','source'):r[i][field]=y
        else:
            for item in r:item[field]=x
            r[i][field]=y
        add(k,r)
    r=raw('goldleaf')
    for b in r:b['dgp_id']='dgp0'
    r += [dict(b,mean=b['gold'],source='gold',group='gold',dgp_id='dgp1') for b in r[:2]]
    add('goldleaf',r)
    for k in ('earlier','other'):
        r=raw(k)
        for b in r:b['dgp']='z/'+k
        if k=='earlier':r[0]['dgp']='z/renamed'
        rows.extend(r)
    r=raw('pool')
    add('pool',r+[dict(x,source='clt',mean=y) for x,y in zip(r[:2],('-.6','-.02'))])
    add('extra_pass',raw('extra_pass')+[dict(x,source='clt') for x in raw('extra_pass')[:2]])
    add('missing_pass',raw('missing_pass'))
    e['missing_pass']['passes']=['copula','clt']
    e['pool']['passes']=['copula','clt']
    add('disagree',raw('disagree'));e['disagree']['target']['reference']='different'
    out,s=run(rows,e,('--ordered',))
    for k in ('win','loss','offset','renamed','tie','equal','removed','unknown','id','split','source','reward','gold','def','action','features','DGP','path','draws','goldleaf','pool','disagree','missing_pass','extra_pass'):
        r=out[k]
        if k in ('win','offset','renamed','loss'):ok=D(r['delta'])==D('-.18' if k=='loss' else '.18')
        elif k=='tie':ok=r.get('tie_mode')=='order_only' and r['switch']=='yes'
        elif k=='equal':ok=r['outcome']=='equal_switch'
        elif k=='unknown':ok=r['status']=='conditional'
        elif k in ('disagree','gold','goldleaf'):ok=r['benefit']=='unknown'
        elif k=='pool':ok=r['switch']=='yes' and r.get('pooled_display_switch')=='no'
        else:ok=r['status'] in ('incompatible','insufficient')
        check(k,ok,brief(r))
    check('changed key never paired',not any(out['z/'+k]['status']=='confirmed' for k in ('earlier','renamed')) and out['z/earlier']['status']=='insufficient', brief(out['z/earlier']))
def meta():
    def plan(d):
        (d/'dgps.tsv').write_text('d0\tSYNTHETIC\t500,1000\t0.05\t7\tpolicies.json\t2\t3\n')
    k='d0_SYNTHETIC/n500'
    out,s=run(raw(k),{k:ev()},plan=plan)
    check('missing size',s['planned_strict_bounds']==['1/2','2/2'],s['planned_strict_bounds'])
    def bad(d):
        plan(d);p=d/k;p.mkdir(parents=True)
        (p/'dgp_config.json').write_text('{"seed": 8}')
    out,s=run(raw(k),{k:ev()},plan=bad)
    check('wrong seed',out[k]['status']=='incompatible',brief(out[k]))
def rankcheck():
    tests=[('valid',('0.2','0.1'),('2','1'),3,0,'better'),
           ('tie',('0.1','0.1'),('1.5','1.5'),3,1,'unknown'),
           ('two_impossible',('0.15','0.05'),('1.5','0.5'),2,0,'invalid'),
           ('sum_exceeds_n',('0.25','0.15'),('2.5','1.5'),3,0,'invalid'),
           ('missing_raw',('0',''),('1','0'),3,0,'invalid'),
           ('missing_norm',('0','0.1'),('1',''),3,0,'invalid'),
           ('three_unspent',('',''),('1','0.5'),3,1,'invalid'),
           ('two_raw',('.13','.07'),('',''),2,0,'invalid'),
           ('same_two',('.2','.2'),('2','2'),2,0,'equal'),
           ('two_valid',('.2','0'),('2','0'),2,0,'better'),
           ('bad_scale',('0.1','0.08'),('1','1.6'),3,0,'invalid')]
    for err in ('0','0.0001'):
        rows=[];es={}
        for k,v,y,n,t,expect in tests:
            rows+=ranking(k,v,y,n,t)
            es[k]=ev(range(n),span='0.1')
        out,s=run(rows,es,('--loss-error',err))
        for k,v,y,n,t,expect in tests:
            r=out[k]
            ok=(r['status'] in ('incompatible','insufficient') if expect=='invalid' else r['switch']=='unknown' if expect=='unknown' or (expect=='equal' and D(err)) else r['benefit']==expect)
            check('rank '+k+' epsilon='+err,ok,brief(r))
def corners():
    # Independent oracle: direct maximization of each corner and regret subtraction.
    def opt(z,ordered):
        def win(x):
            L=[k for k,a in enumerate(x) if a==max(x)]
            return L[:1] if ordered else L
        return set(q for a in X(*z) for q in win(a))
    pool=list(X([0,1,2],repeat=3))
    base=[(i,j) for i in pool for j in pool]
    for ordered in (False,True):
        rows=[];expected={}
        for num,(x,y) in enumerate(base):
            k='d'+str(num);g=[1,3,5]
            rows+=raw(k,x,y,g,'ABC')
            a,b=[opt([(t-1,t+1) for t in v],ordered) for v in (x,y)]
            val=[(max(z)-z[i])-(max(z)-z[j]) for z in X(*[(v-1,v+1) for v in g]) for i,j in X(a,b)]
            expected[k]=(a,b,min(val),max(val))
        out,s=run(rows,flags=['--score-error','1','--gold-error','1']+(['--ordered'] if ordered else []))
        assert len(out)==len(base)
        def good(k,r):
            a,b,u,v=expected[k]
            return [sorted('ABC'[i] for i in group) for group in (a,b)]==[r['plugin_possible'],r['target_possible']] and (D(r['delta_low']),D(r['delta_high']))==(u,v)
        errors=[k for k,r in out.items() if not good(k,r)]
        check('raw corners ordered='+str(ordered),not errors,(len(base),errors[:3]))
    rows=[];evs={};expected={}
    for num,(x,y) in enumerate(base):
        k='d'+str(num);g=(0,1,2)
        rows.extend(dict(**common(k),variant=m,policy_id=i,mean=v,gold=r)
                    for m,q in [('plugin',x),('plugin',y),('copula',(0,2,1))] for i,v,r in zip('ABC',q,g))
        evs[k]=ev('ABC',('clt','copula'))
        expected[k]=opt(list(zip(x,y)),False)
    out,s=run(rows,evs)
    errors=[k for k,r in out.items() if r.get('plugin_possible')!=sorted('ABC'[i] for i in expected[k])]
    check('anonymous copies',len(out)==len(base) and not errors,(len(out),errors[:3]))
def target_order():
    k='target_tie'
    rows=[dict(**common(k),variant=m,policy_id=i,mean=v,gold=g)
          for m,p in [('plugin',(2,1)),('plugin',(2,1)),('copula',(3,3))]
          for i,v,g in zip('AB',p,(1,2))]
    out,_=run(rows,{k:ev('AB',('copula','clt'))},('--ordered',))
    r=out[k]
    check('known target order despite anonymous copies',r.get('target_first')=='A' and r['switch']=='no',brief(r))
def distributions():
    # Separate finite-state matching oracle tracking all feasible (switches, improvements) pairs.
    from functools import lru_cache
    @lru_cache(None)
    def states(x,y):
        if not sum(x):return {(0,0)}
        i=next(k for k,v in enumerate(x) if v)
        a=list(x);a[i]-=1
        ret=set()
        for j,num in enumerate(y):
            if num:
                b=list(y);b[j]-=1
                ret.update((s+(i!=j),g+(i>j)) for s,g in states(tuple(a),tuple(b)))
        return ret
    num=0
    for n in range(1,8):
        z=[p for p in X(range(n+1),repeat=4) if sum(p)==n]
        for x,y in X(z,z):
            S,G=zip(*states(x,y))
            assert min(S)==n-sum(min(i,j) for i,j in zip(x,y))
            assert max(S)==n-max(0,max(i+j-n for i,j in zip(x,y)))
            assert min(G)==max(sum(y[:i+1])-sum(x[:i+1]) for i in range(4))
            assert max(G)==n-max(sum(x[:i+1])-sum(y[:i]) for i in range(4))
            num+=1
            if sum(x[2:]+y[2:]) == 0:
                # For binary losses, changes have the parity of the net improvement.
                delta=y[0]-x[0]
                assert set(states(x,y))=={(k,(k+delta)//2) for k in range(min(S),max(S)+1,2)}
    check('marginal histogram bounds',True,num)
if __name__=='__main__':
    custom();meta();rankcheck();corners();target_order();distributions()
    failed=[k for k,v in results if not v]
    print('Group failures',len(failed), 'of',len(results), failed)
    sys.exit(int(bool(failed)))
