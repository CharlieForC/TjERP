"""BOM 服务：BOM 增删改查、Excel 粘贴解析、递归展开、物料反查、变更日志。"""
import json

from sqlalchemy import or_

from flask import current_app

from models import db, Material, BOMHeader, BOMDetail, BOMChangeLog
from services.auth_service import sanitize
from services.material_service import material_matches


def list_boms(keyword="", page=1, per_page=15):
    """BOM 分页列表，支持编号、名称和直接引用的物料搜索。"""
    query = BOMHeader.query
    if keyword:
        matching_boms = db.select(BOMDetail.bom_no).join(
            Material, BOMDetail.material_code == Material.material_code
        ).where(BOMDetail.is_sub_bom.is_(False), material_matches(keyword))
        query = query.filter(or_(
            BOMHeader.bom_no.contains(keyword, autoescape=True),
            BOMHeader.bom_name.contains(keyword, autoescape=True),
            BOMHeader.bom_no.in_(matching_boms),
        ))
    query = query.order_by(BOMHeader.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination, [b.to_dict() for b in pagination.items]


def parse_paste_text(text):
    """解析 Excel 粘贴文本为明细行列表。

    每行格式：物料编码<Tab>位置号<Tab>数量<Tab>安装方式<Tab>备注
    允许 1~5 列（数量缺省视为 1）。返回 (rows, errors)。
    rows: [{"material_code","position_no","quantity","install_method","remark","line"}]
    errors: [{"line","content","reason"}]
    """
    rows, errors = [], []
    for idx, raw_line in enumerate((text or "").splitlines(), start=1):
        line = raw_line.strip("\r\n")
        if not line.strip():
            continue
        # 优先按 Tab 分割，兼容多空格分隔
        parts = line.split("\t") if "\t" in line else [p for p in line.split("  ") if p != ""]
        parts = [p.strip() for p in parts]

        code = parts[0] if len(parts) > 0 else ""
        position_no = parts[1] if len(parts) > 1 else ""
        qty_text = parts[2] if len(parts) > 2 else "1"
        install_method = parts[3] if len(parts) > 3 else ""
        remark = parts[4] if len(parts) > 4 else ""

        if not code:
            errors.append({"line": idx, "content": line, "reason": "物料编码为空"})
            continue
        try:
            quantity = float(qty_text)
            if quantity <= 0:
                raise ValueError
        except ValueError:
            errors.append({"line": idx, "content": line, "reason": f"数量无效：{qty_text}"})
            continue

        rows.append({
            "material_code": code,
            "position_no": position_no,
            "quantity": quantity,
            "install_method": install_method,
            "remark": remark,
            "line": idx,
        })
    return rows, errors


def reference_types(rows):
    """按批确认物料和子 BOM，兼容旧版 SQLite 的参数数量限制。"""
    codes = list({row["material_code"] for row in rows})
    types = {}
    for offset in range(0, len(codes), 500):
        batch = codes[offset:offset + 500]
        for code, in db.session.query(BOMHeader.bom_no).filter(BOMHeader.bom_no.in_(batch)):
            types[code] = "bom"
        for code, in db.session.query(Material.material_code).filter(Material.material_code.in_(batch)):
            types[code] = "material"
    return types


def validate_details(bom_no, rows):
    """校验明细的存在性、重复和循环引用。"""
    validated, errors = [], []
    seen = set()
    types = reference_types(rows)
    for row in rows:
        code = row["material_code"]
        if code in seen:
            errors.append({"line": row["line"], "content": code, "reason": "明细中存在重复编码"})
            continue
        seen.add(code)

        if code == bom_no:
            errors.append({"line": row["line"], "content": code, "reason": "BOM 不能引用自身"})
            continue

        is_sub_bom = types.get(code) == "bom"
        if code not in types:
            errors.append({"line": row["line"], "content": code, "reason": f"编码 {code} 不存在（既非物料也非BOM）"})
            continue

        # 子BOM 循环引用检测
        if is_sub_bom and _has_cycle(bom_no, code):
            errors.append({"line": row["line"], "content": code, "reason": f"子BOM {code} 与当前BOM存在循环引用"})
            continue

        validated.append({**row, "is_sub_bom": is_sub_bom})
    return validated, errors


def _has_cycle(parent_no, child_no, visited=None):
    """检测将 child_no 加入 parent_no 是否产生循环引用（DFS）。"""
    if visited is None:
        visited = set()
    if child_no == parent_no:
        return True
    if child_no in visited:
        return False
    visited.add(child_no)
    for detail in BOMDetail.query.filter_by(bom_no=child_no, is_sub_bom=True).all():
        if _has_cycle(parent_no, detail.material_code, visited):
            return True
    return False


def create_bom(data, operator_id):
    """创建 BOM（主表 + 明细 + 变更日志，同一事务）。返回 (bom, errors)。"""
    bom_no = sanitize(data.get("bom_no"), 50)
    bom_name = sanitize(data.get("bom_name"), 100)
    version = sanitize(data.get("version"), 10) or "V1.0"
    if not bom_no or not bom_name:
        return None, [{"line": 0, "content": "", "reason": "BOM编号和名称不能为空"}]
    if BOMHeader.query.get(bom_no) or Material.query.get(bom_no):
        return None, [{"line": 0, "content": bom_no, "reason": f"编号 {bom_no} 已被占用"}]

    rows = data.get("details") or []
    if not rows:
        return None, [{"line": 0, "content": "", "reason": "BOM 明细不能为空"}]
    for i, row in enumerate(rows, start=1):
        row.setdefault("line", i)
    validated, errors = validate_details(bom_no, rows)
    if errors:
        return None, errors

    try:
        bom = BOMHeader(
            bom_no=bom_no,
            bom_name=bom_name,
            version=version,
            status=sanitize(data.get("status"), 20) or "draft",
            remark=sanitize(data.get("remark"), 500),
            created_by=operator_id,
        )
        db.session.add(bom)
        _save_details(bom_no, validated)
        _add_change_log(bom_no, "create", operator_id, {"details_count": len(validated)})
        db.session.commit()
        return bom, None
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return None, [{"line": 0, "content": "", "reason": f"创建失败：{exc}"}]


def update_bom(bom_no, data, operator_id):
    """更新 BOM：先删旧明细再写新明细，并记录变更日志。返回 (bom, errors)。"""
    bom = BOMHeader.query.get(bom_no)
    if not bom:
        return None, [{"line": 0, "content": bom_no, "reason": "BOM 不存在"}]

    bom_name = sanitize(data.get("bom_name"), 100)
    if not bom_name:
        return None, [{"line": 0, "content": "", "reason": "BOM名称不能为空"}]

    rows = data.get("details") or []
    if not rows:
        return None, [{"line": 0, "content": "", "reason": "BOM 明细不能为空"}]
    for i, row in enumerate(rows, start=1):
        row.setdefault("line", i)
    validated, errors = validate_details(bom_no, rows)
    if errors:
        return None, errors

    try:
        old_details = _detail_items(bom_no)
        BOMDetail.query.filter_by(bom_no=bom_no).delete()
        bom.bom_name = bom_name
        bom.version = sanitize(data.get("version"), 10) or bom.version
        bom.status = sanitize(data.get("status"), 20) or bom.status
        bom.remark = sanitize(data.get("remark"), 500)
        _save_details(bom_no, validated)
        _add_change_log(bom_no, "update", operator_id, {
            "old_details": old_details,
            "new_details_count": len(validated),
        })
        db.session.commit()
        return bom, None
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return None, [{"line": 0, "content": "", "reason": f"更新失败：{exc}"}]


def delete_bom(bom_no, operator_id):
    """删除 BOM。被其他 BOM 引用时禁止。返回 (ok, error)。"""
    bom = BOMHeader.query.get(bom_no)
    if not bom:
        return False, "BOM 不存在"
    refs = BOMDetail.query.filter_by(material_code=bom_no, is_sub_bom=True).all()
    if refs:
        parents = "、".join(sorted({r.bom_no for r in refs}))
        return False, f"该BOM被其他BOM引用（{parents}），无法删除"

    try:
        details_count = BOMDetail.query.filter_by(bom_no=bom_no).delete()
        db.session.delete(bom)
        _add_change_log(bom_no, "delete", operator_id, {"details_count": details_count})
        db.session.commit()
        return True, None
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        return False, f"删除失败：{exc}"


def _save_details(bom_no, validated):
    """批量写入 BOM 明细。"""
    for row in validated:
        db.session.add(BOMDetail(
            bom_no=bom_no,
            material_code=row["material_code"],
            position_no=sanitize(row.get("position_no"), 20),
            quantity=row["quantity"],
            install_method=sanitize(row.get("install_method"), 100),
            is_sub_bom=row["is_sub_bom"],
            remark=sanitize(row.get("remark"), 500),
        ))


def _add_change_log(bom_no, change_type, operator_id, detail):
    """写入 BOM 变更日志。"""
    db.session.add(BOMChangeLog(
        bom_no=bom_no,
        change_type=change_type,
        changed_by=operator_id,
        change_detail=json.dumps(detail, ensure_ascii=False, default=str),
    ))


def _detail_items(bom_no):
    rows = (db.session.query(BOMDetail, Material, BOMHeader.bom_name)
            .select_from(BOMDetail)
            .outerjoin(Material, Material.material_code == BOMDetail.material_code)
            .outerjoin(BOMHeader, (BOMDetail.is_sub_bom.is_(True)) &
                       (BOMHeader.bom_no == BOMDetail.material_code))
            .filter(BOMDetail.bom_no == bom_no).order_by(BOMDetail.id))
    return [detail.to_dict((material, child_name)) for detail, material, child_name in rows]


def get_bom_detail(bom_no):
    """BOM 详情（主表 + 一层明细）。子BOM 行由前端按需异步展开。"""
    bom = BOMHeader.query.get(bom_no)
    if not bom:
        return None
    data = bom.to_dict()
    data["details"] = _detail_items(bom_no)
    return data


def expand_bom(bom_no, max_depth=None):
    """递归展开 BOM 为树形结构。深度限制默认取配置 BOM_MAX_DEPTH（10）。"""
    if max_depth is None:
        max_depth = current_app.config.get("BOM_MAX_DEPTH", 10)
    bom = BOMHeader.query.get(bom_no)
    if not bom:
        return None
    return _expand_node(bom_no, 1, max_depth, set())


def _expand_node(bom_no, depth, max_depth, path):
    """递归展开单个 BOM 节点。"""
    bom = BOMHeader.query.get(bom_no)
    node = {
        "bom_no": bom_no,
        "bom_name": bom.bom_name if bom else "",
        "version": bom.version if bom else "",
        "depth": depth,
        "children": [],
    }
    if depth > max_depth or bom_no in path:
        node["truncated"] = True
        return node
    path = path | {bom_no}
    for child in _detail_items(bom_no):
        if child["is_sub_bom"]:
            sub = _expand_node(child["material_code"], depth + 1, max_depth, path)
            child["children"] = sub["children"]
            child["bom_name"] = sub["bom_name"]
        node["children"].append(child)
    return node


def reverse_search_by_keyword(keyword):
    """只反查已被引用的物料，同规格的多个编码分别保留引用路径。"""
    referenced = db.select(BOMDetail.material_code).where(BOMDetail.is_sub_bom.is_(False))
    materials = Material.query.filter(
        Material.material_code.in_(referenced), material_matches(keyword)
    ).order_by(Material.material_code)
    results = []
    for material in materials:
        for row in reverse_search(material.material_code):
            row.update(material_code=material.material_code, material_name=material.material_name,
                       spec_model=material.spec_model)
            results.append(row)
    # 保留直接输入子 BOM 编号的反查功能。
    sub_bom = db.session.get(BOMHeader, keyword)
    if sub_bom:
        for row in reverse_search(keyword):
            row.update(material_code=keyword, material_name=sub_bom.bom_name, spec_model="")
            results.append(row)
    return results


def reverse_search(material_code, max_depth=None):
    """物料反查：找出所有包含该物料/子BOM 的 BOM，并给出完整路径。

    返回 [{"bom_no","bom_name","position_no","quantity","install_method","direct","path"}]
    path 示例：["父BOM", "子BOM", "物料"]
    """
    if max_depth is None:
        max_depth = current_app.config.get("BOM_MAX_DEPTH", 10)
    results = []
    visited_pairs = set()

    def _search(code, trail, depth):
        """向上查找所有直接引用 code 的 BOM。"""
        if depth > max_depth:
            return
        refs = BOMDetail.query.filter_by(material_code=code).all()
        for ref in refs:
            key = (ref.bom_no, tuple(trail))
            if key in visited_pairs or ref.bom_no in trail:
                continue
            visited_pairs.add(key)
            header = BOMHeader.query.get(ref.bom_no)
            path = [ref.bom_no] + trail
            results.append({
                "bom_no": ref.bom_no,
                "bom_name": header.bom_name if header else "",
                "version": header.version if header else "",
                "status": header.status if header else "",
                "position_no": ref.position_no,
                "quantity": float(ref.quantity),
                "install_method": ref.install_method,
                "direct": len(trail) == 1,
                "path": path,
            })
            # 该 BOM 可能也是别人的子BOM，继续向上
            _search(ref.bom_no, path, depth + 1)

    _search(material_code, [material_code], 1)
    results.sort(key=lambda x: (not x["direct"], x["bom_no"]))
    return results


def list_change_logs(bom_no):
    """BOM 变更记录列表（倒序）。"""
    logs = (BOMChangeLog.query.filter_by(bom_no=bom_no)
            .order_by(BOMChangeLog.changed_at.desc()).all())
    return [log.to_dict() for log in logs]