/** 业务列表共用查询、翻页和历史状态。仅把已应用的筛选条件写入地址栏。 */
const byId = id => document.getElementById(id);
const moduleName = document.body.dataset.module;
const writable = document.body.dataset.write === "yes";
const formFilters = byId("listFilters");
const urlState = new URLSearchParams(location.search);
const listBody = byId("tableBody");
let applied = new URLSearchParams();
let page = 1;
let version = 0;
let drawRows;

// 编码只作为数据传递，含引号的物料或 BOM 编号也能正确打开。
function bindRowActions(container, handlers) {
    container.addEventListener("click", event => {
        const button = event.target.closest("[data-action]");
        if (!button || button.disabled) return;
        const { action, code } = button.dataset;
        handlers[action]?.(code, button);
    });
}

function applyFilters(resetting = false) {
    const start = byId("startDate")?.value;
    const end = byId("endDate")?.value;
    if (start && end && start > end) {
        showToast("开始日期不能晚于结束日期", "warning");
        byId("startDate").focus();
        return;
    }
    const prior = applied;
    applied = new URLSearchParams(new FormData(formFilters));
    if (prior.has("sort") && !resetting) {
        applied.set("sort", prior.get("sort"));
        applied.set("order", prior.get("order"));
    }
    for (const [key, value] of [...applied]) {
        if (value.trim()) applied.set(key, value.trim());
        else applied.delete(key);
    }
    loadPage(1);
}

function setupList(renderer) {
    drawRows = renderer;
    if (urlState.get("range") === "today") {
        urlState.set("start_date", document.body.dataset.today);
        urlState.set("end_date", document.body.dataset.today);
    }
    for (const field of formFilters.elements) {
        if (!field.name) continue;
        field.value = urlState.get(field.name) || "";
        if (field.value) applied.set(field.name, field.value);
    }
    const size = byId("pageSize");
    const preference = localStorage.getItem("tianji_page_size");
    if (["15","30","50","100"].includes(preference)) size.value = preference;
    size.addEventListener("change", () => {
        localStorage.setItem("tianji_page_size", size.value);
        loadPage(1);
    });
    formFilters.addEventListener("submit", event => {
        event.preventDefault();
        applyFilters();
    });
    formFilters.addEventListener("reset", () => setTimeout(() => applyFilters(true), 0));
    byId("statusFilter")?.addEventListener("change", () => applyFilters());
    byId("todayOnly")?.addEventListener("click", () => {
        byId("startDate").value = byId("endDate").value = document.body.dataset.today;
        applyFilters();
    });
    const columns = document.querySelectorAll(".sortable");
    for (const th of columns) {
        const field = th.dataset.sort;
        if (urlState.get("sort") === field) {
            applied.set("sort", field);
            applied.set("order", urlState.get("order") === "desc" ? "desc" : "asc");
        }
        th.tabIndex = 0;
        th.addEventListener("keydown", e => {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); th.click(); }
        });
        th.addEventListener("click", () => {
            const desc = (applied.get("sort") || "material_code") === field && applied.get("order") !== "desc";
            applied.set("order", desc ? "desc" : "asc");
            applied.set("sort", field);
            loadPage(1);
        });
    }
    const initial = Number(urlState.get("page"));
    loadPage(Number.isSafeInteger(initial) && initial > 0 && initial <= 1000000 ? initial : 1);
}

async function loadPage(p) {
    const ticket = ++version;
    const params = new URLSearchParams(applied);
    if (p > 1) params.set("page", p);
    history.replaceState(null, "", location.pathname + (params.size ? "?" + params : ""));
    params.set("per_page", byId("pageSize").value);
    const info = byId("totalInfo");
    const scroll = byId("listScroll");
    scroll.setAttribute("aria-busy", "true");
    const res = await api.get(`/api/${moduleName}?${params}`);
    if (ticket !== version) return;
    scroll.removeAttribute("aria-busy");
    scroll.scrollTop = 0;
    const colspan = scroll.querySelectorAll("th").length;
    if (!res.success) {
        listBody.innerHTML = `<tr><td colspan="${colspan}" class="list-empty">${esc(res.message)} <button class="btn btn-light">重试</button></td></tr>`;
        listBody.querySelector("button").onclick = () => loadPage(p);
        byId("pagination").replaceChildren();
        info.textContent = "加载失败";
        return;
    }
    const { items, total, pages } = res.data;
    if (p > Math.max(1, pages)) return loadPage(Math.max(1, pages));
    page = p;
    info.textContent = `共 ${total} 条记录`;
    document.querySelectorAll(".sortable").forEach(th => {
        const sorted = th.dataset.sort === (applied.get("sort") || "material_code");
        th.setAttribute("aria-sort", !sorted ? "none" : applied.get("order") === "desc" ? "descending" : "ascending");
    });
    if (items.length) drawRows(items, res.data);
    else {
        const filtered = ["q", "status", "start_date", "end_date"].some(k => applied.has(k));
        listBody.innerHTML = `<tr><td colspan="${colspan}" class="list-empty">${filtered
            ? '没有符合条件的记录 <button class="btn btn-light">清除筛选</button>'
            : "暂无记录"}</td></tr>`;
        if (filtered) listBody.querySelector("button").onclick = () => formFilters.reset();
    }
    renderPagination("pagination", page, pages, loadPage);
}

/** 避免同一次保存因双击而提交两次。 */
function bindSave(id, action) {
    const button = byId(id);
    button.addEventListener("click", async () => {
        if (button.disabled) return;
        button.disabled = true;
        try { await action(); }
        finally { button.disabled = false; }
    });
}
