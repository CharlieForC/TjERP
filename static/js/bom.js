/**
 * BOM 管理页前端逻辑。
 * 支持：Excel 粘贴解析、手动添加/删除行、BOM 详情树展开、变更记录、物料反查。
 */
document.body.dataset.permModule = "bom";

let page = 1;
let keyword = "";
let editingBomNo = null;
let detailRows = [];          // [{material_code, position_no, quantity, install_method, remark, is_sub_bom}]
let bomModal, bomDetailModal;
let selectedBomNo = null;     // 详情弹窗当前 BOM

document.addEventListener("DOMContentLoaded", () => {
    bomModal = new bootstrap.Modal(document.getElementById("bomModal"));
    bomDetailModal = new bootstrap.Modal(document.getElementById("bomDetailModal"));

    document.getElementById("btnSearch").addEventListener("click", () => {
        keyword = document.getElementById("searchInput").value.trim();
        loadBoms(1);
    });
    document.getElementById("searchInput").addEventListener("keydown", e => {
        if (e.key === "Enter") { keyword = e.target.value.trim(); loadBoms(1); }
    });
    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    document.getElementById("btnSaveBom").addEventListener("click", saveBom);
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

    loadBoms(1);
});

// ======================== 列表 ========================

/** 加载 BOM 列表。 */
async function loadBoms(p) {
    page = p;
    const res = await api.get(`/api/bom?page=${p}&q=${encodeURIComponent(keyword)}`);
    const tbody = document.getElementById("tableBody");
    if (!res.success) { showToast(res.message, "danger"); return; }
    const { items, total, pages } = res.data;
    document.getElementById("totalInfo").textContent = `共 ${total} 条记录`;
    if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted py-4">暂无数据</td></tr>';
    } else {
        tbody.innerHTML = items.map(b => `
            <tr>
                <td>${esc(b.bom_no)}</td>
                <td>${esc(b.bom_name)}</td>
                <td>${esc(b.version)}</td>
                <td><span class="badge bg-${b.status === 'approved' ? 'success' : b.status === 'obsolete' ? 'secondary' : 'warning'}">${esc(b.status)}</span></td>
                <td>${esc(b.creator_name)}</td>
                <td class="small">${esc(b.created_at)}</td>
                <td data-write-only>
                    <button class="btn btn-sm btn-outline-info" onclick="openDetailModal('${esc(b.bom_no)}')">详情</button>
                    <button class="btn btn-sm btn-outline-primary" onclick="openEditModal('${esc(b.bom_no)}')">编辑</button>
                    <button class="btn btn-sm btn-outline-danger" onclick="deleteBom('${esc(b.bom_no)}')">删除</button>
                </td>
            </tr>`).join("");
    }
    renderPagination("pagination", page, pages, loadBoms);
    applyPermissions();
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

    // 绑定输入事件，实时更新 detailRows
    tbody.querySelectorAll("input, select").forEach(el => {
        el.addEventListener("input", syncDetailRowFromTable);
        el.addEventListener("change", syncDetailRowFromTable);
    });
}

/** 从表单控件同步回 detailRows。 */
function syncDetailRowFromTable() {
    const tbody = document.getElementById("detailTableBody");
    tbody.querySelectorAll("tr").forEach((tr, idx) => {
        if (idx >= detailRows.length) return;
        const row = detailRows[idx];
        const inputs = tr.querySelectorAll("[data-field]");
        inputs.forEach(el => {
            const field = el.dataset.field;
            if (field === "quantity") {
                row[field] = parseFloat(el.value) || 0;
            } else if (field === "is_sub_bom") {
                row[field] = el.value === "1";
            } else {
                row[field] = el.value;
            }
        });
    });
}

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
    // 先同步表单数据
    syncDetailRowFromTable();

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
        loadBoms(page);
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
    if (res.success) { showToast(res.message, "success"); loadBoms(page); }
    else showToast(res.message, "danger");
}

// ======================== BOM 详情弹窗 ========================

/** 打开 BOM 详情弹窗。 */
async function openDetailModal(bomNo) {
    selectedBomNo = bomNo;
    document.getElementById("detailBomNo").textContent = bomNo;
    document.getElementById("detailInfo").innerHTML = '<span class="text-muted">加载中...</span>';
    document.getElementById("bomTreeBody").innerHTML = '<tr><td colspan="7" class="text-muted text-center py-4">加载中...</td></tr>';
    document.getElementById("logTableBody").innerHTML = '<tr><td colspan="4" class="text-muted text-center py-4">加载中...</td></tr>';

    // 切换到明细 Tab
    document.querySelector("[data-bs-target='#tabDetail']").click();

    bomDetailModal.show();

    // 加载详情与明细
    const res = await api.get(`/api/bom/${encodeURIComponent(bomNo)}`);
    if (!res.success) { showToast(res.message, "danger"); return; }
    const b = res.data;
    document.getElementById("detailInfo").innerHTML = `
        <div class="col-md-3"><strong>编号：</strong>${esc(b.bom_no)}</div>
        <div class="col-md-3"><strong>名称：</strong>${esc(b.bom_name)}</div>
        <div class="col-md-3"><strong>版本：</strong>${esc(b.version)}</div>
        <div class="col-md-3"><strong>状态：</strong>${esc(b.status)}</div>
    `;

    renderBomTreeTable(b.details || []);
}

/** 渲染 BOM 树形表格（支持子 BOM 展开）。 */
function renderBomTreeTable(details) {
    const tbody = document.getElementById("bomTreeBody");
    if (!details.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="text-muted text-center py-4">暂无明细</td></tr>';
        return;
    }
    tbody.innerHTML = details.map((d, idx) => {
        const hasChildren = d.is_sub_bom;
        const rowId = `bom-row-${idx}`;
        return `
            <tr id="${rowId}" class="bom-tree-row ${hasChildren ? 'sub-bom-row' : ''}" ${hasChildren ? `data-sub-bom="${esc(d.material_code)}" data-row-id="${rowId}"` : ''}>
                <td>
                    ${hasChildren ? `<span class="bom-expand-icon" id="expand-${rowId}">▶</span> ` : ''}
                    ${esc(d.material_code)}
                </td>
                <td>${esc(d.material_name)}</td>
                <td>${esc(d.position_no)}</td>
                <td>${fmtNum(d.quantity)}</td>
                <td>${esc(d.unit)}</td>
                <td>${esc(d.install_method)}</td>
                <td class="small">${esc(d.remark)}</td>
            </tr>`;
    }).join("");

    // 绑定子 BOM 点击展开
    tbody.querySelectorAll("tr.sub-bom-row").forEach(tr => {
        tr.addEventListener("click", async function (e) {
            const subBomNo = this.dataset.subBom;
            const rowId = this.dataset.rowId;
            const icon = document.getElementById(`expand-${rowId}`);
            if (!icon) return;

            // 如果已展开则折叠
            if (icon.classList.contains("expanded")) {
                collapseSubBom(rowId);
                return;
            }

            // 展开
            icon.classList.add("expanded");
            icon.textContent = "▼";

            const res = await api.get(`/api/bom/${encodeURIComponent(subBomNo)}`);
            if (!res.success || !res.data.details) {
                showToast("加载子 BOM 失败", "danger");
                return;
            }

            const childRows = res.data.details.map((d, cIdx) => {
                const childRowId = `${rowId}-c${cIdx}`;
                const hasSub = d.is_sub_bom;
                return `
                    <tr id="${childRowId}" class="bom-tree-row child-row ${hasSub ? 'sub-bom-row' : ''}"
                        ${hasSub ? `data-sub-bom="${esc(d.material_code)}" data-row-id="${childRowId}"` : ''}
                        style="display: table-row;">
                        <td>
                            ${hasSub ? `<span class="bom-expand-icon" id="expand-${childRowId}">▶</span> ` : ''}
                            ${esc(d.material_code)}
                        </td>
                        <td>${esc(d.material_name)}</td>
                        <td>${esc(d.position_no)}</td>
                        <td>${fmtNum(d.quantity)}</td>
                        <td>${esc(d.unit)}</td>
                        <td>${esc(d.install_method)}</td>
                        <td class="small">${esc(d.remark)}</td>
                    </tr>`;
            }).join("");

            this.insertAdjacentHTML("afterend", childRows);

            // 重新绑定新加入的子 BOM 行
            const nextEl = this.nextElementSibling;
            if (nextEl) bindSubBomClick(nextEl);
        });
    });
}

/** 折叠子 BOM。 */
function collapseSubBom(rowId) {
    const icon = document.getElementById(`expand-${rowId}`);
    if (icon) { icon.classList.remove("expanded"); icon.textContent = "▶"; }
    const startRow = document.getElementById(rowId);
    if (!startRow) return;
    let next = startRow.nextElementSibling;
    while (next && next.id && next.id.startsWith(rowId + "-")) {
        const toRemove = next;
        next = next.nextElementSibling;
        toRemove.remove();
    }
}

/** 递归绑定子 BOM 点击。 */
function bindSubBomClick(el) {
    if (el && el.classList.contains("sub-bom-row")) {
        el.addEventListener("click", async function (e) {
            // 触发原绑定逻辑
            const subBomNo = this.dataset.subBom;
            const rowId = this.dataset.rowId;
            const icon = document.getElementById(`expand-${rowId}`);
            if (!icon || !subBomNo) return;

            if (icon.classList.contains("expanded")) {
                collapseSubBom(rowId);
                return;
            }
            icon.classList.add("expanded");
            icon.textContent = "▼";

            const res = await api.get(`/api/bom/${encodeURIComponent(subBomNo)}`);
            if (!res.success || !res.data.details) { showToast("加载子 BOM 失败", "danger"); return; }

            const childRows = res.data.details.map((d, cIdx) => {
                const childRowId = `${rowId}-c${cIdx}`;
                const hasSub = d.is_sub_bom;
                return `
                    <tr id="${childRowId}" class="bom-tree-row child-row ${hasSub ? 'sub-bom-row' : ''}"
                        ${hasSub ? `data-sub-bom="${esc(d.material_code)}" data-row-id="${childRowId}"` : ''}>
                        <td>
                            ${hasSub ? `<span class="bom-expand-icon" id="expand-${childRowId}">▶</span> ` : ''}
                            ${esc(d.material_code)}
                        </td>
                        <td>${esc(d.material_name)}</td>
                        <td>${esc(d.position_no)}</td>
                        <td>${fmtNum(d.quantity)}</td>
                        <td>${esc(d.unit)}</td>
                        <td>${esc(d.install_method)}</td>
                        <td class="small">${esc(d.remark)}</td>
                    </tr>`;
            }).join("");

            this.insertAdjacentHTML("afterend", childRows);
            const nextEl = this.nextElementSibling;
            if (nextEl) bindSubBomClick(nextEl);
        });
    }
}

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
                <td><a href="javascript:void(0)" onclick="openDetailModal('${esc(r.bom_no)}')">${esc(r.bom_no)}</a></td>
                <td>${esc(r.bom_name)}</td>
                <td>${esc(r.version)}</td>
                <td>${esc(r.position_no)}</td>
                <td>${fmtNum(r.quantity)}</td>
                <td class="small">${esc((r.path || []).join(" → "))}</td>
            </tr>`).join("");
    }
    wrap.classList.remove("d-none");
}
