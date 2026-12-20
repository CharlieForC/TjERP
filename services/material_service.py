"""物料服务：物料增删改查与搜索。"""
from sqlalchemy import or_

from models import db, Material, Inventory, InboundRecord, OutboundRecord, BOMDetail
from services.auth_service import sanitize


def material_matches(keyword, *extra_columns):
    """各模块共用的物料检索条件。规格中的 % 和 _ 按字面匹配。"""
    columns = (Material.material_code, Material.material_name, Material.spec_model, *extra_columns)
    return or_(*(column.contains(keyword, autoescape=True) for column in columns))


def list_materials(keyword="", page=1, per_page=15, sort="material_code", order="asc"):
    """分页查询物料，支持编码/名称/规格/类型搜索与排序。"""
    query = Material.query
    if keyword:
        query = query.filter(material_matches(keyword, Material.material_type))
    sort_col = getattr(Material, sort, Material.material_code)
    query = query.order_by(sort_col.desc() if order == "desc" else sort_col.asc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination, [m.to_dict() for m in pagination.items]


def search_materials(keyword="", limit=20):
    """物料下拉搜索（编码/名称/规格模糊匹配），附带库存数量。"""
    query = Material.query
    if keyword:
        query = query.filter(material_matches(keyword)).order_by(
            (Material.material_code == keyword).desc(),
            (Material.spec_model == keyword).desc(),
        )
    materials = query.order_by(Material.material_code.asc()).limit(limit).all()
    results = []
    for m in materials:
        inv = Inventory.query.get(m.material_code)
        item = m.to_dict()
        item["stock_quantity"] = float(inv.quantity) if inv else 0.0
        results.append(item)
    return results


def create_material(data):
    """创建物料。返回 (material, error)。"""
    code = sanitize(data.get("material_code"), 50)
    name = sanitize(data.get("material_name"), 100)
    if not code or not name:
        return None, "物料编码和名称不能为空"
    spec = sanitize(data.get("spec_model"), 100)
    if not spec:
        return None, "请填写规格型号"
    if Material.query.get(code):
        return None, f"物料编码 {code} 已存在"

    material = Material(
        material_code=code,
        material_name=name,
        spec_model=spec,
        material_type=sanitize(data.get("material_type"), 50),
        brand=sanitize(data.get("brand"), 50),
        storage_location=sanitize(data.get("storage_location"), 100),
        unit=sanitize(data.get("unit"), 20),
        remark=sanitize(data.get("remark"), 500),
    )
    db.session.add(material)

    # ?????????/?? Inventory ??
    safety_stock = data.get("safety_stock")
    if safety_stock is not None:
        try:
            safety_val = float(safety_stock)
            if safety_val >= 0:
                inv = Inventory.query.get(code)
                if not inv:
                    inv = Inventory(material_code=code, quantity=0)
                    db.session.add(inv)
                inv.safety_stock = safety_val
                if not inv.storage_location:
                    inv.storage_location = material.storage_location
        except (TypeError, ValueError):
            pass  # ?????

    db.session.commit()
    return material, None


def update_material(code, data):
    """更新物料。返回 (material, error)。"""
    material = Material.query.get(code)
    if not material:
        return None, "物料不存在"
    name = sanitize(data.get("material_name"), 100)
    if not name:
        return None, "物料名称不能为空"

    material.material_name = name
    if "spec_model" in data:
        material.spec_model = sanitize(data["spec_model"], 100)
    material.material_type = sanitize(data.get("material_type"), 50)
    material.brand = sanitize(data.get("brand"), 50)
    material.storage_location = sanitize(data.get("storage_location"), 100)
    material.unit = sanitize(data.get("unit"), 20)
    material.remark = sanitize(data.get("remark"), 500)

    # ????????
    safety_stock = data.get("safety_stock")
    if safety_stock is not None:
        try:
            safety_val = float(safety_stock)
            if safety_val >= 0:
                inv = Inventory.query.get(code)
                if not inv:
                    inv = Inventory(material_code=code, quantity=0)
                    db.session.add(inv)
                    inv.storage_location = material.storage_location
                inv.safety_stock = safety_val
        except (TypeError, ValueError):
            pass

    db.session.commit()
    return material, None


def delete_material(code):
    """删除物料。存在库存/出入库记录/BOM 引用时禁止。返回 (ok, error)。"""
    material = Material.query.get(code)
    if not material:
        return False, "物料不存在"
    inv = Inventory.query.get(code)
    if inv and float(inv.quantity or 0) > 0:
        return False, "该物料存在库存，无法删除"
    if InboundRecord.query.filter_by(material_code=code).first():
        return False, "该物料存在入库记录，无法删除"
    if OutboundRecord.query.filter_by(material_code=code).first():
        return False, "该物料存在出库记录，无法删除"
    if BOMDetail.query.filter_by(material_code=code).first():
        return False, "该物料被 BOM 引用，无法删除"

    if inv:
        db.session.delete(inv)
    db.session.delete(material)
    db.session.commit()
    return True, None