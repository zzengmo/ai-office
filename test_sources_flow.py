"""Integration test: live routing with fixture documents and model responses. No external requests."""
import json,re
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch,Mock
from fastapi.testclient import TestClient
from backend import news,team,office_demo,marketing
from backend.app import create_app
from backend.research.agent import ResearchAgent
from backend.shared.contracts import UsageRecord,ResearchData,DiscoveryData
from backend.evidence import Findings,Verdict
from backend.strategy.feedback import examples
from backend.finance.loop import Alternatives,Review,Revision
from backend.marketing.demo import sample
from backend.marketing.campaign import Proposal
from backend.research.search import TavilySearch
from backend import finance

sentence="2026년 커피 원두 변동비는 한 봉당 1500원으로 조사되었다."
headline=dict(id="a"*20,publisher="시연 신문",date="2026-09-01",title="커피 원두 가격 조사",url="https://example.org/news")
def answer(schema,**kw):
    if schema is Findings:
        out=Findings(facts=[dict(kind="변동비",statement=sentence,citations=[dict(index=0,passage=sentence)])])
    elif schema is Verdict:out=Verdict(accepted=[0])
    elif schema is DiscoveryData:
        out=DiscoveryData(candidates=[dict(candidate_id="c1",target_customer="직장인",title="커피 원두",problem="가격",reason="확인",source_ids=["D1"])])
    elif schema is ResearchData:
        out=ResearchData(business_name="커피 원두",problem="비용",solution="판매",target_segments=["직장인"])
    else:raise AssertionError(schema)
    return out,UsageRecord("mock","completed",3,4)
def feedback_call(role,prompt,schema,payload):
    if schema is Alternatives:return Alternatives(options=examples("원두"))
    if schema is Review:return Review(concern="점검",request="검토",decision="revise")
    return Revision(proposal=examples()[1],reason="가정")
def strategy(ctx,**kw):
    return office_demo.strategy(ctx)
def market(ctx,**kw):
    r=marketing.Request.model_validate(ctx)
    proposal=office_demo.marketing(r)
    return marketing.finalize(r,Proposal.model_validate(proposal))
if __name__=="__main__":
    agent=Mock()
    agent._structured_call.side_effect=answer
    agent.search_client.search.return_value=[dict(url="https://sample.go.kr/data",title="원가 예시",raw_content=sentence+" 상세 조사 안내와 개요입니다.")]
    fn=finance.run
    def run_fin(ctx,**kw):
        return fn(ctx,model=team.demo.ExampleModel(tool_name="Finance",answer=team.demo.sample()["finance"]),search_mode="grounded")
    with TemporaryDirectory() as t,patch.object(ResearchAgent,'from_env',return_value=agent),patch.object(team.strategy,'run',strategy),patch.object(team.finance,'run',run_fin),patch.object(team.marketing,'run',market),patch.object(team,'caller',return_value=feedback_call):
        app=create_app(db_path=Path(t)/'office.db')
        news.setup(app);news._cache={'items':[headline]};team.attach(app,False)
        with TestClient(app) as c:
            k=c.post('/projects',json=dict(prompt="커피",news_id=headline["id"])).json()['project_id']
            base='/projects/'+k
            assert c.get(base+'/news').json()['item']['url']==headline['url']
            c.post(base+'/confirm',json=dict(candidate_id="c1",budget_krw=1000000))
            state=c.get(base+'/status').json()
            assert state['review_required'],state
            path='/review/'+k
            token=re.search("'X-Session':'([^']+)'",c.get(path).text)[1]
            r=c.post(path+'/api',json=dict(op="approve",choice="final",version=1),headers={"X-Session":token})
            assert r.status_code==200
            state=c.get(base+'/status').json()
            assert state['status']=='completed',state
            report=c.get(base+'/results/report').json()['data']['markdown']
            assert headline['url'] in report and 'sample.go.kr/data' in report and sentence in report
            assert 'sample.go.kr/data' in c.get(base+'/results/finance').text
            print('PASS: news -> checked excerpts -> finance approval -> marketing -> report',agent.search_client.search.call_count,'mock searches')
