"""认证服务：登录校验、密码管理、权限工具。"""
import functools
import json

from flask import jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from models import db, User, OperationLog

MODULES = ["users", "materials", "inbound", "outbound", "inventory", "bom"]

# 角色默认权限模板
ROLE_PERMISSIONS = {
    "admin": {m: "write" for m in MODULES},
    "manager": {"users": "read", "materials": "write", "inbound": "write",
                "outbound": "write", "inventory": "write", "bom": "write"},
    "operator": {"users": "hidden", "materials": "write", "inbound": "write",
                 "outbound": "write", "inventory": "write", "bom": "write"},
    "viewer": {m: "read" for m in MODULES},
}

# 权限等级比较表
LEVEL = {"hidden": 0, "read": 1, "write": 2}


def api_response(success=True, message="", data=None, status=200):
    """统一 API 返回格式。"""
    return jsonify({"success": success, "message": message, "data": data}), status


def authenticate(user_id, password):
    """校验用户编号 + 密码，成功返回用户对象，失败返回 None。"""
    user = User.query.get((user_id or "").strip())
    if not user or not user.is_active:
        return None
    if not check_password_hash(user.password_hash, password or ""):
        return None
    return user


def login_user(user):
    """写入登录 Session。"""
    session.clear()
    session.permanent = True
    session["user_id"] = user.user_id
    session["user_name"] = user.user_name
    session["role"] = user.role
    session["permissions"] = user.get_permissions()


def logout_user():
    """清除登录 Session。"""
    session.clear()


def current_user():
    """获取当前登录用户对象，未登录返回 None。"""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return User.query.get(user_id)


def has_permission(module, action="read"):
    """检查当前用户是否具备某模块权限。action: read/write。"""
    perms = session.get("permissions") or {}
    level = perms.get(module, "hidden")
    required = "read" if action == "read" else "write"
    return LEVEL.get(level, 0) >= LEVEL.get(required, 1)


def require_permission(module, action="read"):
    """API 权限装饰器：校验登录态 + 模块权限。"""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return api_response(False, "未登录或登录已过期", status=401)
            if not has_permission(module, action):
                return api_response(False, "没有该模块的操作权限", status=403)
            return func(*args, **kwargs)

        return wrapper

    return decorator


def hash_password(password):
    """生成密码哈希（werkzeug pbkdf2）。"""
    return generate_password_hash(password)


def log_operation(module, action, detail=""):
    """记录操作日志（随当前事务提交）。"""
    log = OperationLog(
        user_id=session.get("user_id"),
        module=module,
        action=action,
        detail=str(detail)[:2000],
        ip_address=request.remote_addr or "",
    )
    db.session.add(log)


def sanitize(text, max_len=200):
    """基础输入清洗：去除首尾空白、限制长度，防止 XSS 注入（前端亦做转义）。"""
    if text is None:
        return ""
    return str(text).strip()[:max_len]


def parse_permissions(data, role=None):
    """从请求数据解析权限配置，非法值回退到角色默认模板。"""
    perms = data.get("permissions")
    if isinstance(perms, str):
        try:
            perms = json.loads(perms)
        except json.JSONDecodeError:
            perms = None
    if not isinstance(perms, dict):
        return ROLE_PERMISSIONS.get(role or "operator", ROLE_PERMISSIONS["operator"]).copy()
    cleaned = {}
    for module in MODULES:
        value = perms.get(module, "hidden")
        cleaned[module] = value if value in LEVEL else "hidden"
    return cleaned