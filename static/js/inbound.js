/**
 * 入库管理页前端逻辑。
 */
document.body.dataset.permModule = "inbound";

let page = 1;
let keyword = "";
let startDate = "";
let endDate = "";
let selectedMaterial = null;
let inboundModal;

document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("inboundModal");
    inboundModal = new bootstrap.Modal(modal);
    modal.addEventListener("shown.bs.modal", () => document.getElementById("materialSearch").focus());

    // 初始化日期为今日
    const today = new Date().toISOString().slice(0, 10);
    document.getElementById("startDate").value = today;
    document.getElementById("endDate").value = today;

    document.getElementById("btnSearch").addEventListener("click", () => {
        keyword = document.getElementById("searchInput").value.trim();
        startDate = document.getElementById("startDate").value;
        endDate = document.getElementById("endDate").value;
        loadInbound(1);
    });
    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    document.getElementById("btnSaveInbound").addEventListener("click", saveInbound);

    // 根据数量×单价自动计算总价
    document.getElementById("fQuantity").addEventListener("input", calcTotal);
    document.getElementById("fUnitPrice").addEventListener("input", calcTotal);

    // 绑定物料搜索
    bindMaterialSearch("materialSearch", "materialDropdown", "fMaterialCode", onMaterialSelected);

    loadInbound(1);
});

/** 加载入库记录列表。 */
async function loadInbound(p) {
    page = p;
    let url = `/api/inbound?page=${p}&q=${encodeURIComponent(keyword)}`;
    if (startDate) url += `&start_date=${startDate}`;
    if (endDate) url += `&end_date=${endDate}`;
    const res = await api.get(url);
    const tbody = document.getElementById("tableBody");
    if (!res.success) { showToast(res.message, "danger"); return; }
    const { items, total, pages } = res.data;
    document.getElementById("totalInfo").textContent = `共 ${total} 条记录`;
    if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="11" class="text-center text-muted py-4">暂无数据</td></tr>';
    } else {
        tbody.innerHTML = items.map(r => `
            <tr>
                <td>${esc(r.inbound_no)}</td>
                <td>${esc(r.material_code)}</td>
                <td>${esc(r.material_name)}</td>
                <td>${esc(r.spec_model || "-")}</td>
                <td class="small">${esc(r.inbound_time)}</td>
                <td>${fmtNum(r.quantity)}</td>
                <td>${fmtNum(r.unit_price)}</td>
                <td>${fmtNum(r.total_amount)}</td>
                <td>${esc(r.purchase_source)}</td>
                <td>${esc(r.operator_name)}</td>
                <td data-write-only>
                    <button class="btn btn-sm btn-outline-danger" onclick="cancelInbound('${esc(r.inbound_no)}', '${esc(r.inbound_time)}')">撤销</button>
                </td>
            </tr>`).join("");
    }
    renderPagination("pagination", page, pages, loadInbound);
    applyPermissions();
}

/** 物料选中回调。 */
function onMaterialSelected(m) {
    selectedMaterial = m;
    document.getElementById("mSpec").textContent = m?.spec_model || "-";
    document.getElementById("mUnit").textContent = m?.unit || "-";
    calcTotal();
}

/** 自动计算总价。 */
function calcTotal() {
    const qty = parseFloat(document.getElementById("fQuantity").value) || 0;
    const price = parseFloat(document.getElementById("fUnitPrice").value) || 0;
    const total = qty * price;
    document.getElementById("fTotalAmount").value = total ? fmtNum(total) : "";
}

/** 打开新增入库弹窗。 */
function openAddModal() {
    selectedMaterial = null;
    document.getElementById("inboundForm").reset();
    document.getElementById("materialSearch").value = "";
    document.getElementById("fMaterialCode").value = "";
    document.getElementById("mSpec").textContent = "-";
    document.getElementById("mUnit").textContent = "-";
    document.getElementById("fTotalAmount").value = "";
    document.getElementById("fQuantity").value = "";
    document.getElementById("fUnitPrice").value = "";
    inboundModal.show();
}

/** 保存入库单。 */
async function saveInbound() {
    const data = {
        material_code: document.getElementById("fMaterialCode").value.trim(),
        quantity: document.getElementById("fQuantity").value,
        unit_price: document.getElementById("fUnitPrice").value || null,
        purchase_source: document.getElementById("fSource").value.trim(),
        remark: document.getElementById("fRemark").value.trim(),
    };
    if (!data.material_code) { showToast("请选择物料", "warning"); return; }
    if (!data.quantity || parseFloat(data.quantity) <= 0) {
        showToast("数量必须大于0", "warning"); return;
    }
    const res = await api.post("/api/inbound", data);
    if (res.success) {
        showToast(res.message, "success");
        inboundModal.hide();
        loadInbound(page);
    } else {
        showToast(res.message, "danger");
    }
}

/** 撤销入库单（仅限当日）。 */
async function cancelInbound(inboundNo, inboundTime) {
    if (!await confirmAction(`确定要撤销入库单 ${inboundNo} 吗？（仅限当日入库单）`)) return;
    const res = await api.post(`/api/inbound/${encodeURIComponent(inboundNo)}/cancel`);
    if (res.success) { showToast(res.message, "success"); loadInbound(page); }
    else showToast(res.message, "danger");
}
