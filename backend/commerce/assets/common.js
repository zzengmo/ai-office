export const home = location.pathname.replace(/\/manage$/, "").replace(/\/$/, "");
export const root = home + "/api";
export const byId = id => document.getElementById(id);
export const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => (
    {"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[ch]
));
export const won = amount => Number(amount).toLocaleString("ko-KR") + "원";
export const date = value => new Intl.DateTimeFormat("ko", {dateStyle:"medium", timeStyle:"short"})
    .format(new Date(value));
export const orderLabels = {
    received:"접수", confirmed:"확정", shipped:"배송 중", delivered:"완료", cancelled:"취소"
};
export const productLabels = {active:"판매 중", hidden:"비공개", archived:"삭제됨"};
export const memberLabels = {active:"정상", suspended:"중지", deleted:"탈퇴"};

export async function request(path, method="GET", body) {
    const options = {method, cache:"no-store", credentials:"same-origin"};
    if (method !== "GET") {
        options.headers = {"X-Office-Shop":"store"};
        if (body instanceof Blob) options.body = body;
        else if (body !== undefined) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(body);
        }
    }
    const response = await fetch(root + path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        const message = typeof data.detail === "string" ? data.detail : data.detail?.[0]?.msg;
        throw new Error(message || "입력과 연결 상태를 확인한 뒤 다시 시도하세요.");
    }
    return data;
}

export function imagePaths(product) {
    if (product.images.length) return product.images.map(id => root + "/photo/" + id);
    return product.seed_image ? ["/shop-assets/" + product.seed_image + ".webp"] : [];
}

export function photo(product, index=0, lazy=true) {
    const src = imagePaths(product)[index];
    return src ? '<img class="product-image" src="' + esc(src) + '" alt="' + esc(product.name) +
        '"' + (lazy ? ' loading="lazy"' : '') + '>' :
        '<div class="photo-empty" role="img" aria-label="등록된 상품 사진 없음">' + esc(product.category) + '</div>';
}

let toastTimer;
export function notice(text, bad=false) {
    const el=byId("toast");
    el.textContent=text;
    el.classList.toggle("bad",bad);
    el.hidden=false;
    clearTimeout(toastTimer);
    toastTimer=setTimeout(() => { el.hidden=true; },5000);
}

export function readStorage(key, fallback) {
    try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
    catch { return fallback; }
}

export function writeStorage(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch {}
}
