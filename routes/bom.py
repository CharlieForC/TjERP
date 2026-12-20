"""BOM 管理路由。"""
from flask import Blueprint, request, session

from config import Config
from models import db, BOMHeader
from services import bom_service
from services.auth_service import api_response, require_permission, log_operation

bom_bp = Blueprint("bom", __name__)


@bom_bp.get("")
@require_permission("bom", "read")
def list_boms():
    """BOM 列表（分页/搜索）。"""
    keyword = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)
    pagination, items = bom_service.list_boms(keyword, page, per_page)
    return api_response(True, "", {
        "items": items,
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
    })


@bom_bp.post("/parse")
@require_permission("bom", "read")
def parse_paste():
    """解析 Excel 粘贴文本，返回预览行与错误（不落库）。"""
    data = request.get_json(silent=True) or {}
    rows, errors = bom_service.parse_paste_text(data.get("text", ""))
    # 标记每行的类型与存在性，供前端预览
    from models import Material
    for row in rows:
        code = row["material_code"]
        if Material.query.get(code):
            row["row_type"] = "material"
            row["is_sub_bom"] = False
        elif BOMHeader.query.get(code):
            row["row_type"] = "bom"
            row["is_sub_bom"] = True
        else:
            row["row_type"] = "unknown"
            row["is_sub_bom"] = False
    return api_response(True, "", {"rows": rows, "errors": errors})


@bom_bp.post("")
@require_permission("bom", "write")
def create_bom():
    """创建 BOM（明细 + 变更日志，同一事务）。"""
    data = request.get_json(silent=True) or {}
    # 支持直接传 paste_text，后端统一解析
    if data.get("paste_text") and not data.get("details"):
        rows, parse_errors = bom_service.parse_paste_text(data["paste_text"])
        if parse_errors:
            return api_response(False, "粘贴内容存在错误，请修正后再提交", {"errors": parse_errors}, 400)
        data["details"] = rows
    bom, errors = bom_service.create_bom(data, session.get("user_id"))
    if errors:
        first = errors[0]["reason"] if errors else "创建失败"
        return api_response(False, first, {"errors": errors}, 400)
    log_operation("bom", "create", f"创建BOM {bom.bom_no}（{bom.bom_name}）")
    db.session.commit()
    return api_response(True, "BOM 创建成功", bom.to_dict())


@bom_bp.get("/reverse-search")
@require_permission("bom", "read")
def reverse_search():
    """q 按编码、名称或规格检索，material_code 保留精确反查。"""
    keyword = request.args.get("q", "").strip()
    if keyword:
        return api_response(True, "", bom_service.reverse_search_by_keyword(keyword))
    material_code = request.args.get("material_code", "").strip()
    if not material_code:
        return api_response(False, "请输入物料编码、名称或规格型号", status=400)
    return api_response(True, "", bom_service.reverse_search(material_code))


@bom_bp.get("/<bom_no>")
@require_permission("bom", "read")
def get_bom(bom_no):
    """BOM 详情（含一层明细）。"""
    data = bom_service.get_bom_detail(bom_no)
    if not data:
        return api_response(False, "BOM 不存在", status=404)
    return api_response(True, "", data)


@bom_bp.put("/<bom_no>")
@require_permission("bom", "write")
def update_bom(bom_no):
    """更新 BOM（重建明细 + 变更日志）。"""
    data = request.get_json(silent=True) or {}
    if data.get("paste_text") and not data.get("details"):
        rows, parse_errors = bom_service.parse_paste_text(data["paste_text"])
        if parse_errors:
            return api_response(False, "粘贴内容存在错误，请修正后再提交", {"errors": parse_errors}, 400)
        data["details"] = rows
    bom, errors = bom_service.update_bom(bom_no, data, session.get("user_id"))
    if errors:
        first = errors[0]["reason"] if errors else "更新失败"
        return api_response(False, first, {"errors": errors}, 400)
    log_operation("bom", "update", f"更新BOM {bom_no}")
    db.session.commit()
    return api_response(True, "BOM 更新成功", bom.to_dict())


@bom_bp.delete("/<bom_no>")
@require_permission("bom", "write")
def delete_bom(bom_no):
    """删除 BOM（校验引用关系）。"""
    ok, err = bom_service.delete_bom(bom_no, session.get("user_id"))
    if not ok:
        return api_response(False, err, status=400)
    log_operation("bom", "delete", f"删除BOM {bom_no}")
    db.session.commit()
    return api_response(True, "BOM 已删除")


@bom_bp.get("/<bom_no>/expand")
@require_permission("bom", "read")
def expand_bom(bom_no):
    """递归展开 BOM 为树形结构。"""
    tree = bom_service.expand_bom(bom_no)
    if not tree:
        return api_response(False, "BOM 不存在", status=404)
    return api_response(True, "", tree)


@bom_bp.get("/<bom_no>/logs")
@require_permission("bom", "read")
def bom_logs(bom_no):
    """BOM 变更记录。"""
    return api_response(True, "", bom_service.list_change_logs(bom_no))