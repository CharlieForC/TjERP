"""入库管理路由。"""
from flask import Blueprint, request, session

from config import Config
from models import db, InboundRecord
from services import stock_service
from services.auth_service import api_response, require_permission, log_operation

inbound_bp = Blueprint("inbound", __name__)


@inbound_bp.get("")
@require_permission("inbound", "read")
def list_inbound():
    """入库记录列表（分页/筛选）。"""
    keyword = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)
    pagination, items = stock_service.list_inbound(keyword, start_date, end_date, page, per_page)
    today = __import__("datetime").datetime.now().strftime("%Y-%m-%d")
    return api_response(True, "", {
        "items": items,
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
        "today": today,
    })


@inbound_bp.post("")
@require_permission("inbound", "write")
def create_inbound():
    """创建入库单（事务内自动更新库存）。"""
    data = request.get_json(silent=True) or {}
    record, err = stock_service.create_inbound(data, session.get("user_id"))
    if err:
        return api_response(False, err, status=400)
    log_operation("inbound", "create", f"入库单 {record.inbound_no}，物料 {record.material_code}，数量 {record.quantity}")
    db.session.commit()
    return api_response(True, f"入库成功，单号 {record.inbound_no}", record.to_dict())


@inbound_bp.get("/<inbound_no>")
@require_permission("inbound", "read")
def get_inbound(inbound_no):
    """入库详情。"""
    record = InboundRecord.query.get(inbound_no)
    if not record:
        return api_response(False, "入库单不存在", status=404)
    return api_response(True, "", record.to_dict())


@inbound_bp.post("/<inbound_no>/cancel")
@require_permission("inbound", "write")
def cancel_inbound(inbound_no):
    """撤销入库单（仅限当日）。"""
    ok, err = stock_service.cancel_inbound(inbound_no)
    if not ok:
        return api_response(False, err, status=400)
    log_operation("inbound", "cancel", f"撤销入库单 {inbound_no}")
    db.session.commit()
    return api_response(True, "入库单已撤销")