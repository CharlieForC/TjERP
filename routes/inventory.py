"""库存查询路由。"""
import csv
import io

from flask import Blueprint, request, Response, stream_with_context

from config import Config
from services import stock_service
from services.auth_service import api_response, require_permission, log_operation
from models import db

inventory_bp = Blueprint("inventory", __name__)


@inventory_bp.get("")
@require_permission("inventory", "read")
def list_inventory():
    """库存总览（分页/搜索/状态筛选）。"""
    keyword = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    page = max(1, request.args.get("page", 1, type=int))
    per_page = max(1, min(200, request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)))
    items, total = stock_service.list_inventory(keyword, status, page, per_page)
    pages = max(1, (total + per_page - 1) // per_page)
    return api_response(True, "", {
        "items": items,
        "total": total,
        "page": page,
        "pages": pages,
    })


@inventory_bp.get("/warning")
@require_permission("inventory", "read")
def warning_list():
    """库存预警列表（库存 <= 安全库存）。"""
    limit = request.args.get("limit", 0, type=int)
    return api_response(True, "", stock_service.list_warnings(limit))


@inventory_bp.get("/dashboard-stats")
def dashboard_stats():
    """仪表盘统计（登录即可用，供首页卡片）。"""
    from flask import session
    if "user_id" not in session:
        return api_response(False, "未登录", status=401)
    return api_response(True, "", stock_service.dashboard_stats())


@inventory_bp.get("/export")
@require_permission("inventory", "read")
def export_inventory():
    """导出当前筛选库存为 CSV（Excel 可直接打开）。"""
    keyword = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = stock_service.inventory_query(keyword, status)
    total = query.order_by(None).count()
    log_operation("inventory", "export", f"导出库存 {total} 条")
    db.session.commit()

    @stream_with_context
    def generate():
        output = io.StringIO()
        output.write("\ufeff")
        writer = csv.writer(output)
        writer.writerow(["物料编码", "物料名称", "规格型号", "库存数量", "单位",
                         "存放位置", "安全库存", "库存状态", "最后入库时间", "最后出库时间"])
        status_map = {"normal": "正常", "warning": "预警", "out": "缺货"}
        for row in query.yield_per(250):
            item = stock_service.inventory_item(row)
            writer.writerow([
                item["material_code"], item["material_name"], item["spec_model"],
                item["quantity"], item["unit"], item["storage_location"],
                item["safety_stock"], status_map[item["status"]],
                item["last_inbound_time"], item["last_outbound_time"],
            ])
            if output.tell() >= 32768:
                yield output.getvalue()
                output.seek(0)
                output.truncate()
        yield output.getvalue()

    return Response(
        generate(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=inventory.csv"},
    )


@inventory_bp.get("/<material_code>/flow")
@require_permission("inventory", "read")
def material_flow(material_code):
    """物料库存流水（入出库时间线）。"""
    page = request.args.get("page", type=int)
    if page is not None:
        page = max(1, page)
    return api_response(True, "", stock_service.material_flow(material_code, page))


@inventory_bp.put("/<material_code>/safety-stock")
@require_permission("inventory", "write")
def update_safety_stock(material_code):
    """设置安全库存与存放位置。"""
    data = request.get_json(silent=True) or {}
    inventory, err = stock_service.update_safety_stock(
        material_code, data.get("safety_stock"), data.get("storage_location"))
    if err:
        return api_response(False, err, status=400)
    log_operation("inventory", "update", f"设置物料 {material_code} 安全库存 {data.get('safety_stock')}")
    db.session.commit()
    return api_response(True, "安全库存已更新", inventory.to_dict())