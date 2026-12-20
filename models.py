"""TjERP 数据库模型定义（SQLAlchemy）。"""
import json
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
    """用户表。"""

    __tablename__ = "users"
    user_id = db.Column(db.String(20), primary_key=True)          # 用户编号
    user_name = db.Column(db.String(50), nullable=False)          # 用户姓名
    department = db.Column(db.String(100))                        # 部门
    position = db.Column(db.String(100))                          # 岗位
    password_hash = db.Column(db.String(255), nullable=False)     # 密码哈希
    role = db.Column(db.String(20), default="operator")           # admin/manager/operator/viewer
    is_active = db.Column(db.Boolean, default=True)               # 是否启用
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    permissions = db.Column(db.Text, default="{}")                # 模块权限 JSON

    def get_permissions(self):
        """返回权限字典，格式：{"materials": "write", ...}。"""
        try:
            return json.loads(self.permissions or "{}")
        except (TypeError, json.JSONDecodeError):
            return {}

    def set_permissions(self, perms):
        """保存权限字典为 JSON 字符串。"""
        self.permissions = json.dumps(perms or {}, ensure_ascii=False)

    def to_dict(self):
        """序列化为前端可用字典（不含密码）。"""
        return {
            "user_id": self.user_id,
            "user_name": self.user_name,
            "department": self.department or "",
            "position": self.position or "",
            "role": self.role,
            "is_active": self.is_active,
            "permissions": self.get_permissions(),
            "created_at": fmt_dt(self.created_at),
            "updated_at": fmt_dt(self.updated_at),
        }


class Material(db.Model):
    """物料表。"""

    __tablename__ = "materials"
    material_code = db.Column(db.String(50), primary_key=True)    # 物料编码
    material_name = db.Column(db.String(100), nullable=False)     # 物料名称
    spec_model = db.Column(db.String(100))                        # 规格型号
    material_type = db.Column(db.String(50))                      # 物料类型
    brand = db.Column(db.String(50))                              # 品牌
    storage_location = db.Column(db.String(100))                  # 存储位置
    unit = db.Column(db.String(20))                               # 单位
    remark = db.Column(db.Text)                                   # 备注
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    def to_dict(self):
        """序列化物料。"""
        return {
            "material_code": self.material_code,
            "material_name": self.material_name,
            "spec_model": self.spec_model,
            "material_type": self.material_type,
            "brand": self.brand,
            "storage_location": self.storage_location,
            "unit": self.unit,
            "remark": self.remark,
            "created_at": fmt_dt(self.created_at),
            "updated_at": fmt_dt(self.updated_at),
        }


class InboundRecord(db.Model):
    """入库记录表。"""

    __tablename__ = "inbound_records"
    inbound_no = db.Column(db.String(50), primary_key=True)       # 入库单号 RK+YYYYMMDD+4位流水
    material_code = db.Column(db.String(50), db.ForeignKey("materials.material_code"), nullable=False)
    inbound_time = db.Column(db.DateTime, default=datetime.now)   # 入库时间
    quantity = db.Column(db.Numeric(15, 3), nullable=False)       # 入库数量
    purchase_source = db.Column(db.String(100))                   # 采购途径
    unit_price = db.Column(db.Numeric(15, 4))                     # 入库单价
    total_amount = db.Column(db.Numeric(15, 4))                   # 总金额
    operator_id = db.Column(db.String(20), db.ForeignKey("users.user_id"))
    remark = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)

    material = db.relationship("Material", lazy="joined")
    operator = db.relationship("User", lazy="joined")

    def to_dict(self):
        """序列化入库记录。"""
        return {
            "inbound_no": self.inbound_no,
            "material_code": self.material_code,
            "material_name": self.material.material_name if self.material else "",
            "spec_model": self.material.spec_model if self.material else "",
            "unit": self.material.unit if self.material else "",
            "inbound_time": fmt_dt(self.inbound_time),
            "quantity": fmt_qty(self.quantity),
            "unit_price": fmt_price(self.unit_price),
            "total_amount": fmt_price(self.total_amount),
            "purchase_source": self.purchase_source,
            "operator_id": self.operator_id,
            "operator_name": self.operator.user_name if self.operator else "",
            "remark": self.remark,
        }


class OutboundRecord(db.Model):
    """出库记录表。"""

    __tablename__ = "outbound_records"
    outbound_no = db.Column(db.String(50), primary_key=True)      # 出库单号 CK+YYYYMMDD+4位流水
    material_code = db.Column(db.String(50), db.ForeignKey("materials.material_code"), nullable=False)
    outbound_time = db.Column(db.DateTime, default=datetime.now)  # 出库时间
    quantity = db.Column(db.Numeric(15, 3), nullable=False)       # 出库数量
    usage_purpose = db.Column(db.String(200))                     # 出库用途
    operator_id = db.Column(db.String(20), db.ForeignKey("users.user_id"))
    remark = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)

    material = db.relationship("Material", lazy="joined")
    operator = db.relationship("User", lazy="joined")

    def to_dict(self):
        """序列化出库记录。"""
        return {
            "outbound_no": self.outbound_no,
            "material_code": self.material_code,
            "material_name": self.material.material_name if self.material else "",
            "spec_model": self.material.spec_model if self.material else "",
            "unit": self.material.unit if self.material else "",
            "outbound_time": fmt_dt(self.outbound_time),
            "quantity": fmt_qty(self.quantity),
            "usage_purpose": self.usage_purpose,
            "operator_id": self.operator_id,
            "operator_name": self.operator.user_name if self.operator else "",
            "remark": self.remark,
        }


class Inventory(db.Model):
    """库存表。"""

    __tablename__ = "inventory"
    material_code = db.Column(db.String(50), db.ForeignKey("materials.material_code"), primary_key=True)
    quantity = db.Column(db.Numeric(15, 3), default=0)            # 当前库存数量
    storage_location = db.Column(db.String(100))                  # 实际存放位置
    last_inbound_time = db.Column(db.DateTime)                    # 最后入库时间
    last_outbound_time = db.Column(db.DateTime)                   # 最后出库时间
    safety_stock = db.Column(db.Numeric(15, 3), default=0)        # 安全库存
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    material = db.relationship("Material", lazy="joined")

    @property
    def status(self):
        """库存状态：out 缺货 / warning 预警 / normal 正常。"""
        qty = float(self.quantity or 0)
        safety = float(self.safety_stock or 0)
        if qty <= 0:
            return "out"
        if qty <= safety:
            return "warning"
        return "normal"

    def to_dict(self):
        """序列化库存（含物料信息与状态）。"""
        return {
            "material_code": self.material_code,
            "material_name": self.material.material_name if self.material else "",
            "spec_model": self.material.spec_model if self.material else "",
            "unit": self.material.unit if self.material else "",
            "quantity": fmt_qty(self.quantity),
            "storage_location": self.storage_location or (self.material.storage_location if self.material else ""),
            "safety_stock": fmt_qty(self.safety_stock),
            "status": self.status,
            "last_inbound_time": fmt_dt(self.last_inbound_time),
            "last_outbound_time": fmt_dt(self.last_outbound_time),
            "updated_at": fmt_dt(self.updated_at),
        }


class BOMHeader(db.Model):
    """BOM 主表。"""

    __tablename__ = "bom_header"
    bom_no = db.Column(db.String(50), primary_key=True)           # BOM编号
    bom_name = db.Column(db.String(100), nullable=False)          # BOM名称
    created_by = db.Column(db.String(20), db.ForeignKey("users.user_id"))
    version = db.Column(db.String(10), default="V1.0")            # 版本号
    status = db.Column(db.String(20), default="draft")            # draft/approved/obsolete
    remark = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    creator = db.relationship("User", lazy="joined")

    def to_dict(self):
        """序列化 BOM 主表。"""
        return {
            "bom_no": self.bom_no,
            "bom_name": self.bom_name,
            "created_by": self.created_by,
            "creator_name": self.creator.user_name if self.creator else "",
            "version": self.version,
            "status": self.status,
            "remark": self.remark,
            "created_at": fmt_dt(self.created_at),
            "updated_at": fmt_dt(self.updated_at),
        }


class BOMDetail(db.Model):
    """BOM 明细表。"""

    __tablename__ = "bom_detail"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    bom_no = db.Column(db.String(50), db.ForeignKey("bom_header.bom_no"), nullable=False)
    material_code = db.Column(db.String(50), nullable=False)      # 物料编码或子BOM编号
    position_no = db.Column(db.String(20))                        # 位置号
    quantity = db.Column(db.Numeric(15, 3), nullable=False)       # 数量
    install_method = db.Column(db.String(100))                    # 安装方式
    is_sub_bom = db.Column(db.Boolean, default=False)             # 是否为子BOM
    remark = db.Column(db.Text)

    def to_dict(self, references=None):
        """可使用已联查的物料与子 BOM 名称，避免每一行额外查询。"""
        if references is None:
            material = db.session.get(Material, self.material_code)
            child = db.session.get(BOMHeader, self.material_code) if self.is_sub_bom else None
            child_name = child.bom_name if child else ""
        else:
            material, child_name = references
        return {
            "id": self.id,
            "bom_no": self.bom_no,
            "material_code": self.material_code,
            "material_name": material.material_name if material else (child_name or ""),
            "spec_model": material.spec_model if material else "",
            "unit": material.unit if material else "",
            "position_no": self.position_no,
            "quantity": fmt_qty(self.quantity),
            "install_method": self.install_method,
            "is_sub_bom": bool(self.is_sub_bom),
            "remark": self.remark,
        }


class BOMChangeLog(db.Model):
    """BOM 变更记录表。"""

    __tablename__ = "bom_change_log"
    log_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    bom_no = db.Column(db.String(50), db.ForeignKey("bom_header.bom_no"), nullable=False)
    change_type = db.Column(db.String(20))                        # create/update/delete
    changed_by = db.Column(db.String(20), db.ForeignKey("users.user_id"))
    change_detail = db.Column(db.Text)                            # JSON 变更详情
    changed_at = db.Column(db.DateTime, default=datetime.now)

    changer = db.relationship("User", lazy="joined")

    def to_dict(self):
        """序列化变更记录。"""
        return {
            "log_id": self.log_id,
            "bom_no": self.bom_no,
            "change_type": self.change_type,
            "changed_by": self.changed_by,
            "changer_name": self.changer.user_name if self.changer else "",
            "change_detail": self.change_detail,
            "changed_at": fmt_dt(self.changed_at),
        }


class OperationLog(db.Model):
    """操作日志表。"""

    __tablename__ = "operation_log"
    log_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.String(20), db.ForeignKey("users.user_id"))
    module = db.Column(db.String(50))                             # 操作模块
    action = db.Column(db.String(50))                             # 操作类型
    detail = db.Column(db.Text)                                   # 操作详情
    ip_address = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.now)

    user = db.relationship("User", lazy="joined")

    def to_dict(self):
        """序列化操作日志。"""
        return {
            "log_id": self.log_id,
            "user_id": self.user_id,
            "user_name": self.user.user_name if self.user else "",
            "module": self.module,
            "action": self.action,
            "detail": self.detail,
            "ip_address": self.ip_address,
            "created_at": fmt_dt(self.created_at),
        }


def fmt_dt(value):
    """日期时间统一格式化为 YYYY-MM-DD HH:MM:SS。"""
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def fmt_qty(value):
    """数量保留 3 位小数（去除多余的 0）。"""
    if value is None:
        return ""
    return f"{float(value):.3f}".rstrip("0").rstrip(".") if float(value) % 1 else str(int(float(value)))


def fmt_price(value):
    """金额保留 4 位小数（去除多余的 0）。"""
    if value is None:
        return ""
    formatted = f"{float(value):.4f}".rstrip("0").rstrip(".")
    return formatted if formatted else "0"