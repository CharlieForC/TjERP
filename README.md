# TjERP - 库存管理系统

基于 Python + Flask + SQLite 的轻量级库存管理 ERP 系统，支持用户权限管理、物料管理、入出库管理、库存查询和 BOM 管理。

## 技术栈

- **后端**：Python 3 + Flask + SQLAlchemy + SQLite
- **前端**：原生 HTML + JavaScript + Bootstrap 5
- **加密**：Werkzeug PBKDF2
- **会话**：Flask Session

## 快速开始

### Windows

双击运行 `start.bat`，或命令行执行：

```cmd
start.bat
```

### WSL / Linux

```bash
chmod +x start.sh
./start.sh
```

### 手动启动

```bash
pip install -r requirements.txt
python init_db.py
python app.py
```

浏览器访问 **http://localhost:5000**

## 默认账号

| 账号 | 密码 | 角色 |
|------|------|------|
| admin | admin123 | 系统管理员（全部权限） |

## 功能模块

| 模块 | 说明 |
|------|------|
| **仪表盘** | 物料总数、库存总量、今日入出库统计、库存预警 |
| **用户管理** | 用户增删改查、角色分配（admin/manager/operator/viewer）、模块级权限控制 |
| **物料管理** | 物料编码、名称、规格、类别、品牌、存放位置等 |
| **入库管理** | 创建入库单、自动更新库存、当日撤销 |
| **出库管理** | 创建出库单、库存不足阻止、自动扣减库存、当日撤销 |
| **库存查询** | 库存总览、安全库存预警（红/黄色标记）、库存流水、CSV 导出 |
| **BOM 管理** | Excel 粘贴创建、子 BOM 嵌套、递归展开、物料反查、变更记录 |

## 角色权限说明

| 角色 | 用户管理 | 物料管理 | 入库 | 出库 | 库存 | BOM |
|------|----------|----------|------|------|------|-----|
| admin | 读写 | 读写 | 读写 | 读写 | 读写 | 读写 |
| manager | 只读 | 读写 | 读写 | 读写 | 读写 | 读写 |
| operator | 不可见 | 读写 | 读写 | 读写 | 读写 | 读写 |
| viewer | 只读 | 只读 | 只读 | 只读 | 只读 | 只读 |

## 目录结构

```
??ERP/
├── app.py              # Flask 应用主入口
├── config.py           # 配置文件
├── models.py           # 数据库模型（SQLAlchemy）
├── init_db.py          # 数据库初始化脚本
├── requirements.txt    # Python 依赖
├── start.sh            # Linux/WSL 启动脚本
├── start.bat           # Win11 启动脚本
├── routes/             # 路由蓝图
│   ├── auth.py         # 登录/认证
│   ├── users.py        # 用户管理
│   ├── materials.py    # 物料管理
│   ├── inbound.py      # 入库管理
│   ├── outbound.py     # 出库管理
│   ├── inventory.py    # 库存查询
│   └── bom.py          # BOM 管理
├── services/           # 业务逻辑层
│   ├── auth_service.py
│   ├── user_service.py
│   ├── material_service.py
│   ├── stock_service.py
│   └── bom_service.py
├── static/             # 静态资源
│   ├── css/style.css
│   ├── js/             # 前端 JS
│   └── vendor/         # Bootstrap 5
└── templates/          # Jinja2 模板
    ├── base.html
    ├── login.html
    ├── dashboard.html
    └── ... (各模块页面)
```

## 注意事项

- 默认运行端口：**5000**
- 数据库文件位于 `instance/tianji.db`（SQLite）
- Session 有效期为 **8 小时**
- 所有入出库操作均有日志记录
- 仅允许撤销**当日**的入出库单
- BOM 子级递归最大深度为 **10 层**
- 密码使用 Werkzeug PBKDF2 加密存储
