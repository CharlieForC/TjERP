/**
 * BOM 管理页前端逻辑。
 * 支持：Excel 粘贴解析、手动添加/删除行、BOM 详情树展开、变更记录、物料反查。
 */

let editingBomNo = null;
let detailRows = [];          // [{material_code, position_no, quantity, install_method, remark, is_sub_bom}]
let bomModal, bomDetailModal;
let selectedBomNo = null;     // 详情弹窗当前 BOM

document.addEventListener("DOMContentLoaded", () => {
    bomModal = new bootstrap.Modal(document.getElementById("bomModal"));
    bomDetailModal = new bootstrap.Modal(document.getElementById("bomDetailModal"));

    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    bindSave("btnSaveBom", saveBom);
    document.getElementById("btnParsePaste").addEventListener("click", parsePaste);
    document.getElementById("btnClearRows").addEventListener("click", clearDetailRows);
    document.getElementById("btnAddRow").addEventListener("click", () => addManualRow());
    const picker = document.getElementById("bomMaterialSearch");
    if (picker) {
        bindMaterialSearch("bomMaterialSearch", "bomMaterialDropdown", null, material => {
            if (!material) return;
            addManualRow(material.material_code);
            picker.value = "";
        });
        document.getElementById("bomModal").addEventListener("show.bs.modal", () => { picker.value = ""; });
    }
    document.getElementById("reverseSearchInput").addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.isComposing) reverseSearch();
    });
    document.getElementById("btnReverseSearch").addEventListener("click", reverseSearch);

    bindRowActions(byId("reverseResultBody"), { openDetailModal });
    bindRowActions(listBody, { openDetailModal, openEditModal, deleteBom });
    setupList(renderRows);
});

function renderRows(items) {
    listBody.innerHTML = items.map(b => `
        <tr>
            <td>${esc(b.bom_no)}</td>
            <td>${esc(b.bom_name)}</td>
            <td>${esc(b.version)}</td>
            <td><span class="badge bg-${b.status === 'approved' ? 'success' : b.status === 'obsolete' ? 'secondary' : 'warning'}">${esc(({draft:"草稿",approved:"已批准",obsolete:"已废弃"})[b.status] || b.status)}</span></td>
            <td>${esc(b.creator_name)}</td>
            <td class="small">${esc(b.created_at)}</td>
            <td>
                <button class="btn btn-sm btn-outline-info" data-action="openDetailModal" data-code="${esc(b.bom_no)}">详情</button>
                <button data-write-only class="btn btn-sm btn-outline-primary" data-action="openEditModal" data-code="${esc(b.bom_no)}">编辑</button>
                <button data-write-only class="btn btn-sm btn-outline-danger" data-action="deleteBom" data-code="${esc(b.bom_no)}">删除</button>
            </td>
        </tr>`).join("");
}

// ======================== 新增/编辑弹窗 ========================

/** 打开新增 BOM 弹窗。 */
function openAddModal() {
    editingBomNo = null;
    detailRows = [];
    document.getElementById("bomModalTitle").textContent = "新增BOM";
    document.getElementById("bomForm").reset();
    document.getElementById("fBomNo").disabled = false;
    document.getElementById("fStatus").value = "draft";
    document.getElementById("pasteArea").value = "";
    document.getElementById("detailErrors").classList.add("d-none");
    renderDetailTable();
    bomModal.show();
}

/** 打开编辑 BOM 弹窗。 */
async function openEditModal(bomNo) {
    const res = await api.get(`/api/bom/${encodeURIComponent(bomNo)}`);
    if (!res.success) { showToast(res.message, "danger"); return; }
    const b = res.data;
    editingBomNo = bomNo;
    document.getElementById("bomModalTitle").textContent = "编辑BOM";
    document.getElementById("fBomNo").value = b.bom_no;
    document.getElementById("fBomNo").disabled = true;
    document.getElementById("fBomName").value = b.bom_name || "";
    document.getElementById("fVersion").value = b.version || "V1.0";
    document.getElementById("fStatus").value = b.status || "draft";
    document.getElementById("fRemark").value = b.remark || "";
    document.getElementById("pasteArea").value = "";
    document.getElementById("detailErrors").classList.add("d-none");

    detailRows = (b.details || []).map(d => ({
        material_code: d.material_code,
        position_no: d.position_no || "",
        quantity: parseFloat(d.quantity) || 1,
        install_method: d.install_method || "",
        remark: d.remark || "",
        is_sub_bom: d.is_sub_bom,
    }));
    renderDetailTable();
    bomModal.show();
}

// ======================== 明细行管理 ========================

/** 渲染明细表格。 */
function renderDetailTable() {
    const tbody = document.getElementById("detailTableBody");
    if (!detailRows.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted py-3">暂无明细行，请从 Excel 粘贴或手动添加</td></tr>';
        return;
    }
    tbody.innerHTML = detailRows.map((row, idx) => `
        <tr class="${row._error ? 'detail-error-row' : ''}">
            <td><input type="text" class="form-control form-control-sm" value="${esc(row.material_code)}" data-idx="${idx}" data-field="material_code" placeholder="物料/BOM编号"></td>
            <td><input type="text" class="form-control form-control-sm" value="${esc(row.position_no)}" data-idx="${idx}" data-field="position_no" placeholder="位置号"></td>
            <td><input type="number" class="form-control form-control-sm" value="${row.quantity}" data-idx="${idx}" data-field="quantity" min="0.001" step="0.001"></td>
            <td><input type="text" class="form-control form-control-sm" value="${esc(row.install_method)}" data-idx="${idx}" data-field="install_method" placeholder="安装方式"></td>
            <td><input type="text" class="form-control form-control-sm" value="${esc(row.remark)}" data-idx="${idx}" data-field="remark" placeholder="备注"></td>
            <td>
                <select class="form-select form-select-sm" data-idx="${idx}" data-field="is_sub_bom">
                    <option value="0" ${!row.is_sub_bom ? 'selected' : ''}>物料</option>
                    <option value="1" ${row.is_sub_bom ? 'selected' : ''}>子BOM</option>
                </select>
            </td>
            <td><button class="btn btn-sm btn-outline-danger" onclick="removeDetailRow(${idx})">×</button></td>
        </tr>`).join("");

}

// 编辑时仅同步发生变化的字段，避免对整张 BOM 反复扫描。
byId("detailTableBody").addEventListener("input", event => {
    const input = event.target;
    const { idx, field } = input.dataset;
    if (!field || !detailRows[idx]) return;
    detailRows[idx][field] = field === "quantity" ? (input.valueAsNumber || 0)
        : field === "is_sub_bom" ? input.value === "1" : input.value;
});

/** 手动添加一行。 */
function addManualRow(code = "") {
    detailRows.push({
        material_code: code,
        position_no: "",
        quantity: 1,
        install_method: "",
        remark: "",
        is_sub_bom: false,
    });
    renderDetailTable();
}

/** 删除一行。 */
function removeDetailRow(idx) {
    detailRows.splice(idx, 1);
    renderDetailTable();
}

/** 清空所有明细行。 */
function clearDetailRows() {
    detailRows = [];
    document.getElementById("pasteArea").value = "";
    document.getElementById("detailErrors").classList.add("d-none");
    renderDetailTable();
}

// ======================== Excel 粘贴解析 ========================

/** 解析粘贴文本。 */
async function parsePaste() {
    const text = document.getElementById("pasteArea").value;
    if (!text.trim()) { showToast("请先粘贴 Excel 内容", "warning"); return; }

    const res = await api.post("/api/bom/parse", { text: text });
    if (!res.success) { showToast(res.message, "danger"); return; }

    const { rows, errors } = res.data;
    detailRows = rows.map(r => ({
        material_code: r.material_code,
        position_no: r.position_no || "",
        quantity: parseFloat(r.quantity) || 1,
        install_method: r.install_method || "",
        remark: r.remark || "",
        is_sub_bom: r.is_sub_bom || false,
        _error: false,
    }));

    // 标记解析错误行
    if (errors.length) {
        const errorLines = new Set(errors.map(e => e.line));
        const errBox = document.getElementById("detailErrors");
        errBox.innerHTML = errors.map(e => `<div>第${e.line}行：${esc(e.reason)}</div>`).join("");
        errBox.classList.remove("d-none");

        // 尝试标记对应的 detailRows（line 对应 paste 文本行号）
        errors.forEach(e => {
            const row = detailRows.find(r => r.material_code === (rows[e.line - 1] || {}).material_code);
            if (row) row._error = true;
        });
    } else {
        document.getElementById("detailErrors").classList.add("d-none");
    }

    renderDetailTable();

    const validCount = detailRows.filter(r => !r._error).length;
    showToast(`解析完成：${validCount} 行有效${errors.length ? '，' + errors.length + ' 行错误' : ''}`, errors.length ? "warning" : "success");
}

// ======================== 保存 ========================

/** 保存 BOM。 */
async function saveBom() {
    const data = {
        bom_no: document.getElementById("fBomNo").value.trim(),
        bom_name: document.getElementById("fBomName").value.trim(),
        version: document.getElementById("fVersion").value.trim() || "V1.0",
        status: document.getElementById("fStatus").value,
        remark: document.getElementById("fRemark").value.trim(),
        details: detailRows.map(r => ({
            material_code: r.material_code,
            position_no: r.position_no || "",
            quantity: r.quantity,
            install_method: r.install_method || "",
            remark: r.remark || "",
            is_sub_bom: r.is_sub_bom,
        })),
    };

    if (!data.bom_no || !data.bom_name) { showToast("BOM编号和名称不能为空", "warning"); return; }
    if (!data.details.length) { showToast("请至少添加一条明细", "warning"); return; }

    // 前端基础校验
    const emptyDetail = data.details.find(d => !d.material_code.trim());
    if (emptyDetail) { showToast("明细行物料编号不能为空", "warning"); return; }

    const res = editingBomNo
        ? await api.put(`/api/bom/${encodeURIComponent(editingBomNo)}`, data)
        : await api.post("/api/bom", data);

    if (res.success) {
        showToast(res.message, "success");
        bomModal.hide();
        loadPage(page);
    } else {
        if (res.data && res.data.errors) {
            document.getElementById("detailErrors").innerHTML = res.data.errors.map(e => `<div>${esc(e.reason)}</div>`).join("");
            document.getElementById("detailErrors").classList.remove("d-none");
        }
        showToast(res.message, "danger");
    }
}

/** 删除 BOM。 */
async function deleteBom(bomNo) {
    if (!await confirmAction(`确定要删除 BOM ${bomNo} 吗？`)) return;
    const res = await api.del(`/api/bom/${encodeURIComponent(bomNo)}`);
    if (res.success) { showToast(res.message, "success"); loadPage(page); }
    else showToast(res.message, "danger");
}

// ======================== BOM 详情弹窗 ========================

/** 打开 BOM 详情弹窗。 */
async function openDetailModal(bomNo) {
    selectedBomNo = bomNo;
    document.getElementById("detailBomNo").textContent = bomNo;
    document.getElementById("detailInfo").innerHTML = '<span class="text-muted">加载中...</span>';
    document.getElementById("bomTreeBody").innerHTML = '<tr><td colspan="8" class="text-muted text-center py-4">加载中...</td></tr>';
    document.getElementById("logTableBody").innerHTML = '<tr><td colspan="4" class="text-muted text-center py-4">加载中...</td></tr>';

    // 切换到明细 Tab
    document.querySelector("[data-bs-target='#tabDetail']").click();

    bomDetailModal.show();

    // 加载详情与明细
    const res = await api.get(`/api/bom/${encodeURIComponent(bomNo)}`);
    if (!res.success) { showToast(res.message, "danger"); return; }
    if (selectedBomNo !== bomNo) return;
    const b = res.data;
    document.getElementById("detailInfo").innerHTML = `
        <div class="col-md-3"><strong>编号：</strong>${esc(b.bom_no)}</div>
        <div class="col-md-3"><strong>名称：</strong>${esc(b.bom_name)}</div>
        <div class="col-md-3"><strong>版本：</strong>${esc(b.version)}</div>
        <div class="col-md-3"><strong>状态：</strong>${esc(({draft:"草稿",approved:"已批准",obsolete:"已废弃"})[b.status] || b.status)}</div>
    `;

    byId("bomTreeBody").innerHTML = treeRows(b.details || [], 0);
}

/** 每次只加载展开的一级；所有层级共用同一个事件处理器。 */
function treeRows(details, depth) {
    if (!details.length) return '<tr><td colspan="8" class="text-muted text-center py-4">暂无明细</td></tr>';
    return details.map(d => `
        <tr data-depth="${depth}" class="bom-tree-row ${d.is_sub_bom ? 'sub-bom-row' : ''}">
            <td style="padding-left:${12 + depth * 20}px">
                ${d.is_sub_bom ? `<button type="button" class="btn btn-sm btn-outline-primary"
                    data-child="${esc(d.material_code)}" aria-expanded="false">▸ ${esc(d.material_code)}</button>`
                    : esc(d.material_code)}
            </td>
            <td>${esc(d.material_name)}</td>
            <td>${esc(d.spec_model || "—")}</td>
            <td>${esc(d.position_no)}</td>
            <td>${fmtNum(d.quantity)}</td>
            <td>${esc(d.unit)}</td>
            <td>${esc(d.install_method)}</td>
            <td>${esc(d.remark)}</td>
        </tr>`).join("");
}

byId("bomTreeBody").addEventListener("click", async event => {
    const row = event.target.closest(".sub-bom-row");
    const button = row?.querySelector("[data-child]");
    if (!button || button.disabled) return;
    const depth = Number(row.dataset.depth);
    const code = button.dataset.child;
    if (button.getAttribute("aria-expanded") === "true") {
        while (row.nextElementSibling && Number(row.nextElementSibling.dataset.depth) > depth) {
            row.nextElementSibling.remove();
        }
        button.textContent = "▸ " + code;
        button.setAttribute("aria-expanded", "false");
        return;
    }
    button.disabled = true;
    const res = await api.get("/api/bom/" + encodeURIComponent(code));
    button.disabled = false;
    if (!row.isConnected) return;
    if (!res.success || !res.data.details.length) {
        showToast(res.message || "该子 BOM 暂无明细", "warning");
        return;
    }
    row.insertAdjacentHTML("afterend", treeRows(res.data.details, depth + 1));
    button.textContent = "▾ " + code;
    button.setAttribute("aria-expanded", "true");
});

// ======================== 变更记录 Tab ========================

/** 监听详情弹窗 Tab 切换，加载变更记录。 */
document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-bs-target='#tabLogs']").forEach(btn => {
        btn.addEventListener("shown.bs.tab", async () => {
            if (!selectedBomNo) return;
            const tbody = document.getElementById("logTableBody");
            tbody.innerHTML = '<tr><td colspan="4" class="text-muted text-center py-4">加载中...</td></tr>';
            const res = await api.get(`/api/bom/${encodeURIComponent(selectedBomNo)}/logs`);
            if (!res.success) { tbody.innerHTML = '<tr><td colspan="4" class="text-danger text-center py-4">加载失败</td></tr>'; return; }
            if (!res.data.length) {
                tbody.innerHTML = '<tr><td colspan="4" class="text-muted text-center py-4">暂无变更记录</td></tr>';
                return;
            }
            tbody.innerHTML = res.data.map(l => `
                <tr>
                    <td class="small">${esc(l.changed_at)}</td>
                    <td>${changeTypeLabel(l.change_type)}</td>
                    <td>${esc(l.changer_name)}</td>
                    <td class="small">${esc(l.change_detail)}</td>
                </tr>`).join("");
        });
    });
});

function changeTypeLabel(type) {
    const map = { create: "创建", update: "修改", delete: "删除" };
    const label = map[type] || type;
    const cls = { create: "success", update: "warning", delete: "danger" }[type] || "secondary";
    return `<span class="badge bg-${cls}">${label}</span>`;
}

// ======================== 物料反查 ========================

/** 物料反查。 */
async function reverseSearch() {
    const query = document.getElementById("reverseSearchInput").value.trim();
    if (!query) { showToast("请输入物料编码、名称或规格型号", "warning"); return; }

    const res = await api.get(`/api/bom/reverse-search?q=${encodeURIComponent(query)}`);
    const wrap = document.getElementById("reverseResultWrap");
    const tbody = document.getElementById("reverseResultBody");

    if (!res.success) { showToast(res.message, "danger"); return; }

    if (!res.data.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="text-muted text-center py-3">未找到匹配的 BOM 引用</td></tr>';
    } else {
        tbody.innerHTML = res.data.map(r => `
            <tr>
                <td>${esc(r.material_code)} ${esc(r.material_name)}</td>
                <td>${esc(r.spec_model || "-")}</td>
                <td><button class="btn btn-sm btn-outline-primary" data-action="openDetailModal" data-code="${esc(r.bom_no)}">${esc(r.bom_no)}</button></td>
                <td>${esc(r.bom_name)}</td>
                <td>${esc(r.version)}</td>
                <td>${esc(r.position_no)}</td>
                <td>${fmtNum(r.quantity)}</td>
                <td class="small">${esc((r.path || []).join(" → "))}</td>
            </tr>`).join("");
    }
    wrap.classList.remove("d-none");
}
