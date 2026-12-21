import json,unittest
from unittest.mock import Mock,patch
from datetime import datetime,timezone
from backend.news import parse
from backend.evidence import (document,grounded,Fact,Findings,Verdict,collect,investigate,format_facts,missing,
                              label_finance,append_report)
from backend.shared.contracts import AgentInput,ResearchData,UsageRecord,validate_agent_output
from backend.marketing.demo import sample
from backend import office_demo

quote="2025년 조사에서 커피 원두의 평균 변동비는 한 봉당 1500원으로 나타났다."
other="커피 원두 한 봉당 변동비는 2025년 평균 1500원이었다."
def doc(host,text):
    return document(dict(url="https://"+host+"/article",title="원두 비용 조사",raw_content=text+" 자세한 조사 정보와 해당 항목의 상세 설명입니다."),"원두")
def fact(*quotes):
    return Fact(kind="변동비",statement="2025년 커피 원두 한 봉당 평균 변동비는 1500원이다.",
        citations=[dict(index=i,passage=q) for i,q in enumerate(quotes)])

class EvidenceTests(unittest.TestCase):
    def test_no_snippets_or_bad_links(self):
        self.assertIsNone(document(dict(url="https://a.com",title="X",content=quote),"원두"))
        for host in ("localhost","127.0.0.1","fake.com@a.com"):
            self.assertIsNone(doc(host,quote))
    def test_gate(self):
        self.assertFalse(grounded(fact(quote),[doc("media.com",quote)]))
        self.assertFalse(grounded(fact(quote,other),[doc("a.media.co.kr",quote),doc("b.media.co.kr",other)]))
        self.assertFalse(grounded(fact(quote,quote),[doc("media.com",quote),doc("other.com",quote)]))
        self.assertFalse(grounded(fact(quote+'오류'),[doc("example.go.kr",quote)]))
        f=fact(quote)
        f.statement=f.statement.replace("1500","2500")
        self.assertFalse(grounded(f,[doc("a.go.kr",quote)]))
        self.assertTrue(grounded(fact(quote),[doc("a.go.kr",quote)]))
        self.assertEqual(len(grounded(fact(quote,other),[doc("a.co.kr",quote),doc("b.com",other)])),2)
    def test_targeted(self):
        agent=Mock()
        x=AgentInput('id','research',sample()['input'],{},'test')
        parsed=ResearchData.model_validate(office_demo.research(x)['data'])
        parsed.market_findings=[]
        agent._structured_call.return_value=(parsed,UsageRecord('test','completed'))
        seen=[]
        def search(agent,x,queries,topic,logs,notes):
            seen.append(queries)
            if len(seen)>1:return []
            return [dict(kind='변동비',statement=quote,sources=grounded(fact(quote),[doc("a.go.kr",quote)]))]
        with patch('backend.evidence.collect',side_effect=search):
            data=validate_agent_output('research',investigate(agent,x).output).data
        self.assertEqual(list(map(len,seen)),[3,1,2])
        self.assertEqual(data["market_findings"][0]["source_ids"],["S1"])
        f=sample()['previous_results']['finance']['data']
        label_finance(f,data['market_findings'],data['sources'])
        self.assertIn('https://a.go.kr/article',str(f['assumptions']))
        self.assertFalse(missing([dict(kind=k) for k in ('고정비','변동비','채널','광고비')]))
    def test_rejection(self):
        agent=Mock()
        x=AgentInput('id','research',sample()['input'],{},'test')
        agent.search_client.search.return_value=[dict(title='통계',url='https://a.go.kr',raw_content=quote+' 통계 연감 부록입니다.')]
        agent._structured_call.side_effect=[(Findings(facts=[fact(quote)]),None),(Verdict(accepted=[]),None)]
        self.assertEqual(collect(agent,x,['q'],'원두',[],[]),[])
        self.assertEqual(agent._structured_call.call_count,2)
    def test_news(self):
        xml='<rss><channel><item><title>지역 관광 활성화</title><link>https://news.com/a</link><pubDate>Tue, 01 Dec 2026 10:15:00 +0900</pubDate></item></channel></rss>'.encode()
        now=datetime(2026,12,2,tzinfo=timezone.utc)
        self.assertEqual(len(parse(xml,'A','news.com',now)),1)
        self.assertEqual(parse(xml,'A','other.com',now),[])
        self.assertEqual(parse(xml,'A','news.com',now.replace(day=20)),[])
