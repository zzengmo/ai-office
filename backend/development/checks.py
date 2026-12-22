"""Exercise the delivered app in a fresh offline browser context."""
def exercise(page, kind):
    if kind == "idle":
        page.wait_for_function("s.hp < health() || s.stage > 1")
        page.click("#upgrade")
        assert page.evaluate("s.sword===1 && attack()>10")
        page.click("#skill")
        page.wait_for_function("s.stage>=2")
        page.wait_for_function("s.level>=2",timeout=12000)
        page.click("#lamp")
        assert page.evaluate("s.lamp===1")
        assert page.evaluate("""()=>{
            for(let n=0;n<r.boss && !boss();n++)strike(10000);
            const stage=s.stage;
            if(!boss())return false;
            strike(10000);return s.stage===stage+1;
        }""")
        page.click("#save")
        last=page.evaluate("s.stage")
        page.reload()
        assert page.evaluate("s.stage")>=last and page.evaluate("s.sword===1 && s.lamp===1")
        page.evaluate("""()=>{s.busy=true;s.at=Date.now()-90000;localStorage.setItem(storage,JSON.stringify(s))}""")
        page.evaluate("load();hud()")
        assert "방치 보상" in page.inner_text("#notice")
    elif kind == "portfolio":
        page.locator("#cards summary").first.click()
        page.locator("#cards button").first.click()
        page.click("#prepare")
        assert page.input_value("#details").strip() in page.inner_text("#letter")
    elif kind == "runner":
        page.keyboard.press("Space")
        page.wait_for_selector('#run[data-pose="jump"]')
        page.wait_for_selector('#run[data-pose="run"]')
        page.keyboard.down("ArrowDown")
        page.wait_for_selector('#run[data-pose="slide"]')
        page.keyboard.up("ArrowDown")
        page.wait_for_selector('#run[data-pose="run"]')
        # Run the actual collision and scoring loop at a fixed timestep.
        assert page.evaluate("""()=>{
          objects=[{x:160,z:24,type:'star'}];const before=score;tick(.01)
          if(score-before!==rules.points)return false
          objects=[{x:158,z:38,type:'gate'}];slide(true);tick(.01);slide(false)
          if(lives!==rules.lives)return false
          objects=[{x:158,z:0,type:'box'}];tick(.01)
          if(lives!==rules.lives-1)return false
          for(let n=0;n<5&&state==='running';n++){
            inv=0;objects=[{x:158,z:0,type:'box'}];tick(.01)
          }
          return state==='lost'
        }""")
        page.click("#start")
        assert page.evaluate("state==='running' && lives===rules.lives && score===0")
    elif kind == "apparel":
        products=page.evaluate("items")
        filters=page.locator("[data-category]")
        if filters.count()>2:
            filters.nth(1).click()
            shown=page.locator(".item:visible").count()
            assert 0<shown<len(products)
            filters.first.click()
            assert page.locator(".item:visible").count()==len(products)
        for i,item in enumerate(products):
            page.click(f"#item{i}")
            assert page.is_disabled("#add")
            for j,qty in enumerate(item["stock"]):
                assert page.locator(f"#size option[value='{j}']").is_disabled()==(qty==0)
            page.click("#back")
        available=next(((i,j) for i,p in enumerate(products) for j,n in enumerate(p["stock"]) if n), None)
        if available is None:
            page.click("#basket")
            assert page.is_disabled("#order")
            return
        i,j=available
        page.click(f"#item{i}")
        page.select_option("#size",str(j))
        page.click("#add")
        assert f"{products[i]['price']:,}원" in page.inner_text("#total")
        page.reload()
        page.click("#basket")
        page.click("#order")
        page.wait_for_selector("#download")
        page.reload()
        page.click("#basket")
        assert products[i]["name"] in page.inner_text("#last")
        assert page.is_disabled("#order")
    elif kind == "quiz":
        answers=page.evaluate("spec.questions.map(q=>q.correct)")
        for n in answers:
            page.locator(".choice").nth(n).click()
            page.click("#next")
        assert page.inner_text("#result")==f"정답 {len(answers)} / {len(answers)}"
        page.click("#box button")
        page.wait_for_selector("#start")
    elif kind == "workspace":
        columns=page.evaluate("spec.columns")
        for i,col in enumerate(columns):
            if col["type"]!="select":
                page.fill(f"#field{i}",{"number":"3","date":"2026-01-15","text":"첫 항목"}[col["type"]])
        page.click("#save")
        page.reload()
        assert "1건" in page.inner_text("#summary")
        page.fill("#filter","__no_record__")
        assert "0건" in page.inner_text("#summary")
        page.fill("#filter","")
        with page.expect_download():
            page.locator("#list button").last.click()
        page.locator(".row button").first.click()
        assert "0건" in page.inner_text("#summary")
