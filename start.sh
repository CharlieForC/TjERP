#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "========================================"
echo "  TjERP - 安全启动"
echo "========================================"
echo ""

# === 自动生成 SECRET_KEY ===
if [ -z "$TIANJI_SECRET_KEY" ]; then
    echo "[*] 未检测到 TIANJI_SECRET_KEY，正在自动生成随机密钥..."
    export TIANJI_SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))" 2>/dev/null || openssl rand -hex 32)
    echo "[√] 已生成: $TIANJI_SECRET_KEY"
    echo ""
fi

# === 交互式设置管理员密码 ===
if [ -z "$TIANJI_ADMIN_PASSWORD" ]; then
    echo "[!] 未检测到 TIANJI_ADMIN_PASSWORD"
    read -s -p "请输入管理员密码（至少8位，输入不显示）: " TIANJI_ADMIN_PASSWORD
    echo ""
    if [ -z "$TIANJI_ADMIN_PASSWORD" ]; then
        echo "[×] 密码不能为空，启动取消"
        exit 1
    fi
    export TIANJI_ADMIN_PASSWORD
    echo ""
fi

echo "[1/3] 安装 Python 依赖..."
python3 -m pip install -r requirements.txt
if [ $? -ne 0 ]; then
    echo "[×] 依赖安装失败，请检查 Python3 和 pip 是否正确安装"
    exit 1
fi
echo ""
echo "[2/3] 初始化数据库..."
python3 init_db.py
if [ $? -ne 0 ]; then
    echo "[×] 数据库初始化失败"
    exit 1
fi
echo ""
echo "[3/3] 启动服务..."
echo "  访问地址: http://localhost:5000"
echo "  管理员账号: admin"
echo "  按 Ctrl+C 停止服务"
echo ""
python3 app.py