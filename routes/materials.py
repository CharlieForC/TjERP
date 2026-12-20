"""物料管理路由。"""
from flask import Blueprint, request

from config import Config
from models import db, Material, Inventory, fmt_qty
from services import material_service
from services.auth_service import api_response, require_permission, log_operation, has_permission

materials_bp = Blueprint("materials", __name__)


@materials_bp.get("")
@require_permission("materials", "read")
def list_materials():
    """物料列表（分页/搜索/排序）。"""
    keyword = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)
    sort = request.args.get("sort", "material_code")
    order = request.args.get("order", "asc")
    pagination, items = material_service.list_materials(keyword, page, per_page, sort, order)
    return api_response(True, "", {
        "items": items,
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
    })


@materials_bp.get("/search")
@require_permission("materials", "read")
def search_materials():
    """物料下拉搜索（出入库选择用），附带当前库存。"""
    keyword = request.args.get("q", "").strip()
    return api_response(True, "", material_service.search_materials(keyword))


@materials_bp.post("")
@require_permission("materials", "write")
def create_material():
    """创建物料。"""
    data = request.get_json(silent=True) or {}
    material, err = material_service.create_material(data)
    if err:
        return api_response(False, err, status=400)
    log_operation("materials", "create", f"创建物料 {material.material_code}（{material.material_name}）")
    db.session.commit()
    return api_response(True, "物料创建成功", material.to_dict())


@materials_bp.get("/<material_code>")
@require_permission("materials", "read")
def get_material(material_code):
    """物料详情。"""
    row = (db.session.query(Material, Inventory.quantity, Inventory.safety_stock)
           .outerjoin(Inventory).filter(Material.material_code == material_code).first())
    if not row:
        return api_response(False, "物料不存在", status=404)
    material, qty, safety = row
    item = material.to_dict()
    item["stock_quantity"] = float(qty or 0)
    if has_permission("inventory"):
        item["safety_stock"] = fmt_qty(safety or 0)
    return api_response(True, "", item)


@materials_bp.put("/<material_code>")
@require_permission("materials", "write")
def update_material(material_code):
    """更新物料。"""
    data = request.get_json(silent=True) or {}
    material, err = material_service.update_material(material_code, data)
    if err:
        return api_response(False, err, status=400)
    log_operation("materials", "update", f"更新物料 {material_code}")
    db.session.commit()
    return api_response(True, "物料更新成功", material.to_dict())


@materials_bp.delete("/<material_code>")
@require_permission("materials", "write")
def delete_material(material_code):
    """删除物料（校验关联数据）。"""
    ok, err = material_service.delete_material(material_code)
    if not ok:
        return api_response(False, err, status=400)
    log_operation("materials", "delete", f"删除物料 {material_code}")
    db.session.commit()
    return api_response(True, "物料已删除")