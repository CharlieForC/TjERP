"""TjERP 应用主入口。"""
import os

from flask import Flask, redirect, render_template, session, url_for

from config import Config
from models import db


def create_app():
    """创建并配置 Flask 应用。"""
    app = Flask(__name__)
    app.config.from_object(Config)
    app.json.ensure_ascii = False

    # 确保 SQLite 实例目录存在
    os.makedirs(os.path.join(app.instance_path), exist_ok=True)

    db.init_app(app)

    # 注册蓝图
    from routes.auth import auth_bp
    from routes.users import users_bp
    from routes.materials import materials_bp
    from routes.inbound import inbound_bp
    from routes.outbound import outbound_bp
    from routes.inventory import inventory_bp
    from routes.bom import bom_bp

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(users_bp, url_prefix="/api/users")
    app.register_blueprint(materials_bp, url_prefix="/api/materials")
    app.register_blueprint(inbound_bp, url_prefix="/api/inbound")
    app.register_blueprint(outbound_bp, url_prefix="/api/outbound")
    app.register_blueprint(inventory_bp, url_prefix="/api/inventory")
    app.register_blueprint(bom_bp, url_prefix="/api/bom")

    # ---------------- 页面路由 ----------------
    @app.route("/")
    def index():
        """首页：未登录跳登录页，已登录跳仪表盘。"""
        if "user_id" not in session:
            return redirect(url_for("login_page"))
        return redirect(url_for("dashboard_page"))

    @app.route("/login")
    def login_page():
        """登录页。"""
        if "user_id" in session:
            return redirect(url_for("dashboard_page"))
        return render_template("login.html")

    @app.route("/dashboard")
    def dashboard_page():
        """仪表盘。"""
        return render_page("dashboard.html")

    @app.route("/users")
    def users_page():
        """用户管理页。"""
        return render_page("users.html")

    @app.route("/materials")
    def materials_page():
        """物料管理页。"""
        return render_page("materials.html")

    @app.route("/inbound")
    def inbound_page():
        """入库管理页。"""
        return render_page("inbound.html")

    @app.route("/outbound")
    def outbound_page():
        """出库管理页。"""
        return render_page("outbound.html")

    @app.route("/inventory")
    def inventory_page():
        """库存查询页。"""
        return render_page("inventory.html")

    @app.route("/bom")
    def bom_page():
        """BOM 管理页。"""
        return render_page("bom.html")

    def render_page(template):
        """统一页面渲染：校验登录态。"""
        if "user_id" not in session:
            return redirect(url_for("login_page"))
        return render_template(template)

    @app.errorhandler(404)
    def not_found(e):
        """404 统一 JSON / 重定向处理。"""
        return {"success": False, "message": "资源不存在", "data": None}, 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)