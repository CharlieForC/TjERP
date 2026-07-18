"""库存服务：入库/出库/撤销/库存查询，全部使用数据库事务。"""
from datetime import datetime

from sqlalchemy import or_

from models import db, Material, Inventory, InboundRecord, OutboundRecord
from services.auth_service import sanitize


def generate_order_no(prefix, model, field):
    """生成单号：前缀 + YYYYMMDD + 4位当日流水（按天重置）。

    在事务内调用，基于当日已有记录数 +1 生成。
    """
    today = datetime.now().strftime("%Y%m%d")
    like_pattern = f"{prefix}{today}%"
    count = model.query.filter(field.like(like_pattern)).count()
    seq = count + 1
    order_no = f"{prefix}{today}{seq:04d}"
    # 极端情况下（撤销后再生成）防御重复
    while model.query.get(order_no):
        seq += 1
        order_no = f"{prefix}{today}{seq:04d}"
    return order_no


def create_inbound(data, operator_id):
    """创建入库单并自动增加库存（同一事务）。返回 (record, error)。"""
    code = sanitize(data.get("material_code"), 50)
    material = Material.query.get(code)
    if not material:
        return None, "物料不存在"

    try:
        quantity = float(data.get("quantity"))
    except (TypeError, ValueError):
        return None, "数量必须为数字"
    if quantity <= 0:
        return None, "数量必须大于 0"

    unit_price = data.get("unit_price")
    try:
        unit_price = float(unit_price) if unit_price not in (None, "") else None
    except (TypeError, ValueError):
        return None, "单价必须为数字"

    total_amount = round(quantity * unit_price, 4) if unit_price is not None else None

    try:
        now = datetime.now()
        record = InboundRecord(
            inbound_no=generate_order_no("RK", InboundRecord, InboundRecord.inbound_no),
            material_code=code,
            inbound_time=now,
            quantity=quantity,
            unit_price=unit_price,
            total_amount=total_amount,
            purchase_source=sanitize(data.get("purchase_source"), 100),
            operator_id=operator_id,
            remark=sanitize(data.get("remark"), 500),
        )
        db.session.add(record)

        # 更新库存：不存在则新建
        inventory = Inventory.query.get(code)
        if not inventory:
            inventory = Inventory(
                material_code=code,
                quantity=0,
                storage_location=material.storage_location,
                safety_stock=0,
            )
            db.session.add(inventory)
        inventory.quantity = float(inventory.quantity or 0) + quantity
        inventory.last_inbound_time = now
        if not inventory.storage_location:
            inventory.storage_location = material.storage_location

        db.session.commit()
        return record, None
    except Exception as exc:  # noqa: BLE001 - 事务失败统一回滚
        db.session.rollback()
        return None, f"入库失败：{exc}"


def cancel_inbound(inbound_no):
    """撤销入库单（仅限当日）：删除记录并回退库存。返回 (ok, error)。"""
    record = InboundRecord.query.get(inbound_no)
    if not record:
        return False, "入库单不存在"
    if record.inbound_time.date() != datetime.now().date():
        return False, "仅允许撤销当日入库单"

    try:
        inventory = Inventory.query.get(record.material_code)
        if inventory:
            new_qty = float(inventory.quantity or 0) - float(record.quantity)
            if new_qty < 0:
                db.session.rollback()
                return False, "库存已消耗，无法撤销该入库单"
            inventory.quantity = new_qty
        db.session.delete(record)
        db.session.commit()
        return True, None
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return False, f"撤销失败：{exc}"


def list_inbound(keyword="", start_date="", end_date="", page=1, per_page=15):
    """入库记录分页查询，支持物料编码/名称模糊与日期范围筛选。"""
    query = InboundRecord.query.join(Material, InboundRecord.material_code == Material.material_code)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(
            InboundRecord.material_code.like(like),
            Material.material_name.like(like),
            InboundRecord.inbound_no.like(like),
        ))
    start = _parse_date(start_date)
    if start:
        query = query.filter(InboundRecord.inbound_time >= start)
    end = _parse_date(end_date, end_of_day=True)
    if end:
        query = query.filter(InboundRecord.inbound_time <= end)
    query = query.order_by(InboundRecord.inbound_time.desc(), InboundRecord.inbound_no.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination, [r.to_dict() for r in pagination.items]


def create_outbound(data, operator_id):
    """创建出库单并自动扣减库存（同一事务）。返回 (record, error)。"""
    code = sanitize(data.get("material_code"), 50)
    material = Material.query.get(code)
    if not material:
        return None, "物料不存在"

    try:
        quantity = float(data.get("quantity"))
    except (TypeError, ValueError):
        return None, "数量必须为数字"
    if quantity <= 0:
        return None, "数量必须大于 0"

    # 库存校验
    inventory = Inventory.query.get(code)
    current = float(inventory.quantity) if inventory else 0.0
    if current < quantity:
        return None, f"库存不足，当前库存：{current:g}"

    try:
        now = datetime.now()
        record = OutboundRecord(
            outbound_no=generate_order_no("CK", OutboundRecord, OutboundRecord.outbound_no),
            material_code=code,
            outbound_time=now,
            quantity=quantity,
            usage_purpose=sanitize(data.get("usage_purpose"), 200),
            operator_id=operator_id,
            remark=sanitize(data.get("remark"), 500),
        )
        db.session.add(record)

        inventory.quantity = current - quantity
        inventory.last_outbound_time = now

        db.session.commit()
        return record, None
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return None, f"出库失败：{exc}"


def cancel_outbound(outbound_no):
    """撤销出库单（仅限当日）：删除记录并回补库存。返回 (ok, error)。"""
    record = OutboundRecord.query.get(outbound_no)
    if not record:
        return False, "出库单不存在"
    if record.outbound_time.date() != datetime.now().date():
        return False, "仅允许撤销当日出库单"

    try:
        inventory = Inventory.query.get(record.material_code)
        if not inventory:
            material = Material.query.get(record.material_code)
            inventory = Inventory(
                material_code=record.material_code,
                quantity=0,
                storage_location=material.storage_location if material else "",
            )
            db.session.add(inventory)
        inventory.quantity = float(inventory.quantity or 0) + float(record.quantity)
        db.session.delete(record)
        db.session.commit()
        return True, None
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return False, f"撤销失败：{exc}"


def list_outbound(keyword="", start_date="", end_date="", page=1, per_page=15):
    """出库记录分页查询。"""
    query = OutboundRecord.query.join(Material, OutboundRecord.material_code == Material.material_code)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(
            OutboundRecord.material_code.like(like),
            Material.material_name.like(like),
            OutboundRecord.outbound_no.like(like),
        ))
    start = _parse_date(start_date)
    if start:
        query = query.filter(OutboundRecord.outbound_time >= start)
    end = _parse_date(end_date, end_of_day=True)
    if end:
        query = query.filter(OutboundRecord.outbound_time <= end)
    query = query.order_by(OutboundRecord.outbound_time.desc(), OutboundRecord.outbound_no.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination, [r.to_dict() for r in pagination.items]


def list_inventory(keyword="", status="", page=1, per_page=15):
    """库存总览：为所有物料生成视图（无库存记录视为 0），支持状态筛选。"""
    query = db.session.query(Material).outerjoin(Inventory, Material.material_code == Inventory.material_code)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(
            Material.material_code.like(like),
            Material.material_name.like(like),
        ))
    query = query.order_by(Material.material_code.asc())
    materials = query.all()

    items = []
    for m in materials:
        inv = Inventory.query.get(m.material_code)
        if inv:
            item = inv.to_dict()
        else:
            item = {
                "material_code": m.material_code,
                "material_name": m.material_name,
                "spec_model": m.spec_model,
                "unit": m.unit,
                "quantity": "0",
                "storage_location": m.storage_location or "",
                "safety_stock": "0",
                "status": "out",
                "last_inbound_time": "",
                "last_outbound_time": "",
                "updated_at": "",
            }
        items.append(item)

    if status in ("normal", "warning", "out"):
        items = [i for i in items if i["status"] == status]

    # 手工分页
    total = len(items)
    start_idx = (page - 1) * per_page
    return items[start_idx:start_idx + per_page], total


def update_safety_stock(material_code, safety_stock, location=None):
    """设置安全库存与存放位置。返回 (inventory, error)。"""
    if not Material.query.get(material_code):
        return None, "物料不存在"
    try:
        safety = float(safety_stock)
    except (TypeError, ValueError):
        return None, "安全库存必须为数字"
    if safety < 0:
        return None, "安全库存不能为负数"

    inventory = Inventory.query.get(material_code)
    if not inventory:
        inventory = Inventory(material_code=material_code, quantity=0)
        db.session.add(inventory)
    inventory.safety_stock = safety
    if location is not None:
        inventory.storage_location = sanitize(location, 100)
    db.session.commit()
    return inventory, None


def list_warnings(limit=10):
    """库存预警列表（库存 <= 安全库存 或 缺货）。"""
    materials = Material.query.order_by(Material.material_code.asc()).all()
    warnings = []
    for m in materials:
        inv = Inventory.query.get(m.material_code)
        qty = float(inv.quantity) if inv else 0.0
        safety = float(inv.safety_stock) if inv else 0.0
        if qty <= safety:
            warnings.append({
                "material_code": m.material_code,
                "material_name": m.material_name,
                "spec_model": m.spec_model,
                "unit": m.unit,
                "quantity": qty,
                "safety_stock": safety,
                "storage_location": (inv.storage_location if inv else m.storage_location) or "",
                "status": "out" if qty <= 0 else "warning",
            })
    return warnings[:limit] if limit else warnings


def material_flow(material_code):
    """物料库存流水：合并入出库记录按时间倒序。"""
    flow = []
    for r in InboundRecord.query.filter_by(material_code=material_code).all():
        flow.append({
            "type": "inbound",
            "order_no": r.inbound_no,
            "time": r.inbound_time.strftime("%Y-%m-%d %H:%M:%S"),
            "quantity": float(r.quantity),
            "operator": r.operator.user_name if r.operator else r.operator_id,
            "note": r.purchase_source or r.remark or "",
        })
    for r in OutboundRecord.query.filter_by(material_code=material_code).all():
        flow.append({
            "type": "outbound",
            "order_no": r.outbound_no,
            "time": r.outbound_time.strftime("%Y-%m-%d %H:%M:%S"),
            "quantity": -float(r.quantity),
            "operator": r.operator.user_name if r.operator else r.operator_id,
            "note": r.usage_purpose or r.remark or "",
        })
    flow.sort(key=lambda x: x["time"], reverse=True)
    return flow


def dashboard_stats():
    """仪表盘统计数据。"""
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    total_materials = Material.query.count()
    total_stock = db.session.query(db.func.coalesce(db.func.sum(Inventory.quantity), 0)).scalar()
    today_inbound = InboundRecord.query.filter(InboundRecord.inbound_time >= today_start).count()
    today_outbound = OutboundRecord.query.filter(OutboundRecord.outbound_time >= today_start).count()
    return {
        "total_materials": total_materials,
        "total_stock": float(total_stock or 0),
        "today_inbound": today_inbound,
        "today_outbound": today_outbound,
    }


def _parse_date(text, end_of_day=False):
    """解析 YYYY-MM-DD 日期字符串，失败返回 None。"""
    if not text:
        return None
    try:
        value = datetime.strptime(text.strip(), "%Y-%m-%d")
        if end_of_day:
            value = value.replace(hour=23, minute=59, second=59)
        return value
    except ValueError:
        return None