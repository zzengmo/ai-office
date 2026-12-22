"""Project-scoped apparel inventory and order operations."""

from datetime import datetime, timezone
import json
from uuid import uuid4

from fastapi import HTTPException

from backend.shared.topics import apparel, game_request


CATEGORIES = ("상의", "아우터", "하의", "원피스·스커트", "니트", "잡화")
ORDER_NEXT = {
    "received": {"confirmed", "cancelled"},
    "confirmed": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}
SAMPLE = (
    ("소프트 린넨 셔츠", "상의", "아이보리", "shirt", (8, 9, 0)),
    ("라이트 워크 재킷", "아우터", "올리브 차콜", "jacket", (0, 6, 4)),
    ("스트레이트 트윌 팬츠", "하의", "샌드", "pants", (5, 8, 7)),
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def uid():
    return uuid4().hex


def actual_category(name):
    if any(word in name for word in ("팬츠", "바지", "데님")):
        return "하의"
    if any(word in name for word in ("원피스", "스커트")):
        return "원피스·스커트"
    if any(word in name for word in ("재킷", "자켓", "코트", "점퍼")):
        return "아우터"
    if "니트" in name or "가디건" in name:
        return "니트"
    return "상의"


def is_apparel(topic):
    return apparel(topic) and not game_request(topic)


def ensure(db, sid, storefront=None, draft=False, preserve_catalog=False):
    """Seed each shop once. Later report reruns leave inventory and orders intact."""
    shop = db.execute("SELECT * FROM shops WHERE id=?", (sid,)).fetchone()
    if shop:
        return dict(shop)
    project = db.execute("SELECT status,selected_idea,prompt FROM projects WHERE project_id=?", (sid,)).fetchone()
    if not project:
        raise HTTPException(404, "쇼핑몰을 찾지 못했습니다.")
    if project["status"] != "completed" and not draft:
        raise HTTPException(409, "사업계획서가 저장되면 쇼핑몰을 열 수 있습니다.")
    topic = project["selected_idea"] or project["prompt"]
    if storefront is None:
        row = db.execute("SELECT payload FROM office_notes WHERE project_id=? AND kind='development'", (sid,)).fetchone()
        storefront = json.loads(row[0]) if row else {}
    if storefront.get("kind") != "apparel" and not is_apparel(topic):
        raise HTTPException(404, "의류 창업 프로젝트에서 쇼핑몰을 열 수 있습니다.")
    name = storefront.get("brand") if storefront.get("kind") == "apparel" else None
    name = name or "NOL STUDIO"
    edited = storefront.get("request") == "상품 구성 변경"
    specific = any(word in topic for word in ("후드", "티셔츠", "데님", "원피스", "니트", "맨투맨", "청바지", "셔츠"))
    use_samples = not (edited or specific or (preserve_catalog and storefront.get("products")))
    db.execute("INSERT INTO shops(id,name,headline,introduction,showcase) VALUES(?,?,?,?,?)",
               (sid, name, "매일 입는 옷, 오래 남는 취향.",
                "담백한 색과 편안한 실루엣으로 완성한 첫 컬렉션입니다.", int(use_samples)))
    if use_samples:
        approved_price = storefront.get("price")
        prices = (62000, 110000, 79000)
        for i,(label, category, color, image, stock) in enumerate(SAMPLE):
            price = prices[i] if not approved_price else max(1000, round(approved_price*(1,1.55,1.21)[i]/1000)*1000)
            seed_product(db,sid,label,category,color,price,stock,image)
    else:
        from backend.development.sourcing import collection
        for product in storefront.get("products") or collection(topic, storefront.get("price")):
            seed_product(db,sid,product["name"],actual_category(product["name"]),product["color"],
                         product["price"],product["stock"])
    return dict(db.execute("SELECT * FROM shops WHERE id=?", (sid,)).fetchone())


def seed_product(db,sid,name,category,color,price,stock,image=None):
    pid = uid()
    db.execute("""INSERT INTO shop_products(id,shop_id,name,category,price,description,state,seed_image,created_at)
                  VALUES(?,?,?,?,?,?,'active',?,?)""",
               (pid,sid,name,category,price,"초기 상품 데이터입니다. 운영 화면에서 상세 설명과 재고를 수정할 수 있습니다.",image,now()))
    for size, quantity in zip(("S","M","L"),stock):
        db.execute("INSERT INTO shop_variants VALUES(?,?,?,?,?,1)", (uid(),pid,color,size,quantity))


def products(db,sid,operator=False):
    rows = db.execute("""SELECT * FROM shop_products WHERE shop_id=? AND (? OR state='active')
                         ORDER BY created_at DESC, rowid DESC""", (sid,operator)).fetchall()
    variants = {}
    for row in db.execute("""SELECT v.id,v.product_id,v.color,v.size,v.stock FROM shop_variants v
                             JOIN shop_products p ON p.id=v.product_id
                             WHERE p.shop_id=? AND v.enabled=1 ORDER BY v.rowid""",(sid,)):
        variant = dict(row)
        pid = variant.pop("product_id")
        variants.setdefault(pid,[]).append(variant)
    images = {}
    for row in db.execute("""SELECT i.id,i.product_id FROM shop_images i JOIN shop_products p ON p.id=i.product_id
                             WHERE p.shop_id=? ORDER BY i.created_at,i.rowid""",(sid,)):
        images.setdefault(row["product_id"],[]).append(row["id"])
    result = []
    for row in rows:
        item = {key:row[key] for key in ("id","name","category","price","description","state","revision","seed_image","created_at")}
        item.update(variants=variants.get(row["id"],[]),images=images.get(row["id"],[]))
        result.append(item)
    return result


def product_row(db,sid,pid):
    found = db.execute("SELECT * FROM shop_products WHERE shop_id=? AND id=?", (sid,pid)).fetchone()
    if not found:
        raise HTTPException(404, "상품을 찾지 못했습니다.")
    return found


def save_product(db,sid,data,pid=None):
    if pid:
        previous=product_row(db,sid,pid)
        if data.revision!=previous["revision"]:
            raise HTTPException(409, "재고나 상품이 변경됐습니다. 목록을 새로고침하세요.")
        db.execute("""UPDATE shop_products SET name=?,category=?,price=?,description=?,state=?,revision=revision+1,
                      seed_image=CASE WHEN name=? THEN seed_image ELSE NULL END WHERE id=?""",
                   (data.name,data.category,data.price,data.description,data.state,data.name,pid))
        db.execute("UPDATE shop_variants SET enabled=0 WHERE product_id=?", (pid,))
    else:
        pid=uid()
        db.execute("""INSERT INTO shop_products(id,shop_id,name,category,price,description,state,created_at)
                      VALUES(?,?,?,?,?,?,?,?)""",
                   (pid,sid,data.name,data.category,data.price,data.description,data.state,now()))
    for row in data.variants:
        db.execute("""INSERT INTO shop_variants(id,product_id,color,size,stock,enabled)
                      VALUES(?,?,?,?,?,1) ON CONFLICT(product_id,color,size)
                      DO UPDATE SET stock=excluded.stock,enabled=1""", (uid(),pid,row.color,row.size,row.stock))
    return pid


def orders(db,sid,member_id=None):
    return [order(db,sid,row["id"],member_id) for row in db.execute(
        """SELECT id FROM shop_orders WHERE shop_id=? AND (? IS NULL OR member_id=?)
           ORDER BY created_at DESC,rowid DESC LIMIT 100""",(sid,member_id,member_id))]


def order(db,sid,oid,member_id=None):
    row=db.execute("""SELECT o.*,m.name AS member_name FROM shop_orders o JOIN shop_members m ON m.id=o.member_id
                      WHERE o.shop_id=? AND o.id=? AND (? IS NULL OR o.member_id=?)""",
                   (sid,oid,member_id,member_id)).fetchone()
    if not row:
        raise HTTPException(404,"주문을 찾지 못했습니다.")
    result=dict(row)
    result.pop("request_id")
    result.pop("shop_id")
    result["items"]=[dict(v) for v in db.execute("SELECT * FROM shop_order_items WHERE order_id=? ORDER BY rowid",(oid,))]
    return result


def submit_order(db,sid,mid,data):
    prior=db.execute("SELECT id FROM shop_orders WHERE shop_id=? AND member_id=? AND request_id=?",
                     (sid,mid,data.request_id)).fetchone()
    if prior:
        return order(db,sid,prior[0],mid)
    total=0
    lines=[]
    touched=set()
    for item in data.items:
        row=db.execute("""SELECT v.*,p.name,p.price,p.state FROM shop_variants v
                          JOIN shop_products p ON p.id=v.product_id WHERE p.shop_id=? AND v.id=?""",
                       (sid,item.variant_id)).fetchone()
        if not row or not row["enabled"] or row["state"]!="active":
            raise HTTPException(409,"판매 중인 상품 옵션을 다시 선택하세요.")
        if row["price"]!=item.unit_price:
            raise HTTPException(409,"상품 가격이 변경됐습니다. 장바구니를 다시 확인하세요.")
        changed=db.execute("UPDATE shop_variants SET stock=stock-? WHERE id=? AND stock>=?",
                           (item.quantity,row["id"],item.quantity)).rowcount
        if not changed:
            raise HTTPException(409,f"{row['name']} {row['size']} 재고가 부족합니다.")
        lines.append((row["id"],row["name"],row["color"],row["size"],row["price"],item.quantity))
        total+=row["price"]*item.quantity
        touched.add(row["product_id"])
    for pid in touched:
        db.execute("UPDATE shop_products SET revision=revision+1 WHERE id=?",(pid,))
    oid=uid()
    db.execute("""INSERT INTO shop_orders(id,shop_id,member_id,request_id,total,state,recipient,phone,address,created_at)
                  VALUES(?,?,?,?,?,'received',?,?,?,?)""",
               (oid,sid,mid,data.request_id,total,data.recipient,data.phone,data.address,now()))
    db.executemany("INSERT INTO shop_order_items VALUES(?,?,?,?,?,?,?)",((oid,*line) for line in lines))
    return order(db,sid,oid,mid)


def change_order(db,sid,oid,target,tracking="",member_id=None):
    old=order(db,sid,oid,member_id)
    if target==old["state"]:
        return old
    if (target not in ORDER_NEXT[old["state"]]
            or member_id and not (old["state"]=="received" and target=="cancelled")):
        raise HTTPException(409,"현재 주문 상태에서는 변경할 수 없습니다.")
    if target=="shipped" and not tracking:
        raise HTTPException(422,"배송 처리 전에 운송장 또는 발송 기록을 입력하세요.")
    if target=="cancelled":
        for line in old["items"]:
            db.execute("UPDATE shop_variants SET stock=stock+? WHERE id=?", (line["quantity"],line["variant_id"]))
            db.execute("""UPDATE shop_products SET revision=revision+1
                          WHERE id=(SELECT product_id FROM shop_variants WHERE id=?)""",(line["variant_id"],))
    db.execute("UPDATE shop_orders SET state=?,tracking=? WHERE id=?", (target,tracking or old["tracking"],oid))
    return order(db,sid,oid,member_id)
