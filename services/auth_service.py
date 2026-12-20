"""认证服务：登录校验、密码管理、权限工具。"""
import functools
import json
import time
from collections import defaultdict
from datetime import datetime, timedelta

from flask import g, jsonify, request, session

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

# ============ 登录安全：限流 & 锁定 ============

# IP -> [(timestamp, success)]
_login_attempts = defaultdict(list)
# user_id -> (locked_until, fail_count)
_lockout_state = {}


def _cleanup_expired():
    """清理过期的限流和锁定记录。"""
    now = time.time()
    cutoff = now - 60
    for ip in list(_login_attempts.keys()):
        _login_attempts[ip] = [a for a in _login_attempts[ip] if a[0] > cutoff]
        if not _login_attempts[ip]:
            del _login_attempts[ip]
    for uid in list(_lockout_state.keys()):
        if _lockout_state[uid][0] < now:
            del _lockout_state[uid]


def rate_limit_check(ip):
    """检查 IP 是否超过速率限制。返回 True 表示可以继续。"""
    from config import Config
    _cleanup_expired()
    now = time.time()
    recent = [a for a in _login_attempts[ip] if a[0] > now - 60]
    return len(recent) < Config.LOGIN_RATE_LIMIT_PER_MINUTE


def record_login_attempt(ip, success):
    """记录一次登录尝试。"""
    _login_attempts[ip].append((time.time(), success))


def is_locked_out(user_id):
    """检查用户是否处于锁定状态。返回 (is_locked, remaining_seconds)。"""
    _cleanup_expired()
    if user_id in _lockout_state:
        locked_until, _ = _lockout_state[user_id]
        if time.time() < locked_until:
            return True, int(locked_until - time.time())
    return False, 0


def record_login_failure(user_id):
    """记录一次登录失败，达到阈值则锁定。"""
    from config import Config
    now = time.time()
    if user_id in _lockout_state:
        locked_until, count = _lockout_state[user_id]
        if now > locked_until:
            count = 0
    else:
        count = 0
    count += 1
    if count >= Config.LOGIN_MAX_ATTEMPTS:
        locked_until = now + Config.LOGIN_LOCKOUT_MINUTES * 60
    else:
        locked_until = 0
    _lockout_state[user_id] = (locked_until, count)


def clear_lockout(user_id):
    """登录成功后清除锁定状态。"""
    _lockout_state.pop(user_id, None)


# ============ CSRF ============

def csrf_token_valid(token):
    """校验 CSRF Token 是否与 Session 中的一致。"""
    if not token:
        return False
    session_token = session.get("csrf_token")
    if not session_token:
        return False
    return token == session_token


# ============ API 响应 & 认证 ============

def api_response(success=True, message="", data=None, status=200):
    """统一 API 返回格式。"""
    return jsonify({"success": success, "message": message, "data": data}), status


def authenticate(user_id, password):
    """校验用户编号 + 密码，成功返回用户对象，失败返回 None。"""
    user = User.query.get((user_id or "").strip())
    if not user or not user.is_active:
        return None
    from werkzeug.security import check_password_hash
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


def logout_user():
    """清除登录 Session。"""
    session.clear()


def current_user():
    """获取当前登录用户对象，未登录返回 None。"""
    user_id = session.get("user_id")
    if not user_id:
        return None
    # 仅在同一请求中复用，下一次请求重新读取权限。
    if "erp_user" not in g or g.erp_user.user_id != user_id:
        user = db.session.get(User, user_id)
        if not user or not user.is_active:
            session.clear()
            return None
        g.erp_user = user
    return g.erp_user


def _get_db_permissions():
    """从数据库实时读取当前用户的权限（而非仅信任 Session）。"""
    user = current_user()
    if not user:
        return {}
    return user.get_permissions()


def has_permission(module, action="read"):
    """检查当前用户是否具备某模块权限。始终从数据库校验，不信任 Session。"""
    perms = _get_db_permissions()
    level = perms.get(module, "hidden")
    required = "read" if action == "read" else "write"
    return LEVEL.get(level, 0) >= LEVEL.get(required, 1)


def require_permission(module, action="read"):
    """API 权限装饰器：校验登录态 + 模块权限（从 DB 实时读取）。"""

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
    from werkzeug.security import generate_password_hash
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
