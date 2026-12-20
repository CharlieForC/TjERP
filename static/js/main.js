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
        if (method !== "GET") {
            const token = await fetchCsrfToken();
            if (token) headers["X-CSRF-Token"] = token;
        }
        const options = {
            method,
            headers,
            credentials: "same-origin",
        };
        if (body !== undefined) options.body = JSON.stringify(body);
        const res = await fetch(url, options);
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
    const maxBtns = 7;
    let start = Math.max(1, page - 3);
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

/** 当前登录用户信息（页面加载时填充）。 */
let currentUser = null;

async function loadCurrentUser() {
    const res = await api.get("/api/auth/me");
    if (res.success) {
        currentUser = res.data;
        applyPermissions();
        const info = document.getElementById("currentUserInfo");
        if (info) info.textContent = `${currentUser.user_name}（${currentUser.user_id} · ${currentUser.role}）`;
    }
    return currentUser;
}

/** 根据权限渲染导航与按钮。 */
function applyPermissions() {
    if (!currentUser) return;
    const perms = currentUser.permissions || {};
    // 导航菜单：无 read 权限隐藏对应菜单
    document.querySelectorAll("#navMenu [data-page]").forEach(link => {
        const page = link.dataset.page;
        if (page !== "dashboard" && perms[page] === "hidden") link.style.display = "none";
    });
    // 按钮：非 write 隐藏写操作按钮
    document.querySelectorAll("[data-write-only]").forEach(btn => {
        const module = btn.closest("[data-perm-module]")?.dataset.permModule
            || document.body.dataset.permModule || guessModuleFromPath();
        if (perms[module] !== "write") btn.style.display = "none";
    });
    // 高亮当前页菜单
    const path = window.location.pathname.replace("/", "") || "dashboard";
    document.querySelectorAll("#navMenu .nav-link").forEach(link => {
        if (link.dataset.page === path) link.classList.add("active");
    });
}

function guessModuleFromPath() {
    const path = window.location.pathname;
    for (const m of ["users", "materials", "inbound", "outbound", "inventory", "bom"]) {
        if (path.includes(m)) return m;
    }
    return "dashboard";
}

/** 判断当前用户对某模块是否有写权限。 */
function canWrite(module) {
    if (!currentUser) return false;
    return (currentUser.permissions || {})[module] === "write";
}

/** 退出。 */
async function doLogout() {
    await api.post("/api/auth/logout");
    window.location.href = "/login";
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
        loadCurrentUser();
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
    let timer = null;
    let revision = 0;

    function closeDropdown() {
        clearTimeout(timer);
        revision++;
        dropdown.classList.remove("show");
        dropdown.replaceChildren();
    }

    function search() {
        closeDropdown();
        const q = input.value.trim();
        if (!q || hidden?.value) return;
        const current = revision;
        timer = setTimeout(async () => {
            const res = await api.get("/api/materials/search?q=" + encodeURIComponent(q));
            if (current !== revision || input.value.trim() !== q) return;
            const materials = res.success ? res.data : [];
            if (!materials.length) {
                dropdown.innerHTML = '<div class="list-group-item text-muted">无匹配物料</div>';
                dropdown.classList.add("show");
                return;
            }
            dropdown.innerHTML = materials.map((m, i) => `
                <a class="list-group-item list-group-item-action" data-idx="${i}">
                    <strong>${esc(m.material_code)}</strong> ${esc(m.material_name)}
                    <div class="d-flex justify-content-between gap-2">
                        <span class="text-break">规格型号 ${esc(m.spec_model || "-")}</span>
                        <span class="text-muted text-nowrap">库存 ${fmtNum(m.stock_quantity)} ${esc(m.unit || "")}</span>
                    </div>
                </a>`).join("");
            dropdown.classList.add("show");
            dropdown.querySelectorAll("a").forEach(a => {
                a.addEventListener("mousedown", (e) => {
                    e.preventDefault();
                    const m = materials[parseInt(a.dataset.idx, 10)];
                    if (hidden) hidden.value = m.material_code;
                    input.value = [m.material_code, m.material_name, m.spec_model].filter(Boolean).join(" ");
                    closeDropdown();
                    onSelect(m);
                });
            });
        }, 250);
    }

    input.addEventListener("input", () => {
        if (hidden) hidden.value = "";
        onSelect(null);
        search();
    });
    input.addEventListener("blur", closeDropdown);
    input.addEventListener("focus", search);
}