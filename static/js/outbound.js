/**
 * 出库管理页前端逻辑。
 */
document.body.dataset.permModule = "outbound";

let page = 1;
let keyword = "";
let startDate = "";
let endDate = "";
let selectedMaterial = null;
let outboundModal;

document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("outboundModal");
    outboundModal = new bootstrap.Modal(modal);
    modal.addEventListener("shown.bs.modal", () => document.getElementById("materialSearch").focus());

    const today = new Date().toISOString().slice(0, 10);
    document.getElementById("startDate").value = today;
    document.getElementById("endDate").value = today;

    document.getElementById("btnSearch").addEventListener("click", () => {
        keyword = document.getElementById("searchInput").value.trim();
        startDate = document.getElementById("startDate").value;
        endDate = document.getElementById("endDate").value;
        loadOutbound(1);
    });
    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    document.getElementById("btnSaveOutbound").addEventListener("click", saveOutbound);

    // 数量变动时校验库存
    document.getElementById("fQuantity").addEventListener("input", validateQty);

    // 绑定物料搜索
    bindMaterialSearch("materialSearch", "materialDropdown", "fMaterialCode", onMaterialSelected);

    loadOutbound(1);
});

/** 加载出库记录列表。 */
async function loadOutbound(p) {
    page = p;
    let url = `/api/outbound?page=${p}&q=${encodeURIComponent(keyword)}`;
    if (startDate) url += `&start_date=${startDate}`;
    if (endDate) url += `&end_date=${endDate}`;
    const res = await api.get(url);
    const tbody = document.getElementById("tableBody");
    if (!res.success) { showToast(res.message, "danger"); return; }
    const { items, total, pages } = res.data;
    document.getElementById("totalInfo").textContent = `共 ${total} 条记录`;
    if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted py-4">暂无数据</td></tr>';
    } else {
        tbody.innerHTML = items.map(r => `
            <tr>
                <td>${esc(r.outbound_no)}</td>
                <td>${esc(r.material_code)}</td>
                <td>${esc(r.material_name)}</td>
                <td>${esc(r.spec_model || "-")}</td>
                <td class="small">${esc(r.outbound_time)}</td>
                <td>${fmtNum(r.quantity)}</td>
                <td>${esc(r.usage_purpose)}</td>
                <td>${esc(r.operator_name)}</td>
                <td data-write-only>
                    <button class="btn btn-sm btn-outline-danger" onclick="cancelOutbound('${esc(r.outbound_no)}', '${esc(r.outbound_time)}')">撤销</button>
                </td>
            </tr>`).join("");
    }
    renderPagination("pagination", page, pages, loadOutbound);
    applyPermissions();
}

/** 物料选中回调。 */
function onMaterialSelected(m) {
    selectedMaterial = m;
    document.getElementById("mSpec").textContent = m?.spec_model || "-";
    document.getElementById("mUnit").textContent = m?.unit || "-";
    document.getElementById("mStock").textContent = m ? fmtNum(m.stock_quantity) : "-";
    validateQty();
}

/** 校验出库数量不超过当前库存。 */
function validateQty() {
    const qty = parseFloat(document.getElementById("fQuantity").value) || 0;
    const stock = selectedMaterial ? selectedMaterial.stock_quantity : 0;
    const warning = document.getElementById("qtyWarning");
    if (selectedMaterial && qty > stock) {
        warning.classList.remove("d-none");
    } else {
        warning.classList.add("d-none");
    }
}

/** 打开新增出库弹窗。 */
function openAddModal() {
    selectedMaterial = null;
    document.getElementById("outboundForm").reset();
    document.getElementById("materialSearch").value = "";
    document.getElementById("fMaterialCode").value = "";
    document.getElementById("mSpec").textContent = "-";
    document.getElementById("mUnit").textContent = "-";
    document.getElementById("mStock").textContent = "-";
    document.getElementById("qtyWarning").classList.add("d-none");
    document.getElementById("fQuantity").value = "";
    outboundModal.show();
}

/** 保存出库单。 */
async function saveOutbound() {
    const data = {
        material_code: document.getElementById("fMaterialCode").value.trim(),
        quantity: document.getElementById("fQuantity").value,
        usage_purpose: document.getElementById("fPurpose").value.trim(),
        remark: document.getElementById("fRemark").value.trim(),
    };
    if (!data.material_code) { showToast("请选择物料", "warning"); return; }
    if (!data.quantity || parseFloat(data.quantity) <= 0) {
        showToast("数量必须大于0", "warning"); return;
    }
    if (selectedMaterial && parseFloat(data.quantity) > selectedMaterial.stock_quantity) {
        showToast("出库数量超过当前库存，无法出库", "warning"); return;
    }
    const res = await api.post("/api/outbound", data);
    if (res.success) {
        showToast(res.message, "success");
        outboundModal.hide();
        loadOutbound(page);
    } else {
        showToast(res.message, "danger");
    }
}

/** 撤销出库单（仅限当日）。 */
async function cancelOutbound(outboundNo, outboundTime) {
    if (!await confirmAction(`确定要撤销出库单 ${outboundNo} 吗？（仅限当日出库单）`)) return;
    const res = await api.post(`/api/outbound/${encodeURIComponent(outboundNo)}/cancel`);
    if (res.success) { showToast(res.message, "success"); loadOutbound(page); }
    else showToast(res.message, "danger");
}
