"""TjERP 配置文件。"""
import os
import secrets
from datetime import timedelta

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Flask 应用配置。"""

    # 密钥用于 Session 签名，必须通过环境变量设置，拒绝硬编码 fallback
    SECRET_KEY = os.environ.get("TIANJI_SECRET_KEY")

    # SQLite 数据库文件路径
    SQLALCHEMY_DATABASE_URI = os.environ.get("TIANJI_DATABASE_URI") or (
        "sqlite:///" + os.path.join(basedir, "instance", "tianji.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session 有效期 8 小时
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    # JSON 返回中文不转义
    JSON_AS_ASCII = False

    # 分页默认每页条数
    DEFAULT_PAGE_SIZE = 15

    # BOM 递归展开最大深度
    BOM_MAX_DEPTH = 10

    # Debug 模式：仅当环境变量显式设为 true 时开启，默认关闭
    TIANJI_DEBUG = os.environ.get("TIANJI_DEBUG", "").lower() == "true"

    # 登录安全配置
    LOGIN_MAX_ATTEMPTS = 5          # 最大连续失败次数
    LOGIN_LOCKOUT_MINUTES = 15      # 锁定时长（分钟）
    LOGIN_RATE_LIMIT_PER_MINUTE = 6 # 每 IP 每分钟最大登录请求数

    # CSRF Token 过期时间
    CSRF_TOKEN_EXPIRY = timedelta(hours=8)

    @classmethod
    def validate(cls):
        """启动时校验关键配置。缺失 SECRET_KEY 时自动生成并警告。"""
        if not cls.SECRET_KEY:
            cls.SECRET_KEY = secrets.token_hex(32)
            print("[Config] 警告：TIANJI_SECRET_KEY 未设置，已自动生成随机密钥")
            print("[Config] 生产环境请务必设置: set TIANJI_SECRET_KEY=<your-key>")
        if len(cls.SECRET_KEY) < 32:
            cls.SECRET_KEY = secrets.token_hex(32)
            print("[Config] 警告：TIANJI_SECRET_KEY 长度不足，已替换为随机密钥")
