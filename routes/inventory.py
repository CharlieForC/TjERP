"""库存查询路由。"""
import csv
import io

from flask import Blueprint, request, Response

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
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)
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
    items, _ = stock_service.list_inventory(keyword, status, page=1, per_page=100000)

    output = io.StringIO()
    output.write("﻿")  # BOM，Excel 识别 UTF-8
    writer = csv.writer(output)
    writer.writerow(["物料编码", "物料名称", "规格型号", "库存数量", "单位",
                     "存放位置", "安全库存", "库存状态", "最后入库时间", "最后出库时间"])
    status_map = {"normal": "正常", "warning": "预警", "out": "缺货"}
    for item in items:
        writer.writerow([
            item["material_code"], item["material_name"], item["spec_model"],
            item["quantity"], item["unit"], item["storage_location"],
            item["safety_stock"], status_map.get(item["status"], item["status"]),
            item["last_inbound_time"], item["last_outbound_time"],
        ])
    log_operation("inventory", "export", f"导出库存 {len(items)} 条")
    db.session.commit()
    return Response(
        output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=inventory.csv"},
    )


@inventory_bp.get("/<material_code>/flow")
@require_permission("inventory", "read")
def material_flow(material_code):
    """物料库存流水（入出库时间线）。"""
    return api_response(True, "", stock_service.material_flow(material_code))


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