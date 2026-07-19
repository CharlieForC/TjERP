"""认证路由：登录/登出/当前用户/修改密码。"""
from flask import Blueprint, request, session

from models import User
from services.auth_service import (
    api_response, authenticate, login_user, logout_user, log_operation,
    rate_limit_check, record_login_attempt, record_login_failure,
    clear_lockout, is_locked_out,
)
from services import user_service

auth_bp = Blueprint("auth", __name__)


@auth_bp.post("/login")
def login():
    """登录：校验用户编号 + 密码（含限流与锁定保护）。"""
    data = request.get_json(silent=True) or {}
    user_id = (data.get("user_id") or "").strip()
    password = data.get("password") or ""

    if not user_id or not password:
        return api_response(False, "请输入用户编号和密码", status=400)

    client_ip = request.remote_addr or "0.0.0.0"

    # 速率限制检查
    if not rate_limit_check(client_ip):
        return api_response(False, "尝试过于频繁，请稍后再试", status=429)

    # 账户锁定检查
    locked, remaining = is_locked_out(user_id)
    if locked:
        return api_response(
            False, f"账户已被锁定，请 {remaining} 秒后重试", status=423
        )

    user = authenticate(user_id, password)

    if not user:
        record_login_attempt(client_ip, False)
        record_login_failure(user_id)
        return api_response(False, "用户编号或密码错误，或账号已停用", status=401)

    record_login_attempt(client_ip, True)
    clear_lockout(user_id)
    login_user(user)
    log_operation("auth", "login", f"用户 {user.user_id} 登录")
    from models import db
    db.session.commit()
    return api_response(True, "登录成功", {
        "user_id": user.user_id,
        "user_name": user.user_name,
        "role": user.role,
        "permissions": user.get_permissions(),
    })


@auth_bp.post("/logout")
def logout():
    """登出。"""
    if "user_id" in session:
        log_operation("auth", "logout", f"用户 {session.get('user_id')} 登出")
        from models import db
        db.session.commit()
    logout_user()
    return api_response(True, "已退出登录")


@auth_bp.get("/me")
def me():
    """获取当前登录用户信息（从数据库实时读取，确保权限信息最新）。"""
    user = User.query.get(session.get("user_id"))
    if not user:
        return api_response(False, "未登录", status=401)
    return api_response(True, "", user.to_dict())


@auth_bp.post("/change-password")
def change_password():
    """修改自己的密码。"""
    if "user_id" not in session:
        return api_response(False, "未登录", status=401)
    data = request.get_json(silent=True) or {}
    ok, err = user_service.change_password(
        session["user_id"],
        data.get("old_password"),
        data.get("new_password"),
    )
    if not ok:
        return api_response(False, err, status=400)
    log_operation("auth", "change_password", f"用户 {session['user_id']} 修改密码")
    from models import db
    db.session.commit()
    return api_response(True, "密码修改成功")
