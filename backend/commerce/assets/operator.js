import {home, byId, esc, won, date, orderLabels, productLabels, memberLabels, request, photo, notice} from "./common.js";

const content=byId("content");
let data, search="", filter="", editing=null;
const heading=(title,text="",action="")=>'<div class="page-title"><div class="line"><h1>'+esc(title)+'</h1>'+action+
    '</div>'+(text?'<p class="muted">'+esc(text)+'</p>':'')+'</div>';
const cell=value=>'<td>'+value+'</td>';
const key=(value)=>String(value??"").toLowerCase();
const matches=(...values)=>values.map(key).join(" ").includes(key(search));
const pill=value=>'<span class="pill">'+esc(value)+'</span>';
const table=(head,rows)=>rows.length?'<div class="table-frame"><table><thead><tr>'+
    head.map(x=>'<th scope="col">'+esc(x)+'</th>').join("")+'</tr></thead><tbody>'+
    rows.map(r=>'<tr>'+r.map(cell).join("")+'</tr>').join("")+'</tbody></table></div>':
    '<div class="empty">표시할 항목이 없습니다.</div>';
const nextOrder={received:["confirmed","cancelled"],confirmed:["shipped","cancelled"],shipped:["delivered"],delivered:[],cancelled:[]};

function route() {
    const [name,id]=location.hash.slice(1).split(":");
    return [name||"summary",id];
}
function filters(labels,placeholder) {
    return '<div class="filters"><input id="find" type="search" aria-label="목록 검색" placeholder="'+esc(placeholder)+'" value="'+esc(search)+'">'+
        '<select id="state-filter" aria-label="상태 필터"><option value="">전체 상태</option>'+
        Object.entries(labels).map(([state,label])=>'<option value="'+state+'" '+(state===filter?'selected':'')+'>'+esc(label)+'</option>').join("")+
        '</select></div>';
}
function summary() {
    const live=data.products.filter(p=>p.state==="active").length;
    const active=data.members.filter(p=>p.state==="active").length;
    return heading(data.shop.name,"상품을 등록하고 고객 주문을 처리하세요.",
            '<a class="button primary" href="#edit">상품 등록</a>')+
        '<div class="tiles">'+[["판매 중인 상품",live+"개"],["정상 회원",active+"명"],["처리할 주문",data.totals.waiting+"건"]].map(([label,amount])=>
        '<section class="block"><small>'+label+'</small><strong>'+esc(amount)+'</strong></section>').join("")+'</div>'+
        '<section class="block"><div class="line"><h2>최근 주문</h2><a href="#orders">전체 주문 →</a></div>'+
        '<p class="muted">취소 제외 요청 금액 '+won(data.totals.order_value)+' · 결제 매출과 별도로 집계됩니다.</p>'+
        table(["접수 시간","회원","금액","상태"],data.orders.slice(0,5).map(o=>[esc(date(o.created_at)),esc(o.member_name),won(o.total),pill(orderLabels[o.state])]))+
        '</section>';
}
function productRows() {
    return table(["상품","분류","판매가","재고","상태","관리"],data.products.filter(p=>
        (!filter||p.state===filter)&&matches(p.name,p.category,...p.variants.map(v=>v.color))).map(p=>[
        '<b>'+esc(p.name)+'</b><span class="meta">'+p.variants.length+'개 옵션 · 사진 '+(p.images.length+(p.seed_image&&!p.images.length?1:0))+'장</span>',
        esc(p.category),won(p.price),String(p.variants.reduce((sum,v)=>sum+v.stock,0)),pill(productLabels[p.state]),
        '<div class="row-actions"><a class="button" href="#edit:'+p.id+'">'+(p.state==="archived"?"보기 · 복구":"수정")+'</a>'+
        (p.state!=="archived"?'<button class="danger" data-product-delete="'+p.id+'">삭제</button>':'')+'</div>'
    ]));
}
function memberRows() {
    return table(["회원","이메일","가입일","상태","관리"],data.members.filter(m=>
        (!filter||m.state===filter)&&matches(m.name,m.email)).map(m=>[
        esc(m.name),esc(m.email||"삭제됨"),esc(date(m.created_at)),pill(memberLabels[m.state]),
        m.state==="deleted"?'':('<div class="row-actions"><button data-member="'+m.id+'" data-state="'+
        (m.state==="active"?"suspended":"active")+'">'+(m.state==="active"?"중지":"활성화")+'</button>'+
        '<button class="danger" data-member="'+m.id+'" data-state="deleted">삭제</button></div>')
    ]));
}
function orderRows() {
    return table(["주문 · 상품","배송지","요청 금액","상태","처리"],data.orders.filter(o=>
        (!filter||o.state===filter)&&matches(o.id,o.member_name,o.recipient,...o.items.map(i=>i.product_name))).map(o=>[
        '<b>'+esc(o.member_name)+' · '+esc(date(o.created_at))+'</b><span class="meta">#'+esc(o.id.slice(0,8))+'</span>'+
        o.items.map(i=>'<p>'+esc(i.product_name+' · '+i.color+' '+i.size)+' × '+i.quantity+'</p>').join(""),
        o.recipient?esc(o.recipient)+'<span class="meta">'+esc(o.phone)+'</span><span class="meta">'+esc(o.address)+'</span>':"—",
        won(o.total),pill(orderLabels[o.state])+(o.tracking?'<span class="meta">'+esc(o.tracking)+'</span>':''),
        '<div class="row-actions">'+nextOrder[o.state].map(s=>'<button data-order="'+o.id+'" data-state="'+s+'">'+
            esc({confirmed:"확정",shipped:"발송",delivered:"배송 완료",cancelled:"취소"}[s])+'</button>').join("")+'</div>'
    ]));
}
function variantRow(v={color:"",size:"",stock:0}) {
    return '<div class="variant-row"><label>색상<input data-color value="'+esc(v.color)+'" maxlength="22" required></label>'+
        '<label>사이즈<input data-size value="'+esc(v.size)+'" maxlength="15" required></label>'+
        '<label>재고<input data-stock type="number" min="0" max="99999" value="'+v.stock+'" required></label>'+
        '<button type="button" class="text-button" data-remove-variant>삭제</button></div>';
}
function productForm(id) {
    const p=id?data.products.find(x=>x.id===id):null;
    if(id&&!p)return heading("상품을 찾지 못했습니다.");
    editing=p;
    const status=p?.state||"active";
    return heading(p?"상품 수정":"상품 등록","색상과 사이즈 조합마다 판매 가능한 재고를 입력하세요.",
        '<a class="button" href="#products">상품 목록</a>')+
        '<div class="grid-pair"><section class="block"><form id="product-form" class="stack"><label>상품명<input name="name" value="'+esc(p?.name)+'" required maxlength="70"></label>'+
        '<div class="grid-two"><label>분류<select name="category">'+data.categories.map(cat=>'<option '+(p?.category===cat?"selected":"")+'>'+esc(cat)+'</option>').join("")+
        '</select></label><label>판매가 (원)<input name="price" value="'+(p?.price??"")+'" type="number" min="0" max="100000000" required></label></div>'+
        '<label>공개 상태<select name="state">'+Object.entries(productLabels).map(([k,label])=>'<option value="'+k+'" '+(k===status?"selected":"")+'>'+esc(label)+'</option>').join("")+
        '</select></label><label>상세 설명<textarea name="description" maxlength="1800">'+esc(p?.description)+'</textarea></label>'+
        '<h2>색상 · 사이즈 · 재고</h2><div class="stack" id="variants">'+(p?.variants.length?p.variants:[undefined]).map(variantRow).join("")+
        '</div><button type="button" id="add-variant">옵션 추가</button><button class="primary" type="submit">상품 저장</button></form></section>'+
        '<section class="block"><h2>상품 사진</h2>'+
        (p?'<div class="photo-manager">'+p.images.map((img,i)=>'<figure>'+photo(p,i)+
            '<button data-remove-photo="'+img+'">사진 삭제</button></figure>').join("")+'</div>'+
            '<form id="photo-form" class="stack"><label>사진 선택<input name="photo" type="file" accept="image/png,image/jpeg,image/webp" required></label>'+
            '<small>첫 사진이 상품 대표 이미지로 표시됩니다. 사진은 장당 5MB, 상품당 5장까지 등록할 수 있습니다.</small>'+
            '<button type="submit">사진 등록</button></form>':'<p class="muted">상품 기본 정보를 먼저 저장한 뒤 사진을 올리세요.</p>')+
        '</section></div>';
}
function settings() {
    return heading("상점 정보")+
        '<section class="block"><form class="stack" id="settings"><label>상호<input name="name" value="'+esc(data.shop.name)+'" maxlength="70" required></label>'+
        '<label>첫 화면 제목<input name="headline" value="'+esc(data.shop.headline)+'" maxlength="120" required></label>'+
        '<label>소개<textarea name="introduction" maxlength="500">'+esc(data.shop.introduction)+'</textarea></label>'+
        '<label class="check"><input name="showcase" type="checkbox" '+(data.shop.showcase?"checked":"")+'>예시 캠페인 사진 표시</label>'+
        '<button class="primary" type="submit">상점 정보 저장</button></form></section>';
}
function updateRows() {
    const view=byId("table-content");
    if(!view)return;
    const [section]=route();
    view.innerHTML=({products:productRows,members:memberRows,orders:orderRows}[section])();
}
function render() {
    const [section,id]=route();
    for(const el of document.querySelectorAll(".sidebar a")) {
        if(el.hash==="#"+(section==="edit"?"products":section))el.setAttribute("aria-current","page");
        else el.removeAttribute("aria-current");
    }
    const pages={
        summary,settings,edit:()=>productForm(id),
        products:()=>heading("상품 · 재고","색상과 사이즈별 수량, 판매가, 대표 사진을 관리합니다.",
            '<a class="button primary" href="#edit">상품 등록</a>')+
            '<details class="block"><summary>상품 CSV 일괄 등록</summary><form id="bulk-form" class="stack">'+
            '<p>템플릿은 같은 상품의 색상과 사이즈를 한 줄씩 기록하는 형식입니다. 등록한 상품은 비공개로 저장됩니다.</p>'+
            '<a href="'+home+'/api/admin/product-template">상품 CSV 템플릿 내려받기</a>'+
            '<label>상품 파일<input name="file" type="file" accept=".csv,text/csv" required></label>'+
            '<button type="submit">상품 일괄 등록</button></form></details>'+
            filters(productLabels,"상품명 또는 색상 검색")+'<div id="table-content">'+productRows()+'</div>',
        members:()=>heading("회원","가입 회원을 검색하고 이용을 중지하거나 탈퇴 처리할 수 있습니다.")+
            filters(memberLabels,"이름 또는 이메일 검색")+'<div id="table-content">'+memberRows()+'</div>',
        orders:()=>heading("주문","최근 100건의 접수, 확정, 발송, 완료 또는 취소를 관리합니다.")+
            filters(orderLabels,"주문번호, 회원 이름 또는 상품 검색")+'<div id="table-content">'+orderRows()+'</div>'
    };
    content.innerHTML=(pages[section]||summary)();
    content.setAttribute("aria-busy","false");
}
async function refresh() {
    try {data=await request("/admin");render();}
    catch(error) {
        if(!data)content.innerHTML='<div class="empty">'+esc(error.message)+'</div>';
        notice(error.message,true);
        content.setAttribute("aria-busy","false");
    }
}
byId("customer-link").href=home;
window.addEventListener("hashchange",()=>{search="";filter="";refresh();scrollTo(0,0);});

content.addEventListener("input",event=>{
    if(event.target.id==="find"){search=event.target.value;updateRows();}
});
content.addEventListener("change",event=>{
    if(event.target.id==="state-filter"){filter=event.target.value;updateRows();}
});
content.addEventListener("click",async event=>{
    const el=event.target.closest("button");
    if(!el)return;
    if(el.id==="add-variant"){
        if(byId("variants").children.length>=40){notice("상품 옵션은 40개까지 추가할 수 있습니다.",true);return;}
        byId("variants").insertAdjacentHTML("beforeend",variantRow());return;
    }
    if(el.hasAttribute("data-remove-variant")){
        if(byId("variants").children.length===1){notice("옵션을 하나 이상 남겨야 합니다.",true);return;}
        el.closest(".variant-row").remove();return;
    }
    let message,path,method="PUT",body;
    if(el.dataset.productDelete) {
        if(!confirm("이 상품을 판매 목록에서 삭제할까요? 이미 접수한 주문 내역은 보존됩니다."))return;
        path="/admin/products/"+el.dataset.productDelete;method="DELETE";message="상품을 삭제했습니다.";
    } else if(el.dataset.removePhoto) {
        if(!confirm("선택한 상품 사진을 삭제할까요?"))return;
        path="/admin/products/"+editing.id+"/photos/"+el.dataset.removePhoto;method="DELETE";message="사진을 삭제했습니다.";
    } else if(el.dataset.member) {
        if(el.dataset.state==="deleted"&&!confirm("탈퇴 처리하면 계정 정보와 완료된 주문의 배송 정보가 삭제됩니다. 진행할까요?"))return;
        path="/admin/members/"+el.dataset.member;body={state:el.dataset.state};message="회원 상태를 저장했습니다.";
    } else if(el.dataset.order) {
        let tracking="";
        if(el.dataset.state==="shipped"){
            tracking=(prompt("배송사와 운송장 번호 또는 발송 기록을 입력하세요.")||"").trim();
            if(!tracking)return;
        }
        if(el.dataset.state==="cancelled"&&!confirm("주문을 취소하고 재고를 복구할까요?"))return;
        path="/admin/orders/"+el.dataset.order;body={state:el.dataset.state,tracking};message="주문 상태를 저장했습니다.";
    } else return;
    el.disabled=true;
    try{await request(path,method,body);notice(message);await refresh();}
    catch(error){notice(error.message,true);el.disabled=false;}
});
content.addEventListener("submit",async event=>{
    event.preventDefault();
    const form=event.target, el=event.submitter || form.querySelector('button[type="submit"]');
    if(!el)return;
    el.disabled=true;
    try {
        const values=Object.fromEntries(new FormData(form));
        if(form.id==="settings") {
            await request("/admin/settings","PUT",{...values,showcase:values.showcase==="on"});notice("상점 정보를 저장했습니다.");
        } else if(form.id==="bulk-form") {
            if(!(values.file instanceof File)||!values.file.size)throw Error("CSV 파일을 선택하세요.");
            const result=await request("/admin/product-import","POST",values.file);
            notice(result.products+"개 상품 · "+result.variants+"개 옵션을 비공개로 등록했습니다.");
        } else if(form.id==="photo-form") {
            if(!(values.photo instanceof File)||!values.photo.size)throw Error("사진을 선택하세요.");
            if(values.photo.size>5*1024*1024)throw Error("사진 파일은 5MB 이하여야 합니다.");
            await request("/admin/products/"+editing.id+"/photos","POST",values.photo);
            notice("상품 사진을 등록했습니다.");
        } else if(form.id==="product-form") {
            const id=editing?.id;
            const variants=[...byId("variants").children].map(row=>({
                color:row.querySelector("[data-color]").value.trim(),
                size:row.querySelector("[data-size]").value.trim(),
                stock:Number(row.querySelector("[data-stock]").value)
            }));
            const result=await request("/admin/products"+(id?"/"+id:""),id?"PUT":"POST",{
                ...values,price:Number(values.price),variants,revision:editing?.revision??null
            });
            notice("상품과 재고를 저장했습니다.");
            if(!id){location.hash="#edit:"+result.id;return;}
        }
        await refresh();
    }catch(error){notice(error.message,true);el.disabled=false;}
});
refresh();
