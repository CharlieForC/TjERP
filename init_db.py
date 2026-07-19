"""数据库初始化脚本：建表并写入/更新默认管理员账号。"""
import json
import os
import secrets

from werkzeug.security import generate_password_hash

from app import app
from models import db, User

# 角色默认权限模板
ROLE_PERMISSIONS = {
    "admin": {m: "write" for m in ["users", "materials", "inbound", "outbound", "inventory", "bom"]},
    "manager": {"users": "read", "materials": "write", "inbound": "write",
                "outbound": "write", "inventory": "write", "bom": "write"},
    "operator": {"users": "hidden", "materials": "write", "inbound": "write",
                 "outbound": "write", "inventory": "write", "bom": "write"},
    "viewer": {m: "read" for m in ["users", "materials", "inbound", "outbound", "inventory", "bom"]},
}

BUILTIN_ADMIN_ID = "admin"


def init_db():
    """创建所有表，并初始化/更新管理员账号密码。"""
    admin_password = os.environ.get("TIANJI_ADMIN_PASSWORD")
    if not admin_password:
        admin_password = secrets.token_urlsafe(12)
        print(f"[init_db] 未设置 TIANJI_ADMIN_PASSWORD，已自动生成: {admin_password}")
    elif len(admin_password) < 8:
        print("[init_db] 错误：TIANJI_ADMIN_PASSWORD 长度至少 8 位！")
        raise SystemExit(1)

    with app.app_context():
        db.create_all()
        admin = User.query.get(BUILTIN_ADMIN_ID)
        if not admin:
            admin = User(
                user_id=BUILTIN_ADMIN_ID,
                user_name="系统管理员",
                role="admin",
                is_active=True,
                permissions=json.dumps(ROLE_PERMISSIONS["admin"], ensure_ascii=False),
            )
            db.session.add(admin)
            print("[init_db] 默认管理员已创建")
        else:
            print("[init_db] 管理员账号已存在，重置密码")
        # 每次运行都同步密码为当前 TIANJI_ADMIN_PASSWORD
        admin.password_hash = generate_password_hash(admin_password)
        db.session.commit()
        print(f"[init_db] 管理员密码: {admin_password}")
        print("[init_db] 数据库初始化完成")


if __name__ == "__main__":
    init_db()