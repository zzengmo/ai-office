"""End-to-end contract test, temporary database and fixed demo responses."""
import tempfile,os,re
from pathlib import Path

def check():
    from fastapi.testclient import TestClient
    from backend.main import app
    with TestClient(app) as c:
        assert c.get('/health').json()['mode']=='demo'
        models={k:{"model_id":"gpt-4o-mini","reasoning_effort":None} for k in ["research","strategy","finance","marketing"]}
        r=c.post('/projects',json={"prompt":"AI 면접","models":models})
        print(r.status_code,r.text[:120])
        key=r.json()['project_id']
        base='/projects/'+key
        def state():
            v=c.get(base+'/status').json()
            print(v["status"],v["progress"],v["review_required"],[t["error"] for t in v["tasks"] if t["error"]])
            return v
        assert state()["status"]=="awaiting_confirmation"
        d=c.get(base+'/results/discover').json()['data']['candidates'][0]
        r=c.post(base+'/confirm',json=dict(candidate_id=d["candidate_id"],models=models,selected_idea=d["title"],budget_krw=1000000))
        assert state()["review_required"]
        assert c.get(base+'/results/marketing').status_code==409
        review='/review/'+key
        html=c.get(review).text
        token=re.search("'X-Session':'([^']+)'",html)[1]
        def call(**kw):
            resp=c.post(review+'/api',json=kw,headers={'X-Session':token})
            resp.raise_for_status()
            return resp.json()
        assert call(op="get")["pending"]
        s=call(op="approve",version=1,choice="final")
        assert state()["status"]=="completed"
        assert c.get(base+'/results/finance').json()['data']['profit_krw']==520000
        assert c.get(base+'/results/strategy').json()['data']['pricing_assumptions'][0]['monthly_customers']==90
        report=c.get(base+'/results/report').json()['data']['markdown']
        print('report',len(report),'events',len(c.get(base+'/events').json()['events']))
        assert '520,000' in report or '520000' in report
        assert c.get(base+'/usage').json()['total']['call_count']==0
        s=call(op='actual',version=2,actual=dict(month='2026-10',customers=40,sales=400000,fixed=400000,variable=200000))
        assert s['review']['final']['rows'][2]['profit_krw']==-86666
        call(op="approve",version=3,choice="keep")
        assert c.get(base+'/results/report').json()['data']['markdown']==report
        print('PASS')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(AI_OFFICE_DB_PATH=str(Path(d)/"temp.db"),AI_OFFICE_DEMO_MODE="1")
        check()
