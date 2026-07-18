/**
 * 库存查询页前端逻辑。
 */
document.body.dataset.permModule = "inventory";

let page = 1;
let keyword = "";
let statusFilter = "";
let flowModal, safetyModal;
let inventoryData = [];  // 缓存当前页数据，供按钮事件使用

document.addEventListener("DOMContentLoaded", () => {
    flowModal = new bootstrap.Modal(document.getElementById("flowModal"));
    safetyModal = new bootstrap.Modal(document.getElementById("safetyModal"));

    document.getElementById("btnSearch").addEventListener("click", () => {
        keyword = document.getElementById("searchInput").value.trim();
        statusFilter = document.getElementById("statusFilter").value;
        loadInventory(1);
    });
    document.getElementById("searchInput").addEventListener("keydown", e => {
        if (e.key === "Enter") {
            keyword = e.target.value.trim();
            statusFilter = document.getElementById("statusFilter").value;
            loadInventory(1);
        }
    });
    document.getElementById("statusFilter").addEventListener("change", () => {
        statusFilter = document.getElementById("statusFilter").value;
        loadInventory(1);
    });
    document.getElementById("btnExport").addEventListener("click", exportCSV);
    document.getElementById("btnSaveSafety").addEventListener("click", saveSafetyStock);

    loadInventory(1);
});

/** 加载库存列表。 */
async function loadInventory(p) {
    page = p;
    let url = `/api/inventory?page=${p}&q=${encodeURIComponent(keyword)}`;
    if (statusFilter) url += `&status=${encodeURIComponent(statusFilter)}`;
    const res = await api.get(url);
    const tbody = document.getElementById("tableBody");
    if (!res.success) { showToast(res.message, "danger"); return; }
    const { items, total, pages } = res.data;
    inventoryData = items;  // 缓存供事件使用
    document.getElementById("totalInfo").textContent = `共 ${total} 条记录`;
    if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-4">暂无数据</td></tr>';
    } else {
        tbody.innerHTML = items.map((item, idx) => `
            <tr class="${item.status === 'out' ? 'table-danger' : item.status === 'warning' ? 'table-warning' : ''}">
                <td>${esc(item.material_code)}</td>
                <td>${esc(item.material_name)}</td>
                <td>${esc(item.spec_model)}</td>
                <td class="fw-bold">${fmtNum(item.quantity)}</td>
                <td>${esc(item.storage_location)}</td>
                <td>${fmtNum(item.safety_stock)}</td>
                <td>${statusBadge(item.status)}</td>
                <td>
                    <button class="btn btn-sm btn-outline-info btn-flow" data-idx="${idx}">流水</button>
                    <button class="btn btn-sm btn-outline-secondary btn-safety" data-idx="${idx}" data-write-only>设置</button>
                </td>
            </tr>`).join("");

        // 事件委托：流水按钮
        tbody.querySelectorAll(".btn-flow").forEach(btn => {
            btn.addEventListener("click", () => {
                const item = inventoryData[parseInt(btn.dataset.idx, 10)];
                if (item) openFlow(item.material_code);
            });
        });
        // 事件委托：安全库存设置按钮
        tbody.querySelectorAll(".btn-safety").forEach(btn => {
            btn.addEventListener("click", () => {
                const item = inventoryData[parseInt(btn.dataset.idx, 10)];
                if (item) openSafety(item.material_code, item.safety_stock || "0", item.storage_location || "");
            });
        });
    }
    renderPagination("pagination", page, pages, loadInventory);
    applyPermissions();
}

/** 导出 CSV。 */
function exportCSV() {
    let url = `/api/inventory/export?q=${encodeURIComponent(keyword)}`;
    if (statusFilter) url += `&status=${encodeURIComponent(statusFilter)}`;
    window.open(url, "_blank");
}

/** 打开库存流水弹窗。 */
async function openFlow(code) {
    document.getElementById("flowMaterialCode").textContent = code;
    const timeline = document.getElementById("flowTimeline");
    timeline.innerHTML = '<div class="text-muted text-center py-4">加载中...</div>';
    flowModal.show();

    const res = await api.get(`/api/inventory/${encodeURIComponent(code)}/flow`);
    if (!res.success) { timeline.innerHTML = '<div class="text-danger text-center py-4">加载失败</div>'; return; }
    const flow = res.data;
    if (!flow.length) {
        timeline.innerHTML = '<div class="text-muted text-center py-4">暂无出入库记录</div>';
        return;
    }
    timeline.innerHTML = flow.map(f => `
        <div class="flow-item ${f.type === 'inbound' ? 'flow-inbound' : 'flow-outbound'}">
            <div class="small">
                <span class="${f.type === 'inbound' ? 'text-success' : 'text-danger'} fw-bold">
                    ${f.type === 'inbound' ? '入 库' : '出 库'} ${f.type === 'inbound' ? '+' : ''}${fmtNum(f.quantity)}
                </span>
            </div>
            <div class="small text-muted">${esc(f.time)} · ${esc(f.operator)} · 单号 ${esc(f.order_no)}</div>
            ${f.note ? `<div class="small">${esc(f.note)}</div>` : ""}
        </div>
    `).join("");
}

/** 打开安全库存设置弹窗。 */
function openSafety(code, safetyStock, location) {
    document.getElementById("safetyMaterialCode").textContent = code;
    document.getElementById("fSafetyStock").value = safetyStock || "0";
    document.getElementById("fLocation").value = location || "";
    safetyModal.show();
}

/** 保存安全库存设置。 */
async function saveSafetyStock() {
    const code = document.getElementById("safetyMaterialCode").textContent;
    const safetyStock = document.getElementById("fSafetyStock").value;
    const location = document.getElementById("fLocation").value.trim();
    const res = await api.put(`/api/inventory/${encodeURIComponent(code)}/safety-stock`, {
        safety_stock: safetyStock,
        storage_location: location,
    });
    if (res.success) {
        showToast(res.message, "success");
        safetyModal.hide();
        loadInventory(page);
    } else {
        showToast(res.message, "danger");
    }
}
