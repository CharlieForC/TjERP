"""天珑ERP 配置文件。"""
import os
from datetime import timedelta

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Flask 应用配置。"""

    # 密钥用于 Session 签名，生产环境请通过环境变量覆盖
    SECRET_KEY = os.environ.get("TIANJI_SECRET_KEY") or "tianji-dev-secret-key-change-in-production"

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