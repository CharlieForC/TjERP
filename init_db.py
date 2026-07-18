"""数据库初始化脚本：建表并写入默认管理员账号。"""
import json

from werkzeug.security import generate_password_hash

from app import app
from models import db, User

# 默认角色权限模板
ROLE_PERMISSIONS = {
    "admin": {m: "write" for m in ["users", "materials", "inbound", "outbound", "inventory", "bom"]},
    "manager": {"users": "read", "materials": "write", "inbound": "write",
                "outbound": "write", "inventory": "write", "bom": "write"},
    "operator": {"users": "hidden", "materials": "write", "inbound": "write",
                 "outbound": "write", "inventory": "write", "bom": "write"},
    "viewer": {m: "read" for m in ["users", "materials", "inbound", "outbound", "inventory", "bom"]},
}


def init_db():
    """创建所有表，并插入默认管理员账号（幂等）。"""
    with app.app_context():
        db.create_all()
        if not User.query.get("admin"):
            admin = User(
                user_id="admin",
                user_name="系统管理员",
                password_hash=generate_password_hash("admin123"),
                role="admin",
                is_active=True,
                permissions=json.dumps(ROLE_PERMISSIONS["admin"], ensure_ascii=False),
            )
            db.session.add(admin)
            db.session.commit()
            print("[init_db] 默认管理员已创建：admin / admin123")
        else:
            print("[init_db] 管理员账号已存在，跳过创建")
        print("[init_db] 数据库初始化完成")


if __name__ == "__main__":
    init_db()