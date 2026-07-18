"""出库管理路由。"""
from flask import Blueprint, request, session

from config import Config
from models import db, OutboundRecord
from services import stock_service
from services.auth_service import api_response, require_permission, log_operation

outbound_bp = Blueprint("outbound", __name__)


@outbound_bp.get("")
@require_permission("outbound", "read")
def list_outbound():
    """出库记录列表（分页/筛选）。"""
    keyword = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)
    pagination, items = stock_service.list_outbound(keyword, start_date, end_date, page, per_page)
    today = __import__("datetime").datetime.now().strftime("%Y-%m-%d")
    return api_response(True, "", {
        "items": items,
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
        "today": today,
    })


@outbound_bp.post("")
@require_permission("outbound", "write")
def create_outbound():
    """创建出库单（校验库存，事务内自动扣减）。"""
    data = request.get_json(silent=True) or {}
    record, err = stock_service.create_outbound(data, session.get("user_id"))
    if err:
        return api_response(False, err, status=400)
    log_operation("outbound", "create", f"出库单 {record.outbound_no}，物料 {record.material_code}，数量 {record.quantity}")
    db.session.commit()
    return api_response(True, f"出库成功，单号 {record.outbound_no}", record.to_dict())


@outbound_bp.get("/<outbound_no>")
@require_permission("outbound", "read")
def get_outbound(outbound_no):
    """出库详情。"""
    record = OutboundRecord.query.get(outbound_no)
    if not record:
        return api_response(False, "出库单不存在", status=404)
    return api_response(True, "", record.to_dict())


@outbound_bp.post("/<outbound_no>/cancel")
@require_permission("outbound", "write")
def cancel_outbound(outbound_no):
    """撤销出库单（仅限当日）。"""
    ok, err = stock_service.cancel_outbound(outbound_no)
    if not ok:
        return api_response(False, err, status=400)
    log_operation("outbound", "cancel", f"撤销出库单 {outbound_no}")
    db.session.commit()
    return api_response(True, "出库单已撤销")