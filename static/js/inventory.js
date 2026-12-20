/**
 * 库存查询页前端逻辑。
 */

let flowModal, safetyModal;
let inventoryData = [];  // 缓存当前页数据，供按钮事件使用

document.addEventListener("DOMContentLoaded", () => {
    flowModal = new bootstrap.Modal(document.getElementById("flowModal"));
    safetyModal = new bootstrap.Modal(document.getElementById("safetyModal"));

    document.getElementById("btnExport").addEventListener("click", exportCSV);
    bindSave("btnSaveSafety", saveSafetyStock);

    setupList(renderRows);
});

function renderRows(items) {
    inventoryData = items;
    const rights = byId("stockActions").dataset;
    listBody.innerHTML = items.map((item, idx) => {
        const params = new URLSearchParams({new: "1", material: item.material_code});
        return `<tr>
            <td>${esc(item.material_code)}</td>
            <td>${esc(item.material_name)}</td>
            <td>${esc(item.spec_model || "—")}</td>
            <td class="fw-semibold">${fmtNum(item.quantity)} ${esc(item.unit)}</td>
            <td data-label="位置">${esc(item.storage_location || "—")}</td>
            <td data-label="安全库存">${fmtNum(item.safety_stock)}</td>
            <td>${statusBadge(item.status)}</td>
            <td>
                ${rights.in === "1" ? `<a class="btn btn-sm btn-outline-primary" href="/inbound?${params}">入库</a>` : ""}
                ${rights.out === "1" && Number(item.quantity) > 0 ? `<a class="btn btn-sm btn-outline-primary" href="/outbound?${params}">出库</a>` : ""}
                <button class="btn btn-sm btn-outline-info btn-flow" data-idx="${idx}">流水</button>
                <button class="btn btn-sm btn-outline-secondary btn-safety" data-idx="${idx}" data-write-only>设置</button>
            </td>
        </tr>`;
    }).join("");
}

listBody.addEventListener("click", event => {
    const button = event.target.closest("button[data-idx]");
    if (!button) return;
    const item = inventoryData[Number(button.dataset.idx)];
    if (button.classList.contains("btn-flow")) openFlow(item.material_code);
    else openSafety(item.material_code, item.safety_stock, item.storage_location);
});

/** 导出 CSV。 */
function exportCSV() {
    window.location.assign("/api/inventory/export?" + applied);
}

/** 打开库存流水弹窗。 */
let flowRequest = 0;

async function openFlow(code, flowPage = 1) {
    const request = ++flowRequest;
    const timeline = byId("flowTimeline");
    if (flowPage === 1) {
        byId("flowMaterialCode").textContent = code;
        timeline.innerHTML = '<div class="text-muted text-center py-4">加载中...</div>';
        flowModal.show();
    }
    const res = await api.get(`/api/inventory/${encodeURIComponent(code)}/flow?page=${flowPage}`);
    if (request !== flowRequest) return;
    if (!res.success) {
        if (flowPage === 1) timeline.innerHTML = '<div class="text-danger text-center py-4">加载失败</div>';
        else showToast(res.message, "danger");
        return;
    }
    const { items: flow, has_more: hasMore } = res.data;
    if (flowPage === 1) timeline.replaceChildren();
    timeline.querySelector("button")?.remove();
    if (!flow.length && flowPage === 1) {
        timeline.innerHTML = '<div class="text-muted text-center py-4">暂无出入库记录</div>';
        return;
    }
    timeline.insertAdjacentHTML("beforeend", flow.map(f => `
        <div class="flow-item ${f.type === 'inbound' ? 'flow-inbound' : 'flow-outbound'}">
            <div class="small">
                <span class="${f.type === 'inbound' ? 'text-success' : 'text-danger'} fw-bold">
                    ${f.type === 'inbound' ? '入 库' : '出 库'} ${f.type === 'inbound' ? '+' : ''}${fmtNum(f.quantity)}
                </span>
            </div>
            <div class="small text-muted">${esc(f.time)} · ${esc(f.operator)} · 单号 ${esc(f.order_no)}</div>
            ${f.note ? `<div class="small">${esc(f.note)}</div>` : ""}
        </div>
    `).join(""));
    if (hasMore) {
        const more = document.createElement("button");
        more.className = "btn btn-light btn-sm";
        more.textContent = "加载更早流水";
        more.onclick = async () => {
            more.disabled = true;
            try { await openFlow(code, flowPage + 1); }
            finally { more.disabled = false; }
        };
        timeline.append(more);
    }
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
        loadPage(page);
    } else {
        showToast(res.message, "danger");
    }
}
