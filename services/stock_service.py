"""库存服务：入库/出库/撤销/库存查询，全部使用数据库事务。"""
from datetime import datetime, timedelta
from math import isfinite

from sqlalchemy import case, func, literal, union_all

from models import db, Material, Inventory, InboundRecord, OutboundRecord, User, fmt_qty, fmt_dt
from services.auth_service import sanitize
from services.material_service import material_matches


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
    if not isfinite(quantity) or quantity <= 0:
        return None, "数量必须大于 0"

    unit_price = data.get("unit_price")
    try:
        unit_price = float(unit_price) if unit_price not in (None, "") else None
    except (TypeError, ValueError):
        return None, "单价必须为数字"

    if unit_price is not None and (not isfinite(unit_price) or unit_price < 0):
        return None, "单价必须是非负数"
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
    """入库记录分页查询，支持单号、物料编码、名称、规格和日期范围筛选。"""
    query = InboundRecord.query.join(Material, InboundRecord.material_code == Material.material_code)
    if keyword:
        query = query.filter(material_matches(keyword, InboundRecord.inbound_no))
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
    if not isfinite(quantity) or quantity <= 0:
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
        query = query.filter(material_matches(keyword, OutboundRecord.outbound_no))
    start = _parse_date(start_date)
    if start:
        query = query.filter(OutboundRecord.outbound_time >= start)
    end = _parse_date(end_date, end_of_day=True)
    if end:
        query = query.filter(OutboundRecord.outbound_time <= end)
    query = query.order_by(OutboundRecord.outbound_time.desc(), OutboundRecord.outbound_no.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination, [r.to_dict() for r in pagination.items]


# 同一个左连接用于列表、导出和预警。没有库存记录的物料按零库存处理。
_QTY = func.round(func.coalesce(Inventory.quantity, 0), 3)
_SAFETY = func.round(func.coalesce(Inventory.safety_stock, 0), 3)
_OUT = _QTY <= 0
_LOW = (_QTY > 0) & (_QTY <= _SAFETY)
_STATUS = case((_OUT, "out"), (_LOW, "warning"), else_="normal")


def inventory_query(keyword="", status=""):
    query = db.session.query(
        Material.material_code, Material.material_name, Material.spec_model, Material.unit,
        _QTY.label("quantity"), _SAFETY.label("safety_stock"), _STATUS.label("status"),
        func.coalesce(func.nullif(Inventory.storage_location, ""), Material.storage_location, "").label("storage_location"),
        Inventory.last_inbound_time, Inventory.last_outbound_time, Inventory.updated_at,
    ).select_from(Material).outerjoin(Inventory, Material.material_code == Inventory.material_code)
    if keyword:
        query = query.filter(material_matches(keyword)).order_by((Material.material_code == keyword).desc())
    if status == "attention":
        query = query.filter(_OUT | _LOW)
    elif status in ("normal", "warning", "out"):
        query = query.filter(_STATUS == status)
    return query.order_by(Material.material_code)


def inventory_item(row):
    item = row._asdict()
    for key in ("quantity", "safety_stock"):
        item[key] = fmt_qty(item[key])
    for key in ("last_inbound_time", "last_outbound_time", "updated_at"):
        item[key] = fmt_dt(item[key])
    return item


def list_inventory(keyword="", status="", page=1, per_page=15):
    query = inventory_query(keyword, status)
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * per_page).limit(per_page)
    return [inventory_item(row) for row in rows], total


def update_safety_stock(material_code, safety_stock, location=None):
    """设置安全库存与存放位置。返回 (inventory, error)。"""
    if not Material.query.get(material_code):
        return None, "物料不存在"
    try:
        safety = float(safety_stock)
    except (TypeError, ValueError):
        return None, "安全库存必须为数字"
    if not isfinite(safety) or safety < 0:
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
    """保留预警 API 原有数值类型，在数据库中截取所需行。"""
    query = inventory_query(status="attention")
    if limit:
        query = query.limit(limit)
    return [dict(material_code=r.material_code, material_name=r.material_name,
                 spec_model=r.spec_model, unit=r.unit, storage_location=r.storage_location,
                 quantity=float(r.quantity), safety_stock=float(r.safety_stock), status=r.status)
            for r in query]


def material_flow(material_code, page=None, per_page=30):
    """数据库合并、排序两类流水。旧调用不指定页码时仍返回全部。"""
    def entries(model, kind, number, stamp, note):
        return db.select(
            literal(kind).label("kind"), number.label("number"), stamp.label("stamp"),
            model.quantity, func.coalesce(User.user_name, model.operator_id).label("operator"),
            func.coalesce(func.nullif(note, ""), model.remark, "").label("note")
        ).select_from(model).outerjoin(User).where(model.material_code == material_code)

    source = union_all(
        entries(InboundRecord, "inbound", InboundRecord.inbound_no, InboundRecord.inbound_time,
                InboundRecord.purchase_source),
        entries(OutboundRecord, "outbound", OutboundRecord.outbound_no, OutboundRecord.outbound_time,
                OutboundRecord.usage_purpose),
    ).subquery()
    statement = db.select(source).order_by(source.c.stamp.desc(), source.c.number.desc())
    if page is not None:
        statement = statement.offset((page - 1) * per_page).limit(per_page + 1)
    items = [
        dict(type=r.kind, order_no=r.number, time=fmt_dt(r.stamp),
             quantity=float(r.quantity) * (1 if r.kind == "inbound" else -1),
             operator=r.operator, note=r.note)
        for r in db.session.execute(statement)
    ]
    if page is not None:
        return {"items": items[:per_page], "has_more": len(items) > per_page}
    return items


def dashboard_stats():
    """兼容原有统计接口。"""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    return {
        "total_materials": Material.query.count(),
        "total_stock": float(db.session.query(func.sum(Inventory.quantity)).scalar() or 0),
        "today_inbound": InboundRecord.query.filter(InboundRecord.inbound_time >= today,
                                                    InboundRecord.inbound_time < tomorrow).count(),
        "today_outbound": OutboundRecord.query.filter(OutboundRecord.outbound_time >= today,
                                                      OutboundRecord.outbound_time < tomorrow).count(),
    }


def dashboard_overview(today, permissions):
    """首页只取可见模块的汇总和少量明细。日界线与单据时间均取服务器本地时间。"""
    start = today - timedelta(days=6)
    tomorrow = today + timedelta(days=1)
    days = {(start + timedelta(days=i)).isoformat(): {"inbound": 0, "outbound": 0} for i in range(7)}
    activity = []
    for module, model, stamp in (("inbound", InboundRecord, InboundRecord.inbound_time),
                                 ("outbound", OutboundRecord, OutboundRecord.outbound_time)):
        if not permissions(module):
            continue
        day = func.date(stamp)
        counts = db.session.query(day, func.count()).filter(stamp >= start, stamp < tomorrow).group_by(day)
        for date_key, count in counts:
            days[str(date_key)][module] = count
        if days[today.isoformat()][module]:
            records = (db.session.query(stamp, model.material_code, model.quantity,
                                        Material.material_name, Material.spec_model, User.user_name)
                       .select_from(model).outerjoin(Material).outerjoin(User)
                       .filter(stamp >= today, stamp < tomorrow).order_by(stamp.desc()).limit(6))
            for time, code, qty, name, spec, operator in records:
                activity.append(dict(time=time, code=code, name=name, spec=spec, operator=operator,
                                     module=module, quantity=fmt_qty(qty)))
    result = dict(days=days, counts=days[today.isoformat()],
                  peak=max(1, *(max(d.values()) for d in days.values())),
                  activity=sorted(activity, key=lambda r: r["time"], reverse=True)[:6])
    if permissions("inventory"):
        total, stock, out, low = (db.session.query(
            func.count(Material.material_code), func.sum(_QTY),
            func.count(case((_OUT, 1))), func.count(case((_LOW, 1))))
            .select_from(Material).outerjoin(Inventory).one())
        result.update(total=total, stock=fmt_qty(stock or 0), out=out, low=low, normal=total-out-low,
                      alerts=[inventory_item(row) for row in inventory_query(status="attention").limit(6)]
                      if out or low else [])
    elif permissions("materials"):
        result["total"] = Material.query.count()
    return result


def _parse_date(text, end_of_day=False):
    """解析 YYYY-MM-DD 日期字符串，失败返回 None。"""
    if not text:
        return None
    try:
        value = datetime.strptime(text.strip(), "%Y-%m-%d")
        if end_of_day:
            value = value.replace(hour=23, minute=59, second=59, microsecond=999999)
        return value
    except ValueError:
        return None