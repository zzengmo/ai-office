"""Customer storefront and local shop operator routes."""

from hashlib import scrypt, sha256
from hmac import compare_digest
import csv
import io
from pathlib import Path
import re
from secrets import token_bytes, token_urlsafe
import sqlite3
from threading import Lock
from time import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import Field, ValidationError, field_validator, model_validator
from starlette.concurrency import run_in_threadpool

from backend.shared.contracts import StrictModel
from . import store


DIR = Path(__file__).resolve().parent
API = "/projects/{shop_id}/shop/api"
LOOPBACK = {"localhost", "127.0.0.1", "::1", "testserver"}
SESSION = "office_shop"
SESSION_TTL = 43200
IMAGE_LIMIT = 5 * 1024 * 1024
CSV_COLUMNS = ("상품명","분류","판매가","설명","색상","사이즈","재고")
ASSETS = {"store.css", "storefront.js", "operator.js", "common.js",
          "campaign.webp", "shirt.webp", "jacket.webp", "pants.webp"}
PAGE_HEADERS = {
    "Cache-Control":"no-store",
    "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; "
                              "img-src 'self' blob:; connect-src 'self'; form-action 'none'; "
                              "base-uri 'none'; frame-ancestors 'none'",
    "Referrer-Policy":"same-origin",
    "X-Content-Type-Options":"nosniff",
}


class Named(StrictModel):
    name: str = Field(min_length=1,max_length=70)

    @field_validator("name", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value,str) else value


class Identity(StrictModel):
    email: str = Field(min_length=5,max_length=180,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=10,max_length=128)

    @field_validator("email",mode="before")
    @classmethod
    def email_key(cls,value):
        return value.strip().casefold() if isinstance(value,str) else value


class Signup(Named,Identity):
    pass


class ShopSettings(Named):
    headline: str = Field(min_length=1,max_length=120)
    introduction: str = Field(max_length=500)
    showcase: bool = False


class SizeStock(StrictModel):
    color: str = Field(min_length=1,max_length=22)
    size: str = Field(min_length=1,max_length=15)
    stock: int = Field(ge=0,le=99999,strict=True)

    @field_validator("color","size",mode="before")
    @classmethod
    def trim(cls,value):
        return value.strip() if isinstance(value,str) else value


class Product(Named):
    category: Literal["상의","아우터","하의","원피스·스커트","니트","잡화"]
    price: int = Field(ge=0,le=100000000,strict=True)
    description: str = Field(max_length=1800)
    state: Literal["active","hidden","archived"] = "active"
    revision: int | None = Field(default=None,ge=1,strict=True)
    variants: list[SizeStock] = Field(min_length=1,max_length=40)

    @model_validator(mode="after")
    def unique_variants(self):
        if len({(v.color,v.size) for v in self.variants})!=len(self.variants):
            raise ValueError("색상과 사이즈 조합은 한 번만 등록할 수 있습니다.")
        return self


class OrderLine(StrictModel):
    variant_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    quantity: int = Field(ge=1,le=30,strict=True)
    unit_price: int = Field(ge=0,le=100000000,strict=True)


class NewOrder(StrictModel):
    request_id: str = Field(pattern=r"^[0-9a-f-]{32,36}$")
    recipient: str = Field(min_length=1,max_length=80)
    phone: str = Field(pattern=r"^[0-9+()-][0-9 +()-]{6,22}$")
    address: str = Field(min_length=6,max_length=240)
    items: list[OrderLine] = Field(min_length=1,max_length=40)

    @field_validator("recipient","phone","address",mode="before")
    @classmethod
    def trim(cls,value):
        return value.strip() if isinstance(value,str) else value

    @model_validator(mode="after")
    def unique_lines(self):
        if len({v.variant_id for v in self.items}) != len(self.items):
            raise ValueError("같은 상품 옵션은 수량을 합쳐서 접수하세요.")
        return self


class OrderUpdate(StrictModel):
    state: Literal["confirmed","shipped","delivered","cancelled"]
    tracking: str = Field(default="",max_length=100)


class MemberUpdate(StrictModel):
    state: Literal["active","suspended","deleted"]


def local(request):
    return (request.url.hostname in LOOPBACK and request.client is not None
            and request.client.host in {"127.0.0.1","::1","testclient"})


def operator(request):
    if not local(request):
        raise HTTPException(403,"운영 화면은 AI OFFICE를 실행한 PC에서 열 수 있습니다.")


def mutate(request):
    origin=request.headers.get("origin")
    same_origin=f"{request.url.scheme}://{request.url.netloc}"
    if (request.headers.get("x-office-shop")!="store"
            or request.headers.get("sec-fetch-site","same-origin")!="same-origin"
            or origin and origin!=same_origin):
        raise HTTPException(403,"쇼핑몰 화면에서 직접 요청하세요.")
    if request.url.scheme!="https" and not local(request):
        raise HTTPException(403,"외부 회원과 주문 요청에는 HTTPS가 필요합니다.")


def password_digest(password,salt):
    return scrypt(password.encode("utf8"),salt=salt,n=2**15,r=8,p=3,maxmem=64*1024*1024,dklen=32)


def cookie_digest(token):
    return sha256(token.encode("ascii")).hexdigest()


def token_cookie(request):
    value=request.cookies.get(SESSION,"")
    return cookie_digest(value) if re.fullmatch(r"[A-Za-z0-9_-]{43}",value) else ""


def session_path(request,shop_id):
    prefix=request.scope.get("root_path","").rstrip("/")
    return f"{prefix}/projects/{shop_id}/shop"


def member(db,shop_id,request,optional=False):
    found=db.execute("""SELECT m.id,m.email,m.name,m.state FROM shop_sessions s
                        JOIN shop_members m ON m.id=s.member_id
                        WHERE s.token_hash=? AND s.expires>? AND m.shop_id=? AND m.state='active'""",
                     (token_cookie(request),int(time()),shop_id)).fetchone()
    if found:
        return dict(found)
    if not optional:
        raise HTTPException(401,"로그인 후 이용하세요.")
    return None


def new_session(db,request,response,shop_id,mid):
    token=token_urlsafe(32)
    clock=int(time())
    db.execute("DELETE FROM shop_sessions WHERE expires<=? OR token_hash=?", (clock,token_cookie(request)))
    db.execute("INSERT INTO shop_sessions VALUES(?,?,?)",(cookie_digest(token),mid,clock+SESSION_TTL))
    response.set_cookie(SESSION,token,max_age=SESSION_TTL,httponly=True,secure=request.url.scheme=="https",
                        samesite="strict",path=session_path(request,shop_id))
    response.headers["Cache-Control"]="no-store"


def encode_image(body):
    try:
        with Image.open(io.BytesIO(body),formats=("PNG","JPEG","WEBP")) as image:
            if image.width*image.height > 16_000_000:
                raise ValueError("사진은 1,600만 화소 이하를 사용하세요.")
            upright=ImageOps.exif_transpose(image)
            upright.thumbnail((1440,1440))
            dest=io.BytesIO()
            upright.convert("RGB").save(dest,"WEBP",quality=85)
            return dest.getvalue()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as error:
        raise ValueError("PNG, JPEG 또는 WebP 사진을 선택하세요.") from error


def parse_products(body):
    try:
        text=body.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text=body.decode("cp949")
        except UnicodeDecodeError as error:
            raise ValueError("UTF-8 또는 한국어 Excel CSV로 저장하세요.") from error
    groups={}
    try:
        reader=csv.DictReader(io.StringIO(text),strict=True)
        if not reader.fieldnames or len(reader.fieldnames)!=len(CSV_COLUMNS) or set(reader.fieldnames)!=set(CSV_COLUMNS):
            raise ValueError("템플릿과 같은 7개 열을 사용하세요.")
        for number,row in enumerate(reader,2):
            if number>721 or None in row or any(v is None for v in row.values()):
                raise ValueError(f"{number}행의 열 개수나 최대 720개 옵션 제한을 확인하세요.")
            try:
                name,category,price,desc,color,size,stock=(row[key].strip() for key in CSV_COLUMNS)
                entry=groups.setdefault((category,name),dict(name=name,category=category,
                    price=int(price.replace(",","")),description=desc,state="hidden",variants=[]))
                if entry["price"] != int(price.replace(",","")) or entry["description"] != desc:
                    raise ValueError("같은 상품은 판매가와 설명을 같게 입력하세요.")
                entry["variants"].append(dict(color=color,size=size,stock=int(stock)))
            except ValueError as error:
                raise ValueError(f"{number}행의 판매가·재고·상품 정보를 확인하세요.") from error
        if not 1<=len(groups)<=60:
            raise ValueError("한 번에 1~60개 상품을 등록할 수 있습니다.")
        return [Product.model_validate(entry) for entry in groups.values()]
    except (csv.Error,ValidationError) as error:
        raise ValueError("상품 분류, 텍스트 길이, 옵션 중복 또는 금액 범위를 확인하세요.") from error


async def read_limited(request,limit,message):
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>limit:
            raise HTTPException(413,message)
        data.extend(chunk)
    return data


def install(app,database):
    router=APIRouter()
    attempts={}
    guard=Lock()

    def check_rate(request,shop_id,action,maximum):
        clock=int(time())
        key=(request.client.host if request.client else "",shop_id,action)
        with guard:
            if len(attempts)>1000:
                expired=[k for k,(end,_) in attempts.items() if end<=clock]
                for k in expired:
                    del attempts[k]
                if len(attempts)>2000:
                    raise HTTPException(429,"잠시 뒤 다시 시도하세요.")
            end,count=attempts.get(key,(clock+600,0))
            if end<=clock:
                end,count=clock+600,0
            if count>=maximum:
                raise HTTPException(429,"요청이 많습니다. 잠시 뒤 다시 시도하세요.")
            attempts[key]=(end,count+1)

    def provision(shop_id):
        with database.connection() as db:
            existing=db.execute("SELECT * FROM shops WHERE id=?", (shop_id,)).fetchone()
            if existing:
                return dict(existing)
        with database.transaction() as db:
            return store.ensure(db,shop_id)

    @router.get("/shop-assets/{name}")
    def asset(name:str):
        if name not in ASSETS or not (DIR/"assets"/name).is_file():
            raise HTTPException(404,"파일을 찾지 못했습니다.")
        return FileResponse(DIR/"assets"/name,headers={"X-Content-Type-Options":"nosniff"})

    @router.get("/projects/{shop_id}/shop")
    def storefront(shop_id:str):
        provision(shop_id)
        return FileResponse(DIR/"storefront.html",headers=PAGE_HEADERS)

    @router.get("/projects/{shop_id}/shop/manage")
    def manage(shop_id:str,request:Request):
        operator(request)
        provision(shop_id)
        return FileResponse(DIR/"manage.html",headers=PAGE_HEADERS)

    @router.get(API+"/catalog")
    def catalog(shop_id:str,request:Request,response:Response):
        shop=provision(shop_id)
        response.headers["Cache-Control"]="no-store"
        with database.connection() as db:
            return dict(shop=shop,categories=store.CATEGORIES,products=store.products(db,shop_id),
                        member=member(db,shop_id,request,optional=True))

    @router.get(API+"/photo/{image_id}")
    def photo(shop_id:str,image_id:str,request:Request):
        with database.connection() as db:
            image=db.execute("""SELECT i.image,p.state FROM shop_images i JOIN shop_products p ON p.id=i.product_id
                                WHERE p.shop_id=? AND i.id=?""",(shop_id,image_id)).fetchone()
        if not image or image["state"]!="active" and not local(request):
            raise HTTPException(404,"상품 사진을 찾지 못했습니다.")
        return Response(image["image"],media_type="image/webp",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

    @router.post(API+"/signup",status_code=201)
    def signup(shop_id:str,data:Signup,request:Request,response:Response):
        mutate(request)
        provision(shop_id)
        check_rate(request,shop_id,"signup",12)
        salt=token_bytes(16)
        digest=password_digest(data.password,salt)
        mid=store.uid()
        try:
            with database.transaction() as db:
                db.execute("""INSERT INTO shop_members(id,shop_id,email,name,salt,password_hash,state,created_at)
                              VALUES(?,?,?,?,?,?,'active',?)""",(mid,shop_id,data.email,data.name,salt,digest,store.now()))
                new_session(db,request,response,shop_id,mid)
        except sqlite3.IntegrityError as error:
            raise HTTPException(409,"이미 가입된 이메일입니다. 로그인해 주세요.") from error
        return dict(id=mid,email=data.email,name=data.name)

    @router.post(API+"/login")
    def login(shop_id:str,data:Identity,request:Request,response:Response):
        mutate(request)
        provision(shop_id)
        check_rate(request,shop_id,"login",12)
        with database.connection() as db:
            row=db.execute("SELECT * FROM shop_members WHERE shop_id=? AND email=?",(shop_id,data.email)).fetchone()
        digest=password_digest(data.password,row["salt"] if row and row["salt"] else bytes(16))
        if not row or row["state"]!="active" or not compare_digest(digest,row["password_hash"] or bytes(32)):
            raise HTTPException(401,"이메일, 비밀번호 또는 회원 상태를 확인하세요.")
        with database.transaction() as db:
            active=db.execute("SELECT state FROM shop_members WHERE id=?", (row["id"],)).fetchone()
            if not active or active[0]!="active":
                raise HTTPException(401,"회원 상태를 확인하세요.")
            new_session(db,request,response,shop_id,row["id"])
        return dict(id=row["id"],email=row["email"],name=row["name"])

    @router.post(API+"/logout")
    def logout(shop_id:str,request:Request,response:Response):
        mutate(request)
        with database.transaction() as db:
            db.execute("DELETE FROM shop_sessions WHERE token_hash=? AND member_id IN (SELECT id FROM shop_members WHERE shop_id=?)",
                       (token_cookie(request),shop_id))
        response.delete_cookie(SESSION,path=session_path(request,shop_id),secure=request.url.scheme=="https",
                               httponly=True,samesite="strict")
        response.headers["Cache-Control"]="no-store"
        return {"ok":True}

    @router.put(API+"/profile")
    def profile(shop_id:str,data:Named,request:Request):
        mutate(request)
        with database.transaction() as db:
            current=member(db,shop_id,request)
            db.execute("UPDATE shop_members SET name=? WHERE id=?",(data.name,current["id"]))
        return {"name":data.name}

    @router.get(API+"/orders")
    def my_orders(shop_id:str,request:Request,response:Response):
        response.headers["Cache-Control"]="no-store"
        with database.connection() as db:
            current=member(db,shop_id,request)
            return store.orders(db,shop_id,current["id"])

    @router.post(API+"/orders",status_code=201)
    def submit(shop_id:str,data:NewOrder,request:Request):
        mutate(request)
        with database.transaction() as db:
            current=member(db,shop_id,request)
            return store.submit_order(db,shop_id,current["id"],data)

    @router.post(API+"/orders/{order_id}/cancel")
    def cancel(shop_id:str,order_id:str,request:Request):
        mutate(request)
        with database.transaction() as db:
            current=member(db,shop_id,request)
            return store.change_order(db,shop_id,order_id,"cancelled",member_id=current["id"])

    @router.get(API+"/admin")
    def admin(shop_id:str,request:Request,response:Response):
        operator(request)
        shop=provision(shop_id)
        response.headers["Cache-Control"]="no-store"
        with database.connection() as db:
            people=[dict(r) for r in db.execute("""SELECT id,email,name,state,created_at FROM shop_members
                                                   WHERE shop_id=? ORDER BY created_at DESC""",(shop_id,))]
            totals=dict(db.execute("""SELECT count(*) AS orders,
                       COALESCE(sum(CASE WHEN state='received' THEN 1 ELSE 0 END),0) AS waiting,
                       COALESCE(sum(CASE WHEN state!='cancelled' THEN total ELSE 0 END),0) AS order_value
                       FROM shop_orders WHERE shop_id=?""",(shop_id,)).fetchone())
            return dict(shop=shop,categories=store.CATEGORIES,products=store.products(db,shop_id,True),
                        members=people,orders=store.orders(db,shop_id),totals=totals)

    @router.put(API+"/admin/settings")
    def settings(shop_id:str,data:ShopSettings,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            store.ensure(db,shop_id)
            db.execute("UPDATE shops SET name=?,headline=?,introduction=?,showcase=? WHERE id=?",
                       (data.name,data.headline,data.introduction,int(data.showcase),shop_id))
        return {"ok":True}

    @router.post(API+"/admin/products",status_code=201)
    def add_product(shop_id:str,data:Product,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            store.ensure(db,shop_id)
            return {"id":store.save_product(db,shop_id,data)}

    @router.get(API+"/admin/product-template")
    def template(shop_id:str,request:Request):
        operator(request)
        provision(shop_id)
        text=",".join(CSV_COLUMNS)+"\r\n스탠다드 셔츠,상의,39000,워싱 코튼 셔츠,아이보리,S,6\r\n스탠다드 셔츠,상의,39000,워싱 코튼 셔츠,아이보리,M,8\r\n"
        return Response(text.encode("utf-8-sig"),media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition":'attachment; filename="products-template.csv"'})

    @router.post(API+"/admin/product-import",status_code=201)
    async def bulk_products(shop_id:str,request:Request):
        operator(request)
        mutate(request)
        body=await read_limited(request,900_000,"상품 CSV는 900KB 이하여야 합니다.")
        try:
            entries=parse_products(body)
        except ValueError as error:
            raise HTTPException(422,str(error)) from error
        with database.transaction() as db:
            store.ensure(db,shop_id)
            current={(row["category"],row["name"].casefold()) for row in db.execute(
                "SELECT category,name FROM shop_products WHERE shop_id=? AND state!='archived'",(shop_id,))}
            names={(entry.category,entry.name.casefold()) for entry in entries}
            if len(names)!=len(entries) or current.intersection(names):
                raise HTTPException(409,"같은 분류와 상품명의 항목이 있습니다. 목록을 확인하고 다시 올리세요.")
            for entry in entries:
                store.save_product(db,shop_id,entry)
        return dict(products=len(entries),variants=sum(len(entry.variants) for entry in entries),state="hidden")

    @router.put(API+"/admin/products/{product_id}")
    def edit_product(shop_id:str,product_id:str,data:Product,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            return {"id":store.save_product(db,shop_id,data,product_id)}

    @router.delete(API+"/admin/products/{product_id}")
    def archive_product(shop_id:str,product_id:str,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            store.product_row(db,shop_id,product_id)
            db.execute("UPDATE shop_products SET state='archived',revision=revision+1 WHERE id=?",(product_id,))
        return {"ok":True}

    @router.post(API+"/admin/products/{product_id}/photos",status_code=201)
    async def upload(shop_id:str,product_id:str,request:Request):
        operator(request)
        mutate(request)
        with database.connection() as db:
            store.product_row(db,shop_id,product_id)
        body=await read_limited(request,IMAGE_LIMIT,"사진 한 장은 최대 5MB입니다.")
        try:
            encoded=await run_in_threadpool(encode_image,body)
        except ValueError as error:
            raise HTTPException(422,str(error)) from error
        with database.transaction() as db:
            count=db.execute("SELECT count(*) FROM shop_images WHERE product_id=?",(product_id,)).fetchone()[0]
            if count>=5:
                raise HTTPException(409,"상품 사진은 5장까지 등록할 수 있습니다.")
            image_id=store.uid()
            db.execute("INSERT INTO shop_images VALUES(?,?,?,?)",(image_id,product_id,encoded,store.now()))
        return {"id":image_id}

    @router.delete(API+"/admin/products/{product_id}/photos/{image_id}")
    def remove_photo(shop_id:str,product_id:str,image_id:str,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            store.product_row(db,shop_id,product_id)
            if not db.execute("DELETE FROM shop_images WHERE product_id=? AND id=?",(product_id,image_id)).rowcount:
                raise HTTPException(404,"상품 사진을 찾지 못했습니다.")
        return {"ok":True}

    @router.put(API+"/admin/orders/{order_id}")
    def update_order(shop_id:str,order_id:str,data:OrderUpdate,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            return store.change_order(db,shop_id,order_id,data.state,data.tracking.strip())

    @router.put(API+"/admin/members/{member_id}")
    def update_member(shop_id:str,member_id:str,data:MemberUpdate,request:Request):
        operator(request)
        mutate(request)
        with database.transaction() as db:
            current=db.execute("SELECT state FROM shop_members WHERE shop_id=? AND id=?",(shop_id,member_id)).fetchone()
            if not current or current[0]=="deleted":
                raise HTTPException(404,"관리할 회원을 찾지 못했습니다.")
            if data.state=="deleted":
                active=db.execute("""SELECT 1 FROM shop_orders WHERE member_id=?
                                     AND state NOT IN ('cancelled','delivered') LIMIT 1""",(member_id,)).fetchone()
                if active:
                    raise HTTPException(409,"처리 중인 주문을 먼저 마감해야 합니다.")
                db.execute("""UPDATE shop_members SET state='deleted',email=NULL,name='탈퇴 회원',
                              salt=NULL,password_hash=NULL WHERE id=?""",(member_id,))
                db.execute("UPDATE shop_orders SET phone='',address='',recipient='탈퇴 회원' WHERE member_id=?",
                           (member_id,))
            else:
                db.execute("UPDATE shop_members SET state=? WHERE id=?",(data.state,member_id))
            if data.state!="active":
                db.execute("DELETE FROM shop_sessions WHERE member_id=?",(member_id,))
        return {"state":data.state}

    app.include_router(router)
