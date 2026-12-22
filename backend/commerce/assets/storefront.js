import {home, byId, esc, won, date, orderLabels, request, imagePaths, photo,
    notice, readStorage, writeStorage} from "./common.js";

const content=byId("content");
const key=home+":basket";
let data, quantityMap=readStorage(key,{}), gallery=0, sort="new", renderId=0, authMode="login";
if (!quantityMap || typeof quantityMap!=="object" || Array.isArray(quantityMap)) quantityMap={};
let pending=readStorage(key+":order",null);
const count=()=>Object.values(quantityMap).filter(Number.isInteger).reduce((a,b)=>a+b,0);
const title=(name,caption="")=>'<div class="page-title"><h1>'+esc(name)+'</h1>'+(caption?'<p class="muted">'+esc(caption)+'</p>':'')+'</div>';
const button=(label,href)=>'<a class="button" href="'+esc(href)+'">'+esc(label)+'</a>';
const hash=(name,param)=>'#'+name+(param?':'+encodeURIComponent(param):'');
const getRoute=()=>{
    const [name,param=""]=location.hash.slice(1).split(":");
    try { return [name || "home",decodeURIComponent(param)]; }
    catch { return ["home",""]; }
};
function saveCart() {
    writeStorage(key,quantityMap);
    pending=null;
    writeStorage(key+":order",null);
    header();
}

function header() {
    const shop=data.shop;
    document.title=shop.name+" · 의류 쇼핑몰";
    byId("brand").textContent=byId("footer-brand").textContent=shop.name;
    byId("account-link").textContent=data.member?"마이페이지":"로그인 · 가입";
    byId("cart-link").textContent="쇼핑백 ("+count()+")";
    byId("categories").innerHTML='<a href="#list">전체 상품</a>'+data.categories.map(cat=>
        '<a href="'+hash("category",cat)+'">'+esc(cat)+'</a>').join("");
}

function products() {
    return data.products.map(p=>[p,p.variants]).flatMap(([p,vs])=>vs.map(v=>({p,v})));
}

function list(route,param) {
    let matches=data.products.filter(p=>route==="category"?p.category===param:
        route==="search"?[p.name,p.category,p.description,...p.variants.map(v=>v.color)]
            .join(" ").toLowerCase().includes(param.toLowerCase()):true);
    if(sort==="low") matches.sort((a,b)=>a.price-b.price);
    if(sort==="high") matches.sort((a,b)=>b.price-a.price);
    const name=route==="category"?param:route==="search"?"검색 결과 · "+param:"전체 컬렉션";
    return '<section aria-label="'+esc(name)+'"><div class="line collection-head"><div><h2>'+esc(name)+'</h2>'+
        '<small>상품 '+matches.length+'개</small></div><label class="visually-hidden" for="sort">상품 정렬</label>'+
        '<select id="sort"><option value="new">신상품순</option><option value="low"'+(sort==="low"?' selected':'')+
        '>낮은 가격순</option><option value="high"'+(sort==="high"?' selected':'')+'>높은 가격순</option></select></div>'+
        (matches.length?'<div class="products">'+matches.map(p=>'<a class="card" href="'+hash("item",p.id)+'">'+
            photo(p)+'<h3>'+esc(p.name)+'</h3><span class="price">'+won(p.price)+'</span><small>'+
            esc(p.category)+(p.variants.some(v=>v.stock>0)?'':' · 품절')+'</small></a>').join("")+'</div>':
            '<div class="empty">여기에 표시할 상품이 없습니다. 전체 상품이나 다른 분류를 살펴보세요.</div>')+'</section>';
}

function landing() {
    const shop=data.shop;
    return '<section class="hero '+(shop.showcase?"":"no-photo")+'"><div class="hero-copy"><small class="hero-tag">'+
        '컬렉션</small><h1>'+esc(shop.headline)+'</h1><p>'+esc(shop.introduction)+'</p>'+
        '<a class="button" href="#list">컬렉션 보기 →</a></div>'+
        (shop.showcase?'<img src="/shop-assets/campaign.webp" alt="린넨 셔츠와 샌드 팬츠 컬렉션">':'')+'</section>'+
        list("list","");
}

function item(id) {
    const p=data.products.find(x=>x.id===id);
    if(!p) return title("상품을 찾을 수 없습니다")+button("전체 상품","#list");
    const images=imagePaths(p);
    return button("← 컬렉션","#list")+'<section class="detail"><div><div id="detail-photo">'+photo(p,gallery,false)+'</div>'+
        (images.length>1?'<div class="thumbs" aria-label="다른 상품 사진">'+images.map((src,i)=>
            '<button data-photo="'+i+'" aria-label="상품 사진 '+(i+1)+'"><img alt="" src="'+esc(src)+'"></button>').join("")+'</div>':'')+
        '</div><div class="detail-info"><span class="meta">'+esc(p.category)+'</span><h1>'+esc(p.name)+'</h1>'+
        '<div class="price">'+won(p.price)+'</div><p class="description">'+esc(p.description)+'</p>'+
        '<form id="add-form" class="stack"><label>색상 · 사이즈<select id="item-variant" required><option value="">옵션을 선택하세요</option>'+
        p.variants.map(v=>'<option value="'+v.id+'" '+(v.stock>0?'':'disabled')+'>'+esc(v.color+' / '+v.size)+
            ' · '+(v.stock>0?'재고 '+v.stock+'개':'품절')+'</option>').join("")+
        '</select></label><label>수량<input id="item-quantity" type="number" min="1" max="30" value="1" required></label>'+
        '<button class="primary" type="submit" '+(p.variants.some(v=>v.stock>0)?'':'disabled')+'>쇼핑백에 담기</button></form></div></section>';
}

function basketRows() {
    const lookup=new Map(products().map(({p,v})=>[v.id,{p,v}]));
    return Object.entries(quantityMap).filter(([,qty])=>Number.isInteger(qty)&&qty>0)
        .map(([id,qty])=>({id,qty,...lookup.get(id)}));
}

function cart() {
    const rows=basketRows();
    if (!rows.length) return title("쇼핑백")+'<div class="empty">쇼핑백이 비어 있습니다.</div>'+button("컬렉션 보기","#list");
    const value=rows.reduce((sum,x)=>sum+(x.p?.price||0)*x.qty,0);
    const invalid=rows.some(x=>!x.v||x.qty>x.v.stock||x.qty>30);
    const items=rows.map(({p,v,id,qty})=>'<div class="cart-line">'+(p?photo(p):'<span class="photo-empty">종료</span>')+
        '<div><b>'+esc(p?.name||"판매 종료 상품")+'</b><p class="meta">'+esc(v?v.color+' / '+v.size+' · 재고 '+v.stock+'개':"쇼핑백에서 상품을 삭제하세요.")+
        '</p>'+(p?'<p>'+won(p.price*qty)+'</p>':'')+'</div><div class="actions">'+
        (v?'<input type="number" aria-label="수량" min="1" max="30" data-quantity="'+esc(id)+'" value="'+qty+'">':'')+
        '<button data-remove="'+esc(id)+'" class="text-button">삭제</button></div></div>').join("");
    const checkout=invalid?'<div class="empty">품절 또는 수량을 확인해야 할 상품이 있습니다.</div>':
        !data.member?button("로그인하고 주문 접수","#account"):
        '<form id="checkout" class="stack"><label>받는 분<input name="recipient" value="'+esc(data.member.name)+'" maxlength="80" required></label>'+
        '<label>연락처<input name="phone" type="tel" maxlength="23" required placeholder="010-0000-0000"></label>'+
        '<label>배송 주소<input name="address" autocomplete="street-address" maxlength="240" required></label>'+
        '<button class="primary" type="submit">주문 요청 접수</button><p class="muted">결제는 진행되지 않습니다. 접수된 주문은 마이페이지에서 확인하세요.</p></form>';
    return title("쇼핑백")+'<div class="grid-pair"><section class="block"><h2>담은 상품</h2>'+items+'</section>'+
        '<section class="block stack"><h2>주문 정보</h2><div class="line"><span>상품 합계</span><strong class="total">'+won(value)+'</strong></div>'+
        checkout+'</section></div>';
}

async function account() {
    if(!data.member) {
        const join=authMode==="signup";
        return title(join?"회원 가입":"로그인")+'<div class="grid-pair"><section class="block"><form id="auth-form" class="stack">'+
            (join?'<label>이름<input name="name" autocomplete="name" maxlength="70" required></label>':'')+
            '<label>이메일<input name="email" type="email" autocomplete="email" maxlength="180" required></label>'+
            '<label>비밀번호<input name="password" type="password" minlength="10" maxlength="128" autocomplete="'+
            (join?"new-password":"current-password")+'" required></label><button class="primary" type="submit">'+(join?"가입하기":"로그인")+
            '</button><button type="button" class="text-button" id="switch-auth">'+(join?"이미 가입했어요":"새 계정 만들기")+
            '</button></form></section><aside class="block"><h3>마이페이지</h3><p>접수한 주문과 배송 상태를 한곳에서 확인할 수 있습니다.</p></aside></div>';
    }
    const orders=await request("/orders");
    return title("마이페이지")+'<div class="grid-pair"><section class="block"><h2>주문 내역</h2>'+
        (orders.length?orders.map(o=>'<article class="block stack"><div class="line"><strong>'+esc(date(o.created_at))+
            '</strong><span class="pill">'+esc(orderLabels[o.state])+'</span></div>'+
            o.items.map(i=>'<p>'+esc(i.product_name+' / '+i.color+' / '+i.size)+' · '+i.quantity+'개</p>').join("")+
            '<p class="price">'+won(o.total)+'</p>'+(o.tracking?'<p>배송 기록 '+esc(o.tracking)+'</p>':'')+
            (o.state==="received"?'<button data-cancel="'+o.id+'">주문 요청 취소</button>':'')+'</article>').join(""):
            '<p class="empty">접수된 주문이 없습니다.</p>')+'</section>'+
        '<section class="block"><h2>회원 정보</h2><p class="muted">'+esc(data.member.email)+'</p><form id="profile-form" class="stack">'+
        '<label>표시 이름<input name="name" value="'+esc(data.member.name)+'" maxlength="70" required></label>'+
        '<button type="submit">이름 변경</button><button type="button" id="logout">로그아웃</button></form></section></div>';
}

async function render({refresh=false,scroll=false}={}) {
    const id=++renderId;
    const [route,param]=getRoute();
    try {
        if(!data||refresh) {
            const next=await request("/catalog");
            if(id!==renderId)return;
            data=next;
        }
        header();
        let html;
        if(route==="item") html=item(param);
        else if(route==="cart") html=cart();
        else if(route==="account") html=await account();
        else if(route==="home") html=landing();
        else html=list(route,param);
        if(id!==renderId)return;
        content.innerHTML=html;
        content.setAttribute("aria-busy","false");
        if(scroll)scrollTo(0,0);
    }catch(error) {
        if(id!==renderId)return;
        content.innerHTML='<p class="empty">'+esc(error.message)+'</p>';
        content.setAttribute("aria-busy","false");
    }
}

byId("search-form").addEventListener("submit", event => {
    event.preventDefault();
    const value=byId("search-box").value.trim();
    location.hash=value?hash("search",value):"#list";
});
document.querySelector(".skip").addEventListener("click",event=>{
    event.preventDefault();
    content.focus();
    content.scrollIntoView();
});
window.addEventListener("hashchange",()=>{gallery=0;render({scroll:true,refresh:true});});
document.addEventListener("change",event=>{
    const el=event.target;
    if(el.id==="sort"){sort=el.value;render();return;}
    if(el.dataset.quantity) {
        const n=Number(el.value);
        if(!Number.isInteger(n)||n<1||n>30){notice("수량은 1~30개를 입력하세요.",true);return;}
        quantityMap[el.dataset.quantity]=n;saveCart();render();
    }
});
document.addEventListener("click",async event=>{
    const el=event.target.closest("button");
    if(!el)return;
    if(el.dataset.photo!==undefined) {
        gallery=Number(el.dataset.photo);
        const product=data.products.find(x=>x.id===getRoute()[1]);
        if(product)byId("detail-photo").innerHTML=photo(product,gallery,false);
    } else if(el.dataset.remove) {
        delete quantityMap[el.dataset.remove];saveCart();render();
    } else if(el.id==="switch-auth") {
        authMode=authMode==="login"?"signup":"login";render();
    } else if(el.id==="logout"||el.dataset.cancel) {
        if(el.dataset.cancel&&!confirm("접수된 주문을 취소할까요?"))return;
        el.disabled=true;
        try {
            await request(el.id==="logout"?"/logout":"/orders/"+el.dataset.cancel+"/cancel","POST");
            notice(el.id==="logout"?"로그아웃했습니다.":"주문을 취소했습니다.");
            await render({refresh:true});
        }catch(error){notice(error.message,true);el.disabled=false;}
    }
});
content.addEventListener("submit",async event=>{
    event.preventDefault();
    const form=event.target, el=event.submitter || form.querySelector('button[type="submit"]');
    if(!el)return;
    if(form.id==="add-form") {
        const id=byId("item-variant").value, n=Number(byId("item-quantity").value);
        const stock=products().find(x=>x.v.id===id)?.v.stock || 0;
        if(!Number.isInteger(n)||n<1||n+(quantityMap[id]||0)>Math.min(stock,30)){
            notice("선택한 옵션의 남은 재고와 수량을 확인하세요.",true);return;
        }
        quantityMap[id]=(quantityMap[id]||0)+n;saveCart();notice("쇼핑백에 상품을 담았습니다.");
        location.hash="#cart";return;
    }
    el.disabled=true;
    try {
        const values=Object.fromEntries(new FormData(form));
        if(form.id==="auth-form") {
            await request("/"+authMode,"POST",values);notice("로그인했습니다.");
        } else if(form.id==="profile-form"){
            await request("/profile","PUT",values);notice("이름을 바꿨습니다.");
        } else if(form.id==="checkout"){
            const rows=basketRows();
            if(!rows.length||rows.some(x=>!x.v||x.qty>Math.min(x.v.stock,30)))throw Error("현재 재고를 먼저 확인하세요.");
            const items=rows.map(x=>({variant_id:x.v.id,quantity:x.qty,unit_price:x.p.price}));
            const keyMaterial=new TextEncoder().encode(JSON.stringify([data.member.id,values,items]));
            const signature=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",keyMaterial)),
                byte=>byte.toString(16).padStart(2,"0")).join("");
            const id=pending?.signature===signature?pending.id:crypto.randomUUID();
            pending={id,signature};writeStorage(key+":order",pending);
            await request("/orders","POST",{...values,request_id:id,items});
            quantityMap={};saveCart();
            notice("주문 요청을 접수했습니다.");location.hash="#account";return;
        }
        await render({refresh:true});
    }catch(error){notice(error.message,true);el.disabled=false;}
});
render();
