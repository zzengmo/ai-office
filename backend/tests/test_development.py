import io
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.development import render
from backend.development.runtime import check,plan
from backend.marketing.performance import investigate
from backend.shared.demo import build_demo_handlers
from types import SimpleNamespace


class DevelopmentTests(unittest.TestCase):
    def test_game_rules_and_supported_scope(self):
        model = dict(name="우주선으로 소행성 피하기", kind="features", price=0,
                     features=[], pitch="", audience="초보자",
                     proposed=dict(kind="dodge", seconds=90, difficulty="easy", lives=2))
        result = plan(model, "", {})
        self.assertEqual(result["rules"], dict(seconds=90, difficulty="easy", lives=2, points=10))
        changed = plan(model, "30초, 목숨 3개, 초당 5점, 어려움", result)
        self.assertEqual(changed["rules"], dict(seconds=30, difficulty="hard", lives=3, points=5))
        self.assertEqual(plan(model, "", changed), changed)
        bakery = dict(model, name="붕어빵 게임 45초 주문당 150점", proposed={})
        self.assertEqual(plan(bakery, "", {})["rules"], dict(seconds=45, points=150, difficulty="normal"))
        for topic in ("퍼즐 게임", "붕어빵 게임에 2인 대전 추가", "우주선 슈팅 게임"):
            self.assertEqual(plan(dict(model, name=topic, proposed={}), "", {})["kind"], "unsupported")

    def test_dodge_and_unsupported_through_approval(self):
        with tempfile.TemporaryDirectory() as root, TestClient(create_app(db_path=Path(root)/"games.db")) as client:
            def approve(topic, selected=None):
                pid = client.post("/projects", json={"prompt":topic}).json()["project_id"]
                base = "/projects/" + pid
                client.post(base+"/confirm", json={"candidate_id":"candidate-01", "selected_idea":selected}).raise_for_status()
                client.post(base+"/finance/approve", json={"choice":"final","approval_version":1}).raise_for_status()
                self.assertEqual(client.get(base+"/status").json()["status"], "completed")
                return base

            base = approve("우주선으로 소행성을 피하는 웹 게임을 만들어 광고로 돈 벌고 싶어")
            dev = client.get(base+"/development").json()
            self.assertEqual(dev["kind"], "dodge")
            self.assertTrue(dev["verified"])
            self.assertEqual(dev["rules"]["lives"], 1)
            first = client.get(base+"/prototype").content
            revision = client.post(base+"/development/revise", json={"version":1,"request":"목숨 3개, 30초, 초당 20점"})
            revision.raise_for_status()
            self.assertEqual(revision.json()["version"], 2)
            updated = client.get(base+"/evidence").json()["notes"]["development"]
            self.assertEqual(updated["version"], 2)
            self.assertEqual(updated["rules"]["lives"], 3)
            self.assertEqual(client.get(base+"/prototype?version=1").content, first)
            self.assertNotEqual(client.get(base+"/prototype").content, first)
            self.assertEqual(client.post(base+"/development/revise", json={"version":2,"request":"목숨 8개"}).status_code, 422)
            self.assertEqual(client.get(base+"/development").json()["version"], 2)

            other = approve("소행성 피하기 게임", "장기 게임을 만들어줘")
            self.assertEqual(client.get(other+"/status").json()["development"]["status"], "unsupported")
            self.assertTrue(client.get(other+"/results/report").json()["data"]["markdown"])
            self.assertEqual(client.get(other+"/development").json()["history"], [])
            self.assertEqual(client.get(other+"/prototype").status_code, 422)
            self.assertEqual(client.get(other+"/development/source").status_code, 422)

    def test_all_web_flows(self):
        for name,kind in [('온라인 쇼핑몰','shop'),('카페 메뉴','cafe'),('예약 서비스','booking'),
                          ('영어 강의','school'),('AI 면접','interview'),('작업 분석','features'),
                          ('맞춤 견적','estimate'),('운동 루틴','planner')]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as root:
                model=plan(dict(name=name,kind=kind,price=14900,features=['연습','비교'],
                                pitch='test@example.com </script> sk-abcdef',audience='초보자'),'',{})
                html=render(model)
                self.assertNotIn('test@example.com',html)
                self.assertNotIn('sk-abcdef',html)
                self.assertEqual(html.count('</script>'),1)
                (Path(root)/'index.html').write_text(html,encoding='utf8')
                check(Path(root),kind)
                self.assertTrue((Path(root)/'preview.png').exists())

    def test_game_topics_follow_the_question_through_approval(self):
        with tempfile.TemporaryDirectory() as folder, TestClient(create_app(db_path=Path(folder)/"topics.db")) as client:
            for topic, kind in [("붕어빵 플래시게임 만들어서 웹으로 사업", "bakery"), ("웹 가챠게임", "collection")]:
                with self.subTest(topic=topic):
                    pid = client.post("/projects", json={"prompt":topic}).json()["project_id"]
                    base = "/projects/" + pid
                    first = client.get(base+"/results/discover").json()["data"]["candidates"][0]
                    self.assertEqual(first["title"], topic)
                    client.post(base+"/confirm", json={"candidate_id":first["candidate_id"]}).raise_for_status()
                    client.post(base+"/finance/approve", json={"choice":"final","approval_version":1}).raise_for_status()
                    result = client.get(base+"/results/report").json()["data"]["markdown"]
                    self.assertIn(topic, result)
                    for unwanted in ("면접", "온라인 판매자용", "직무 구독형", "Zapier"):
                        self.assertNotIn(unwanted, result)
                    dev = client.get(base+"/development").json()
                    self.assertEqual(dev["kind"], kind)
                    self.assertTrue(dev["verified"])
                    self.assertEqual(client.get(base+"/usage").json()["total"]["call_count"], 0)

    def test_revision_and_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            db=Path(root)/'test.db'
            with TestClient(create_app(db_path=db)) as client:
                url='/projects/'+client.post('/projects',json={'prompt':'체험'}).json()['project_id']
                self.assertEqual(client.get(url+'/prototype').status_code,409)
                client.post(url+'/confirm',json={'candidate_id':'candidate-01','selected_idea':'디저트 카페','budget_krw':3000000})
                client.post(url+'/finance/approve',json={'choice':'final','approval_version':1})
                first=client.get(url+'/development').json()
                self.assertTrue(first['verified'])
                self.assertEqual(first['kind'],'cafe')
                old=client.get(url+'/prototype').content
                body=dict(request='어두운 다크 모드',version=1)
                changed=client.post(url+'/development/revise',json=body).json()
                self.assertEqual(changed['version'],2)
                self.assertEqual(changed['theme'],'dark')
                self.assertEqual(client.post(url+'/development/revise',json=body).status_code,409)
                self.assertEqual(client.post(url+'/development/revise',json=dict(request='지원되지 않는 요구',version=2)).status_code,422)
                self.assertEqual(client.get(url+'/prototype?version=1').content,old)
                self.assertNotEqual(old,client.get(url+'/prototype').content)
                self.assertEqual(client.get(url+'/prototype?version=99').status_code,404)
                z=ZipFile(io.BytesIO(client.get(url+'/development/source').content))
                self.assertEqual(z.read('index.html'),client.get(url+'/prototype').content)
            with TestClient(create_app(db_path=db)) as client:
                self.assertEqual(client.get(url+'/evidence').json()['notes']['development']['version'],2)
                self.assertEqual(len(client.get(url+'/development').json()['history']),2)

    def test_no_duplicate_marketing_search(self):
        calls=[]
        ctx=SimpleNamespace(input={'selected_idea':'교육'},previous_results={'research':{'data':{
            'competitors':[{'name':'경쟁사A'}],
            'sources':[{'title':'경쟁사A 프로모션','source_id':'S1','evidence':'플랫폼1 CPC'}]}}})
        investigate(ctx,{'channels':[{'name':'플랫폼1'},{'name':'플랫폼2'}]},
                    lambda query:calls.append(query) or [])
        self.assertEqual(len(calls),1)
        self.assertIn('플랫폼2',calls[0])
