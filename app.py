"""TjERP 应用主入口。"""
import os
import secrets
from datetime import date

from flask import Flask, redirect, render_template, request, session, url_for, jsonify

from config import Config
from models import db
from services.auth_service import current_user, has_permission, csrf_token_valid

# 启动时校验关键配置
Config.validate()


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

    # ============ 安全中间件 ============

    @app.before_request
    def security_middleware():
        """每个请求执行的安全检查。"""
        # 仅对 API 路由启用 CSRF 检查
        if request.path.startswith("/api/") and request.method in ("POST", "PUT", "DELETE"):
            # 登录 / 登出不需要 CSRF
            if request.path not in ("/api/auth/login", "/api/auth/logout"):
                csrf_header = request.headers.get("X-CSRF-Token", "")
                csrf_cookie = request.cookies.get("csrf_token", "")
                if not csrf_token_valid(csrf_header or csrf_cookie):
                    return jsonify({"success": False, "message": "CSRF 验证失败", "data": None}), 403

    @app.after_request
    def security_headers(response):
        """添加安全响应头。"""
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        if request.endpoint == "static":
            # 允许浏览器使用 ETag 复用未变化的本地资源。
            response.headers["Cache-Control"] = "public, no-cache"
        else:
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"
        # 不暴露服务器版本
        response.headers.pop("Server", None)
        return response

    @app.route("/api/csrf-token")
    def get_csrf_token():
        """返回当前 Session 的 CSRF Token。"""
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        resp = jsonify({"success": True, "data": {"token": session["csrf_token"]}})
        resp.set_cookie(
            "csrf_token", session["csrf_token"],
            httponly=False,  # JS 需要读取
            samesite="Strict",
            secure=False,    # 本地开发无 HTTPS
            max_age=app.config["CSRF_TOKEN_EXPIRY"],
        )
        return resp

    # 模板全局注入 has_permission，用于服务端条件渲染导航菜单
    @app.context_processor
    def inject_permissions():
        return {"has_perm": has_permission}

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

    # 模板 → 模块名 映射（dashboard 无需模块权限）
    _MODULE_FOR_TEMPLATE = {
        "users.html": "users", "materials.html": "materials",
        "inbound.html": "inbound", "outbound.html": "outbound",
        "inventory.html": "inventory", "bom.html": "bom",
    }

    def render_page(template):
        """统一页面渲染：校验登录态 + 模块权限。"""
        user = current_user()
        if not user:
            return redirect(url_for("login_page"))
        module = _MODULE_FOR_TEMPLATE.get(template)
        denied = module and not has_permission(module)
        if denied:
            module, template = None, "dashboard.html"
        today = date.today()
        context = dict(user=user, module=module or "dashboard", today=today, denied=denied)
        if not module:
            from services.stock_service import dashboard_overview
            context["overview"] = dashboard_overview(today, has_permission)
        return render_template(template, **context), 403 if denied else 200

    @app.errorhandler(404)
    def not_found(e):
        """404 统一 JSON / 重定向处理。"""
        return {"success": False, "message": "资源不存在", "data": None}, 404

    @app.errorhandler(500)
    def server_error(e):
        """500 错误不暴露内部信息。"""
        return {"success": False, "message": "服务器内部错误", "data": None}, 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=app.config["TIANJI_DEBUG"])
