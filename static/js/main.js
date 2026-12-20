/**
 * TjERP 公共 JS：API 封装、Toast 通知、权限渲染、通用工具函数。
 */

// CSRF Token 缓存
let csrfToken = null;
async function fetchCsrfToken() {
    if (csrfToken) return csrfToken;
    try {
        const res = await fetch("/api/csrf-token", { credentials: "same-origin" });
        const data = await res.json();
        if (data.success) csrfToken = data.data.token;
        return csrfToken;
    } catch (e) { return null; }
}

const api = {
    /** 统一 fetch 封装，返回 {success, message, data}。401 自动跳登录页。 */
    async request(method, url, body) {
        const headers = { "Content-Type": "application/json" };
        // POST / PUT / DELETE 请求自动附带 CSRF Token
        if (method !== "GET" && !["/api/auth/login", "/api/auth/logout"].includes(url)) {
            const token = await fetchCsrfToken();
            if (token) headers["X-CSRF-Token"] = token;
        }
        const options = {
            method,
            headers,
            credentials: "same-origin",
        };
        if (body !== undefined) options.body = JSON.stringify(body);
        let res;
        try {
            res = await fetch(url, options);
        } catch {
            return { success: false, message: method === "GET" ? "连接失败，请刷新重试" : "网络中断，提交结果未知，请先刷新核对记录" };
        }
        if (res.status === 401 && !url.includes("/api/auth/login")) {
            window.location.href = "/login";
            return { success: false, message: "未登录", data: null };
        }
        try {
            return await res.json();
        } catch (e) {
            return { success: false, message: "服务响应异常（HTTP " + res.status + "）", data: null };
        }
    },
    get(url) { return this.request("GET", url); },
    post(url, body) { return this.request("POST", url, body); },
    put(url, body) { return this.request("PUT", url, body); },
    del(url) { return this.request("DELETE", url); },
};

/** 右上角 Toast 通知。Type: success / danger / warning / info */
function showToast(message, type = "success") {
    const container = document.getElementById("toastContainer");
    if (!container) { alert(message); return; }
    const el = document.createElement("div");
    el.className = `toast align-items-center text-bg-${type} border-0`;
    el.setAttribute("role", "alert");
    el.innerHTML = `<div class="d-flex"><div class="toast-body">${esc(message)}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
    container.appendChild(el);
    const toast = new bootstrap.Toast(el, { delay: 3200 });
    toast.show();
    el.addEventListener("hidden.bs.toast", () => el.remove());
}

/** HTML 转义，防止 XSS。 */
function esc(text) {
    if (text === null || text === undefined) return "";
    return String(text)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

/** 数字格式化：去掉多余小数位。 */
function fmtNum(value) {
    if (value === null || value === undefined || value === "") return "0";
    const num = parseFloat(value);
    if (isNaN(num)) return "0";
    return Number(num.toFixed(4)).toString();
}

/** 库存状态徽标。 */
function statusBadge(status) {
    const map = { normal: ["正常", "status-normal"], warning: ["预警", "status-warning"], out: ["缺货", "status-out"] };
    const [label, cls] = map[status] || [status, "status-normal"];
    return `<span class="status-badge ${cls}">${label}</span>`;
}

/** 通用确认弹窗（基于 confirm 的轻量封装）。 */
async function confirmAction(message) {
    return window.confirm(message);
}

/** 渲染分页控件。 */
function renderPagination(containerId, page, pages, onPage) {
    const container = document.getElementById(containerId);
    if (!container) return;
    pages = Math.max(1, pages);
    let html = `<li class="page-item ${page <= 1 ? "disabled" : ""}">
        <a class="page-link" href="javascript:void(0)" data-page="${page - 1}">上一页</a></li>`;
    const maxBtns = window.innerWidth < 576 ? 3 : 7;
    let start = Math.max(1, page - Math.floor(maxBtns / 2));
    let end = Math.min(pages, start + maxBtns - 1);
    start = Math.max(1, end - maxBtns + 1);
    for (let i = start; i <= end; i++) {
        html += `<li class="page-item ${i === page ? "active" : ""}">
            <a class="page-link" href="javascript:void(0)" data-page="${i}">${i}</a></li>`;
    }
    html += `<li class="page-item ${page >= pages ? "disabled" : ""}">
        <a class="page-link" href="javascript:void(0)" data-page="${page + 1}">下一页</a></li>`;
    container.innerHTML = html;
    container.querySelectorAll("a.page-link").forEach(a => {
        a.addEventListener("click", () => {
            const p = parseInt(a.dataset.page, 10);
            if (p >= 1 && p <= pages && p !== page) onPage(p);
        });
    });
}

/** 退出。 */
async function doLogout() {
    const res = await api.post("/api/auth/logout");
    if (res.success) window.location.href = "/login";
    else showToast(res.message, "danger");
}

/** 修改密码。 */
function bindChangePassword() {
    const btn = document.getElementById("btnChangePwd");
    if (!btn) return;
    const modal = new bootstrap.Modal(document.getElementById("changePwdModal"));
    btn.addEventListener("click", () => {
        document.getElementById("changePwdForm").reset();
        modal.show();
    });
    document.getElementById("btnSubmitPwd").addEventListener("click", async () => {
        const oldPwd = document.getElementById("oldPwd").value;
        const newPwd = document.getElementById("newPwd").value;
        const confirmPwd = document.getElementById("confirmPwd").value;
        if (!oldPwd || !newPwd) { showToast("请填写完整", "warning"); return; }
        if (newPwd.length < 6) { showToast("新密码至少6位", "warning"); return; }
        if (newPwd !== confirmPwd) { showToast("两次输入的新密码不一致", "warning"); return; }
        const res = await api.post("/api/auth/change-password", { old_password: oldPwd, new_password: newPwd });
        if (res.success) { showToast("密码修改成功", "success"); modal.hide(); }
        else showToast(res.message, "danger");
    });
}

document.addEventListener("DOMContentLoaded", () => {
    if (document.getElementById("navMenu")) {
        const toggle = document.getElementById("navToggle");
        function setCompact(value) {
            document.body.classList.toggle("compact", value);
            toggle.setAttribute("aria-expanded", String(!value));
        }
        setCompact(localStorage.getItem("tianji_compact") === "1");
        toggle.addEventListener("click", () => {
            const compact = !document.body.classList.contains("compact");
            setCompact(compact);
            localStorage.setItem("tianji_compact", compact ? "1" : "0");
        });
        document.getElementById("refreshPage").addEventListener("click", () => location.reload());
        document.addEventListener("keydown", event => {
            if (event.isComposing || document.querySelector(".modal.show")) return;
            const global = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k";
            const local = event.key === "/" && !event.target.closest("input,textarea,select,[contenteditable]");
            if (!global && !local) return;
            const target = (local && document.getElementById("searchInput")) || document.getElementById("quickQuery");
            if (!target) return;
            event.preventDefault();
            target.focus();
            target.select();
        });
        bindChangePassword();
        const logoutBtn = document.getElementById("btnLogout");
        if (logoutBtn) logoutBtn.addEventListener("click", doLogout);
    }
});

/**
 * 物料搜索选择器：绑定搜索输入框 + 下拉列表。
 * 选中时回调 onSelect(material)，重新输入时用 null 清除旧选择。
 */
function bindMaterialSearch(inputId, dropdownId, hiddenId, onSelect) {
    const input = document.getElementById(inputId);
    const dropdown = document.getElementById(dropdownId);
    const hidden = hiddenId ? document.getElementById(hiddenId) : null;
    let timer, materials = [], active = -1, revision = 0;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-controls", dropdownId);
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    dropdown.setAttribute("role", "listbox");

    function closeDropdown() {
        clearTimeout(timer);
        revision++;
        active = -1;
        materials = [];
        input.removeAttribute("aria-activedescendant");
        input.setAttribute("aria-expanded", "false");
        dropdown.classList.remove("show");
        dropdown.replaceChildren();
    }

    function highlight(index) {
        active = index;
        Array.from(dropdown.children).forEach((el, i) => {
            el.classList.toggle("active", i === index);
            el.setAttribute("aria-selected", String(i === index));
        });
        const option = dropdown.children[index];
        input.setAttribute("aria-activedescendant", option.id);
        option.scrollIntoView({ block: "nearest" });
    }

    function select(index) {
        const m = materials[index];
        if (!m) return;
        if (hidden) hidden.value = m.material_code;
        input.value = [m.material_code, m.material_name, m.spec_model].filter(Boolean).join(" ");
        closeDropdown();
        onSelect(m);
    }

    function search() {
        closeDropdown();
        const q = input.value.trim();
        if (!q || hidden?.value) return;
        const current = revision;
        timer = setTimeout(async () => {
            const res = await api.get("/api/materials/search?q=" + encodeURIComponent(q));
            if (current !== revision || input.value.trim() !== q) return;
            materials = res.success ? res.data : [];
            dropdown.innerHTML = materials.map((m, i) => `
                <div role="option" id="${dropdownId}-${i}" class="list-group-item list-group-item-action" data-idx="${i}">
                    <strong>${esc(m.material_code)}</strong> ${esc(m.material_name)}
                    <div class="d-flex justify-content-between gap-2 mt-1">
                        <span class="text-break">${esc(m.spec_model || "未填规格")}</span>
                        <span class="text-muted text-nowrap">库存 ${fmtNum(m.stock_quantity)} ${esc(m.unit || "")}</span>
                    </div>
                </div>`).join("") || `<div class="list-group-item text-muted">${res.success ? "无匹配物料" : esc(res.message)}</div>`;
            input.setAttribute("aria-expanded", "true");
            dropdown.classList.add("show");
            if (materials.length) highlight(0);
        }, 200);
    }
    dropdown.addEventListener("mousedown", event => event.preventDefault());
    dropdown.addEventListener("click", event => {
        const option = event.target.closest("[data-idx]");
        if (option) select(Number(option.dataset.idx));
    });
    input.addEventListener("keydown", e => {
        if (e.isComposing) return;
        if (e.key === "Escape" && dropdown.classList.contains("show")) {
            e.stopPropagation();
            closeDropdown();
        } else if (e.key === "Enter") {
            e.preventDefault();
            select(active);
        } else if (materials.length && ["ArrowUp", "ArrowDown"].includes(e.key)) {
            e.preventDefault();
            highlight((active + (e.key === "ArrowDown" ? 1 : -1) + materials.length) % materials.length);
        }
    });
    input.addEventListener("input", e => {
        if (hidden) hidden.value = "";
        onSelect(null);
        if (!e.isComposing) search();
        else closeDropdown();
    });
    input.addEventListener("compositionend", search);
    input.addEventListener("blur", closeDropdown);
    input.addEventListener("focus", search);
}
