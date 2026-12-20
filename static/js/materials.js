/**
 * 物料管理页前端逻辑。
 */

let editingCode = null;
let materialModal;

document.addEventListener("DOMContentLoaded", () => {
    const modal = document.getElementById("materialModal");
    materialModal = new bootstrap.Modal(modal);
    modal.addEventListener("show.bs.modal", () => {
        document.getElementById("fSpec").required = !editingCode;
        document.getElementById("specRequired").hidden = !!editingCode;
    });

    document.getElementById("btnAdd").addEventListener("click", openAddModal);
    bindSave("btnSaveMaterial", saveMaterial);

    bindRowActions(listBody, { openEditModal, deleteMaterial });
    setupList(renderRows);
    if (writable && urlState.get("new") === "1") openAddModal();
});

function renderRows(items) {
    listBody.innerHTML = items.map(m => `
        <tr>
            <td>${esc(m.material_code)}</td>
            <td>${esc(m.material_name)}</td>
            <td>${esc(m.spec_model)}</td>
            <td>${esc(m.material_type)}</td>
            <td>${esc(m.brand)}</td>
            <td>${esc(m.storage_location)}</td>
            <td>${esc(m.unit)}</td>
            <td data-write-only>
                <button class="btn btn-sm btn-outline-primary" data-action="openEditModal" data-code="${esc(m.material_code)}">编辑</button>
                <button class="btn btn-sm btn-outline-danger" data-action="deleteMaterial" data-code="${esc(m.material_code)}">删除</button>
            </td>
        </tr>`).join("");
}

/** 打开新增弹窗。 */
function openAddModal() {
    editingCode = null;
    document.getElementById("materialModalTitle").textContent = "新增物料";
    document.getElementById("materialForm").reset();
    document.getElementById("fCode").disabled = false;
    document.getElementById("fSafetyStock").disabled = false;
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

    const safety = document.getElementById("fSafetyStock");
    safety.disabled = m.safety_stock == null;
    safety.value = m.safety_stock ?? "";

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
        safety_stock: document.getElementById("fSafetyStock").disabled ? undefined : (document.getElementById("fSafetyStock").value.trim() || "0"),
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
        loadPage(page);
    } else {
        showToast(res.message, "danger");
    }
}

/** 删除物料。 */
async function deleteMaterial(code) {
    if (!await confirmAction(`确定要删除物料 ${code} 吗？存在库存或出入库记录时将无法删除。`)) return;
    const res = await api.del("/api/materials/" + encodeURIComponent(code));
    if (res.success) { showToast(res.message, "success"); loadPage(page); }
    else showToast(res.message, "danger");
}
