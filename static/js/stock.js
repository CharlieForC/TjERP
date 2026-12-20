/** 入库与出库共用选料、校验、开单和撤销流程。 */
const incoming = moduleName === "inbound";
const actionName = incoming ? "入库" : "出库";
const modalElement = byId(moduleName + "Modal");
const stockModal = new bootstrap.Modal(modalElement);
const stockForm = byId(moduleName + "Form");
const qtyField = byId("fQuantity");
const picker = byId("materialSearch");
const saveButton = byId(incoming ? "btnSaveInbound" : "btnSaveOutbound");
let selected = null;
let saving = false;

function renderRows(items, { today }) {
    listBody.innerHTML = items.map(row => {
        const number = row[moduleName + "_no"];
        const time = row[moduleName + "_time"];
        const cancellable = time.slice(0, 10) === today;
        return `<tr>
            <td>${esc(number)}</td>
            <td>${esc(row.material_name)}<small>${esc(row.material_code)}</small></td>
            <td>${esc(row.spec_model || "—")}</td>
            <td class="small">${esc(time)}</td>
            <td class="fw-semibold">${fmtNum(row.quantity)} ${esc(row.unit)}</td>
            ${incoming ? `<td>${esc(row.unit_price || "—")}</td><td>${esc(row.total_amount || "—")}</td>
                           <td>${esc(row.purchase_source)}</td>` : `<td>${esc(row.usage_purpose)}</td>`}
            <td>${esc(row.operator_name)}</td><td>${esc(row.remark)}</td>
            <td data-write-only>${cancellable
                ? `<button class="btn btn-sm btn-outline-danger" data-cancel="${esc(number)}">撤销</button>`
                : '<span class="text-muted small" title="仅可撤销当日单据">—</span>'}</td>
        </tr>`;
    }).join("");
}

function preview() {
    const qty = qtyField.valueAsNumber;
    const enough = incoming || !selected || !(qty > selected.stock_quantity);
    const after = byId("afterStock");
    after.textContent = selected && qty > 0
        ? fmtNum(selected.stock_quantity + (incoming ? qty : -qty)) : "—";
    after.classList.toggle("text-danger", !enough);
    qtyField.setCustomValidity(enough ? "" : "出库数量超过当前库存");
    if (incoming) {
        const price = byId("fUnitPrice").valueAsNumber;
        byId("fTotalAmount").value = qty > 0 && price >= 0 ? fmtNum(qty * price) : "";
    } else {
        byId("qtyWarning").classList.toggle("d-none", enough);
    }
}

function selectMaterial(material) {
    selected = material;
    byId("mSpec").textContent = material?.spec_model || "—";
    byId("mUnit").textContent = material?.unit || "";
    byId("mStock").textContent = material ? fmtNum(material.stock_quantity) : "—";
    byId("fMaterialCode").value = material?.material_code || "";
    if (material) {
        picker.value = [material.material_code, material.material_name, material.spec_model].filter(Boolean).join(" ");
        qtyField.focus();
    }
    preview();
}

function resetStockForm() {
    stockForm.reset();
    selectMaterial(null);
    picker.focus();
}

function openStock(material = null) {
    resetStockForm();
    if (material) selectMaterial(material);
    stockModal.show();
}

async function submitStock(event) {
    event.preventDefault();
    if (saving) return;
    if (!selected) {
        showToast("请从搜索结果中选择物料", "warning");
        picker.focus();
        return;
    }
    const next = event.submitter === byId("saveNext");
    const data = {
        material_code: selected.material_code,
        quantity: qtyField.value,
        remark: byId("fRemark").value.trim(),
        ...(incoming
            ? { unit_price: byId("fUnitPrice").value || null, purchase_source: byId("fSource").value.trim() }
            : { usage_purpose: byId("fPurpose").value.trim() }),
    };
    saving = true;
    const controls = [...stockForm.elements];
    controls.forEach(field => { field.disabled = true; });
    let res;
    try {
        res = await api.post("/api/" + moduleName, data);
    } finally {
        saving = false;
        controls.forEach(field => { field.disabled = false; });
    }
    showToast(res.message, res.success ? "success" : "danger");
    if (!res.success) return;
    if (next) resetStockForm();
    else stockModal.hide();
    loadPage(1);
}

listBody.addEventListener("click", async event => {
    const button = event.target.closest("[data-cancel]");
    if (!button || button.disabled) return;
    const number = button.dataset.cancel;
    if (!await confirmAction(`确认撤销${actionName}单 ${number}？将同步回退库存数量。`)) return;
    button.disabled = true;
    const res = await api.post(`/api/${moduleName}/${encodeURIComponent(number)}/cancel`);
    showToast(res.message, res.success ? "success" : "danger");
    if (res.success) loadPage(page);
    else button.disabled = false;
});

modalElement.addEventListener("shown.bs.modal", () => (selected ? qtyField : picker).focus());
modalElement.addEventListener("hide.bs.modal", event => { if (saving) event.preventDefault(); });
stockForm.addEventListener("submit", submitStock);
stockForm.addEventListener("keydown", event => {
    if (event.isComposing || event.key !== "Enter" || event.target === picker) return;
    if (event.ctrlKey || event.metaKey) {
        event.preventDefault();
        stockForm.requestSubmit(saveButton);
    } else if (event.target.tagName === "INPUT") {
        event.preventDefault();
        const fields = [...stockForm.querySelectorAll("input:not([type=hidden]):not([readonly]), textarea")];
        fields[fields.indexOf(event.target) + 1]?.focus();
    }
});
byId("btnAdd").addEventListener("click", () => openStock());
qtyField.addEventListener("input", preview);
byId("fUnitPrice")?.addEventListener("input", preview);
bindMaterialSearch("materialSearch", "materialDropdown", "fMaterialCode", selectMaterial);
setupList(renderRows);

async function openShortcut() {
    if (!writable || urlState.get("new") !== "1") return;
    const code = urlState.get("material");
    if (!code) return openStock();
    const res = await api.get("/api/materials/" + encodeURIComponent(code));
    if (!res.success) return showToast(res.message, "danger");
    if (!modalElement.classList.contains("show")) openStock(res.data);
}
openShortcut();
