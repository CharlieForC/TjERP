/** 用户管理页前端逻辑。 */
document.body.dataset.permModule = "users";

const MODULES = [
    ["users", "用户管理"], ["materials", "物料管理"], ["inbound", "入库管理"],
    ["outbound", "出库管理"], ["inventory", "库存查询"], ["bom", "BOM管理"],
];

const ROLE_TEMPLATES = {
    admin: { users: "write", materials: "write", inbound: "write", outbound: "write", inventory: "write", bom: "write" },
    manager: { users: "read", materials: "write", inbound: "write", outbound: "write", inventory: "write", bom: "write" },
    operator: { users: "hidden", materials: "write", inbound: "write", outbound: "write", inventory: "write", bom: "write" },
    viewer: { users: "read", materials: "read", inbound: "read", outbound: "read", inventory: "read", bom: "read" },
};

let page = 1;
let keyword = "";
let editingUserId = null;
let userModal, resetPwdModal;

document.addEventListener("DOMContentLoaded", () => {
    userModal = new bootstrap.Modal(document.getElementById("userModal"));
    resetPwdModal = new bootstrap.Modal(document.getElementById("resetPwdModal"));

    document.getElementById("btnSearch").addEventListener("click", () => {
        keyword = document.getElementById("searchInput").value.trim();
        loadUsers(1);
    });
    document.getElementById("searchInput").addEventListener("keydown", e => {
        if (e.key === "Enter") { keyword = e.target.value.trim(); loadUsers(1); }
    });
    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    document.getElementById("btnSaveUser").addEventListener("click", saveUser);
    document.getElementById("fRole").addEventListener("change", e => applyRoleTemplate(e.target.value));
    document.getElementById("btnConfirmReset").addEventListener("click", doResetPassword);

    loadUsers(1);
});

/** 加载用户列表。 */
async function loadUsers(p) {
    page = p;
    const res = await api.get(`/api/users?page=${p}&q=${encodeURIComponent(keyword)}`);
    const tbody = document.getElementById("tableBody");
    if (!res.success) { showToast(res.message, "danger"); return; }
    const { items, total, pages } = res.data;
    document.getElementById("totalInfo").textContent = `共 ${total} 条记录`;
    if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted py-4">暂无数据</td></tr>';
    } else {
        tbody.innerHTML = items.map(u => `
            <tr>
                <td>${esc(u.user_id)}</td>
                <td>${esc(u.user_name)}</td>
                <td><span class="badge bg-secondary">${esc(u.role)}</span></td>
                <td class="small">${permSummary(u.permissions)}</td>
                <td>${u.is_active ? '<span class="badge bg-success">启用</span>' : '<span class="badge bg-danger">已注销</span>'}</td>
                <td class="small">${esc(u.created_at)}</td>
                <td data-write-only>
                    <button class="btn btn-sm btn-outline-primary" onclick="openEditModal('${esc(u.user_id)}')">编辑</button>
                    <button class="btn btn-sm btn-outline-warning" onclick="openResetPwd('${esc(u.user_id)}')">重置密码</button>
                    <button class="btn btn-sm btn-outline-${u.is_active ? "danger" : "success"}"
                        onclick="toggleActive('${esc(u.user_id)}', ${u.is_active})">${u.is_active ? "注销" : "启用"}</button>
                </td>
            </tr>`).join("");
    }
    renderPagination("pagination", page, pages, loadUsers);
    applyPermissions();
}

/** 权限概要文本。 */
function permSummary(perms) {
    return MODULES.map(([key, label]) => {
        const v = (perms || {})[key] || "hidden";
        const cls = v === "write" ? "text-success" : v === "read" ? "text-primary" : "text-muted";
        return `<span class="${cls}" title="${label}">${label.slice(0, 2)}:${v === "write" ? "写" : v === "read" ? "读" : "隐"}</span>`;
    }).join(" ");
}

/** 打开新增弹窗。 */
function openAddModal() {
    editingUserId = null;
    document.getElementById("userModalTitle").textContent = "新增用户";
    document.getElementById("userForm").reset();
    document.getElementById("fUserId").disabled = false;
    document.getElementById("pwdRequired").style.display = "";
    document.getElementById("pwdHint").style.display = "none";
    applyRoleTemplate("operator");
    userModal.show();
}

/** 打开编辑弹窗。 */
async function openEditModal(userId) {
    const res = await api.get("/api/users/" + encodeURIComponent(userId));
    if (!res.success) { showToast(res.message, "danger"); return; }
    const u = res.data;
    editingUserId = userId;
    document.getElementById("userModalTitle").textContent = "编辑用户";
    document.getElementById("fUserId").value = u.user_id;
    document.getElementById("fUserId").disabled = true;
    document.getElementById("fUserName").value = u.user_name;
    document.getElementById("fRole").value = u.role;

    document.getElementById("fDepartment").value = u.department || "";
    document.getElementById("fPosition").value = u.position || "";    document.getElementById("fPassword").value = "";
    document.getElementById("pwdRequired").style.display = "none";
    document.getElementById("pwdHint").style.display = "";
    renderPermTable(u.permissions);
    userModal.show();
}

/** 应用角色权限模板到表单。 */
function applyRoleTemplate(role) {
    renderPermTable(ROLE_TEMPLATES[role] || ROLE_TEMPLATES.operator);
}

/** 渲染权限选择表格。 */
function renderPermTable(perms) {
    document.getElementById("permTableBody").innerHTML = MODULES.map(([key, label]) => {
        const v = (perms || {})[key] || "hidden";
        return `<tr>
            <td>${label}</td>
            ${["write", "read", "hidden"].map(level => `
                <td><input type="radio" class="form-check-input" name="perm_${key}" value="${level}" ${v === level ? "checked" : ""}></td>
            `).join("")}
        </tr>`;
    }).join("");
}

/** 收集权限表单。 */
function collectPerms() {
    const perms = {};
    MODULES.forEach(([key]) => {
        const checked = document.querySelector(`input[name="perm_${key}"]:checked`);
        perms[key] = checked ? checked.value : "hidden";
    });
    return perms;
}

/** 保存用户。 */
async function saveUser() {
    const data = {
        user_id: document.getElementById("fUserId").value.trim(),
        user_name: document.getElementById("fUserName").value.trim(),

        department: document.getElementById("fDepartment").value.trim(),
        position: document.getElementById("fPosition").value.trim(),
        role: document.getElementById("fRole").value,
        permissions: collectPerms(),
    };
    const password = document.getElementById("fPassword").value;
    if (password) data.password = password;

    if (!data.user_id || !data.user_name) { showToast("请填写用户编号和姓名", "warning"); return; }
    if (!editingUserId && !password) { showToast("请设置初始密码", "warning"); return; }

    const res = editingUserId
        ? await api.put("/api/users/" + encodeURIComponent(editingUserId), data)
        : await api.post("/api/users", data);
    if (res.success) {
        showToast(res.message, "success");
        userModal.hide();
        loadUsers(page);
    } else {
        showToast(res.message, "danger");
    }
}

/** 打开重置密码弹窗。 */
function openResetPwd(userId) {
    document.getElementById("resetUserId").textContent = userId;
    document.getElementById("resetNewPwd").value = "";
    resetPwdModal.show();
}

/** 执行重置密码。 */
async function doResetPassword() {
    const userId = document.getElementById("resetUserId").textContent;
    const newPassword = document.getElementById("resetNewPwd").value;
    if (!newPassword || newPassword.length < 6) { showToast("新密码至少6位", "warning"); return; }
    const res = await api.post(`/api/users/${encodeURIComponent(userId)}/reset-password`, { new_password: newPassword });
    if (res.success) { showToast(res.message, "success"); resetPwdModal.hide(); }
    else showToast(res.message, "danger");
}

/** 启用/注销切换。 */
async function toggleActive(userId, isActive) {
    const action = isActive ? "注销" : "启用";
    if (!await confirmAction(`确定要${action}用户 ${userId} 吗？`)) return;
    const res = await api.post(`/api/users/${encodeURIComponent(userId)}/toggle-active`);
    if (res.success) { showToast(res.message, "success"); loadUsers(page); }
    else showToast(res.message, "danger");
}