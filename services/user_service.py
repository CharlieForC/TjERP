"""用户服务：用户增删改查、密码重置。"""
from sqlalchemy import or_

from models import db, User
from services.auth_service import hash_password, parse_permissions, sanitize

BUILTIN_ADMIN_ID = "admin"


def list_users(keyword="", page=1, per_page=15):
    """分页查询用户列表，支持编号/姓名/部门/岗位模糊搜索。"""
    query = User.query
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(User.user_id.like(like), User.user_name.like(like),
                                 User.department.like(like), User.position.like(like)))
    query = query.order_by(User.created_at.desc())
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination, [u.to_dict() for u in pagination.items]


def create_user(data):
    """创建用户。返回 (user, error)。"""
    user_id = sanitize(data.get("user_id"), 20)
    user_name = sanitize(data.get("user_name"), 50)
    department = sanitize(data.get("department"), 100)
    position = sanitize(data.get("position"), 100)
    password = data.get("password") or ""
    role = sanitize(data.get("role"), 20) or "operator"

    if not user_id or not user_name:
        return None, "用户编号和姓名不能为空"
    if len(password) < 6:
        return None, "密码长度至少 6 位"
    if role not in ("admin", "manager", "operator", "viewer"):
        return None, "非法角色"
    if User.query.get(user_id):
        return None, f"用户编号 {user_id} 已存在"

    user = User(
        user_id=user_id,
        user_name=user_name,
        department=department,
        position=position,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    user.set_permissions(parse_permissions(data, role))
    db.session.add(user)
    db.session.commit()
    return user, None


def update_user(user_id, data):
    """更新用户信息（姓名/角色/权限/状态）。内置管理员角色不可变更。返回 (user, error)。"""
    user = User.query.get(user_id)
    if not user:
        return None, "用户不存在"

    user_name = sanitize(data.get("user_name"), 50)
    role = sanitize(data.get("role"), 20)

    if user_name:
        user.user_name = user_name
    if data.get("department") is not None:
        user.department = sanitize(data.get("department"), 100)
    if data.get("position") is not None:
        user.position = sanitize(data.get("position"), 100)

    # 内置管理员角色不可变更
    if user_id == BUILTIN_ADMIN_ID:
        if role and role != "admin":
            return None, "内置管理员角色不可修改"
    elif role in ("admin", "manager", "operator", "viewer"):
        user.role = role

    if "permissions" in data and user_id != BUILTIN_ADMIN_ID:
        user.set_permissions(parse_permissions(data, user.role))
    if "is_active" in data:
        if user_id == BUILTIN_ADMIN_ID and not data.get("is_active"):
            return None, "内置管理员不可注销"
        user.is_active = bool(data.get("is_active"))

    # 新密码（可选）
    new_password = data.get("password") or ""
    if new_password:
        if len(new_password) < 6:
            db.session.rollback()
            return None, "密码长度至少 6 位"
        user.password_hash = hash_password(new_password)

    db.session.commit()
    return user, None


def set_active(user_id, active):
    """启用/注销用户（软删除）。返回 (user, error)。"""
    user = User.query.get(user_id)
    if not user:
        return None, "用户不存在"
    if user.user_id == BUILTIN_ADMIN_ID and not active:
        return None, "内置管理员不允许注销"
    user.is_active = active
    db.session.commit()
    return user, None


def reset_password(user_id, new_password):
    """管理员重置用户密码。返回 (user, error)。"""
    user = User.query.get(user_id)
    if not user:
        return None, "用户不存在"
    if not new_password or len(new_password) < 6:
        return None, "新密码长度至少 6 位"
    user.password_hash = hash_password(new_password)
    db.session.commit()
    return user, None


def change_password(user_id, old_password, new_password):
    """用户修改自己的密码。返回 (ok, error)。"""
    from werkzeug.security import check_password_hash

    user = User.query.get(user_id)
    if not user:
        return False, "用户不存在"
    if not check_password_hash(user.password_hash, old_password or ""):
        return False, "原密码错误"
    if not new_password or len(new_password) < 6:
        return False, "新密码长度至少 6 位"
    user.password_hash = hash_password(new_password)
    db.session.commit()
    return True, None
