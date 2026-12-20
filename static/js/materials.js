/**
 * 物料管理页前端逻辑。
 */
document.body.dataset.permModule = "materials";

let page = 1;
let keyword = "";
let sortField = "material_code";
let sortOrder = "asc";
let editingCode = null;
let materialModal;

document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("materialModal");
    materialModal = new bootstrap.Modal(modal);
    modal.addEventListener("show.bs.modal", () => {
        document.getElementById("fSpec").required = !editingCode;
        document.getElementById("specRequired").hidden = !!editingCode;
    });

    document.getElementById("btnSearch").addEventListener("click", () => {
        keyword = document.getElementById("searchInput").value.trim();
        loadMaterials(1);
    });
    document.getElementById("searchInput").addEventListener("keydown", e => {
        if (e.key === "Enter") { keyword = e.target.value.trim(); loadMaterials(1); }
    });
    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    document.getElementById("btnSaveMaterial").addEventListener("click", saveMaterial);

    document.querySelectorAll("th.sortable").forEach(th => {
        th.addEventListener("click", () => {
            const field = th.dataset.sort;
            if (sortField === field) sortOrder = sortOrder === "asc" ? "desc" : "asc";
            else { sortField = field; sortOrder = "asc"; }
            loadMaterials(1);
        });
    });

    loadMaterials(1);
});

/** 加载物料列表。 */
async function loadMaterials(p) {
    page = p;
    const res = await api.get(`/api/materials?page=${p}&q=${encodeURIComponent(keyword)}&sort=${sortField}&order=${sortOrder}`);
    const tbody = document.getElementById("tableBody");
    if (!res.success) { showToast(res.message, "danger"); return; }
    const { items, total, pages } = res.data;
    document.getElementById("totalInfo").textContent = `共 ${total} 条记录`;
    if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted py-4">暂无数据</td></tr>';
    } else {
        tbody.innerHTML = items.map(m => `
            <tr>
                <td>${esc(m.material_code)}</td>
                <td>${esc(m.material_name)}</td>
                <td>${esc(m.spec_model)}</td>
                <td>${esc(m.material_type)}</td>
                <td>${esc(m.brand)}</td>
                <td>${esc(m.storage_location)}</td>
                <td>${esc(m.unit)}</td>
                <td data-write-only>
                    <button class="btn btn-sm btn-outline-primary" onclick='openEditModal(${JSON.stringify(m.material_code)})'>编辑</button>
                    <button class="btn btn-sm btn-outline-danger" onclick='deleteMaterial(${JSON.stringify(m.material_code)})'>删除</button>
                </td>
            </tr>`).join("");
    }
    renderPagination("pagination", page, pages, loadMaterials);
    applyPermissions();
}

/** 打开新增弹窗。 */
function openAddModal() {
    editingCode = null;
    document.getElementById("materialModalTitle").textContent = "新增物料";
    document.getElementById("materialForm").reset();
    document.getElementById("fCode").disabled = false;
    materialModal.show();
}

/** 打开编辑弹窗。 */
async function openEditModal(code) {
    const res = await api.get("/api/materials/" + encodeURIComponent(code));
    if (!res.success) { showToast(res.message, "danger"); return; }
    const m = res.data;
    editingCode = code;
    document.getElementById("materialModalTitle").textContent = "编辑物料";
    document.getElementById("fCode").value = m.material_code;
    document.getElementById("fCode").disabled = true;
    document.getElementById("fName").value = m.material_name || "";
    document.getElementById("fSpec").value = m.spec_model || "";
    document.getElementById("fType").value = m.material_type || "";
    document.getElementById("fBrand").value = m.brand || "";
    document.getElementById("fLocation").value = m.storage_location || "";
    document.getElementById("fUnit").value = m.unit || "";
    document.getElementById("fRemark").value = m.remark || "";

    // 从库存表加载安全库存
    try {
        const invRes = await api.get("/api/inventory?q=" + encodeURIComponent(code));
        if (invRes.success && invRes.data.items.length) {
            const inv = invRes.data.items.find(i => i.material_code === code);
            document.getElementById("fSafetyStock").value = inv ? (inv.safety_stock || "0") : "0";
        } else {
            document.getElementById("fSafetyStock").value = "0";
        }
    } catch (e) {
        document.getElementById("fSafetyStock").value = "0";
    }

    materialModal.show();
}

/** 保存物料。 */
async function saveMaterial() {
    const data = {
        material_code: document.getElementById("fCode").value.trim(),
        material_name: document.getElementById("fName").value.trim(),
        spec_model: document.getElementById("fSpec").value.trim(),
        material_type: document.getElementById("fType").value.trim(),
        brand: document.getElementById("fBrand").value.trim(),
        storage_location: document.getElementById("fLocation").value.trim(),
        unit: document.getElementById("fUnit").value.trim(),
        safety_stock: document.getElementById("fSafetyStock").value.trim() || "0",
        remark: document.getElementById("fRemark").value.trim(),
    };
    if (!data.material_code || !data.material_name) {
        showToast("物料编码和名称不能为空", "warning");
        return;
    }
    if (!editingCode && !data.spec_model) {
        showToast("请填写规格型号", "warning");
        document.getElementById("fSpec").focus();
        return;
    }
    const res = editingCode
        ? await api.put("/api/materials/" + encodeURIComponent(editingCode), data)
        : await api.post("/api/materials", data);
    if (res.success) {
        showToast(res.message, "success");
        materialModal.hide();
        loadMaterials(page);
    } else {
        showToast(res.message, "danger");
    }
}

/** 删除物料。 */
async function deleteMaterial(code) {
    if (!await confirmAction(`确定要删除物料 ${code} 吗？存在库存或出入库记录时将无法删除。`)) return;
    const res = await api.del("/api/materials/" + encodeURIComponent(code));
    if (res.success) { showToast(res.message, "success"); loadMaterials(page); }
    else showToast(res.message, "danger");
}
