"""用户管理路由（users 模块权限控制）。"""
from flask import Blueprint, request

from config import Config
from services import user_service
from services.auth_service import api_response, require_permission, log_operation
from models import db

users_bp = Blueprint("users", __name__)


@users_bp.get("")
@require_permission("users", "read")
def list_users():
    """用户列表（分页 + 搜索）。"""
    keyword = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", Config.DEFAULT_PAGE_SIZE, type=int)
    pagination, items = user_service.list_users(keyword, page, per_page)
    return api_response(True, "", {
        "items": items,
        "total": pagination.total,
        "page": page,
        "pages": pagination.pages,
    })


@users_bp.post("")
@require_permission("users", "write")
def create_user():
    """创建用户。"""
    data = request.get_json(silent=True) or {}
    user, err = user_service.create_user(data)
    if err:
        return api_response(False, err, status=400)
    log_operation("users", "create", f"创建用户 {user.user_id}（{user.user_name}）")
    db.session.commit()
    return api_response(True, "用户创建成功", user.to_dict())


@users_bp.get("/<user_id>")
@require_permission("users", "read")
def get_user(user_id):
    """用户详情。"""
    from models import User
    user = User.query.get(user_id)
    if not user:
        return api_response(False, "用户不存在", status=404)
    return api_response(True, "", user.to_dict())


@users_bp.put("/<user_id>")
@require_permission("users", "write")
def update_user(user_id):
    """更新用户信息。"""
    data = request.get_json(silent=True) or {}
    user, err = user_service.update_user(user_id, data)
    if err:
        return api_response(False, err, status=400)
    log_operation("users", "update", f"更新用户 {user_id}")
    db.session.commit()
    return api_response(True, "用户更新成功", user.to_dict())


@users_bp.delete("/<user_id>")
@require_permission("users", "write")
def delete_user(user_id):
    """注销用户（软删除）。"""
    user, err = user_service.set_active(user_id, False)
    if err:
        return api_response(False, err, status=400)
    log_operation("users", "deactivate", f"注销用户 {user_id}")
    db.session.commit()
    return api_response(True, "用户已注销", user.to_dict())


@users_bp.post("/<user_id>/toggle-active")
@require_permission("users", "write")
def toggle_active(user_id):
    """启用/注销切换。"""
    from models import User
    target = User.query.get(user_id)
    if not target:
        return api_response(False, "用户不存在", status=404)
    user, err = user_service.set_active(user_id, not target.is_active)
    if err:
        return api_response(False, err, status=400)
    action = "启用" if user.is_active else "注销"
    log_operation("users", "toggle_active", f"{action}用户 {user_id}")
    db.session.commit()
    return api_response(True, f"用户已{action}", user.to_dict())


@users_bp.post("/<user_id>/reset-password")
@require_permission("users", "write")
def reset_password(user_id):
    """重置用户密码。"""
    data = request.get_json(silent=True) or {}
    user, err = user_service.reset_password(user_id, data.get("new_password"))
    if err:
        return api_response(False, err, status=400)
    log_operation("users", "reset_password", f"重置用户 {user_id} 密码")
    db.session.commit()
    return api_response(True, "密码已重置")