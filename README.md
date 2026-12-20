# TjERP — 轻量级库存管理系统

基于 Python + Flask + SQLite 的轻量级 ERP 系统，覆盖用户权限管理、物料管理、入出库、库存查询和 BOM 管理。

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | Python 3 + Flask 3.0 |
| ORM | Flask-SQLAlchemy + SQLite |
| 前端 | HTML5 + Vanilla JS + Bootstrap 5 |
| 密码加密 | Werkzeug PBKDF2 (SHA-256) |
| 会话管理 | Flask Server-Side Session |
| CSRF | Token-Based (X-CSRF-Token) |

---

## 快速开始

### 1. 环境要求

- Python 3.10+
- pip

### 2. 启动项目

**Windows：** 双击 `start.bat`

**Linux / WSL：** `chmod +x start.sh && ./start.sh`

启动脚本会**自动完成以下工作**：
1. **自动生成** `TIANJI_SECRET_KEY`（32 字节随机密钥，无需手动设置）
2. **交互式提示**输入管理员密码（首次初始化用）
3. 安装 Python 依赖
4. 初始化数据库
5. 启动服务

> 如需手动指定环境变量，启动脚本会优先使用已设置的值，跳过自动生成。

### 3. 启动

**Windows：** 双击 `start.bat`

**Linux / WSL：** `chmod +x start.sh && ./start.sh`

**手动启动：**
```bash
pip install -r requirements.txt
python init_db.py
python app.py
```

浏览器访问 **http://localhost:5000**

### 4. 首次登录

使用步骤 2 中设置的 `TIANJI_ADMIN_PASSWORD` 和账号 `admin` 登录。

> 系统不再内置默认密码，管理员密码完全由启动时的环境变量决定。

---

## 功能模块

| 模块 | 功能说明 |
|------|----------|
| **仪表盘** | 物料总数、库存总量、今日入出库统计、低库存预警 |
| **用户管理** | 增删改查、角色分配、模块级权限细粒度控制 |
| **物料管理** | 物料编码、名称、规格型号、类别、品牌、存放位置 |
| **入库管理** | 入库单创建（自动生成单号）、库存自动增加、当日可撤销 |
| **出库管理** | 出库单创建、库存不足拦截、库存自动扣减、当日可撤销 |
| **库存查询** | 实时库存总览、安全库存预警（红/黄标记）、流水记录、CSV 导出 |
| **BOM 管理** | Excel 粘贴创建、子 BOM 嵌套、递归展开为树、物料反查、变更日志 |

---

### 按规格查找物料

新建物料时必填规格型号。已有物料可在编辑时补录规格。物料列表、出入库选料和单据查询、库存查询及导出均支持输入部分规格，例如 `0603` 或 `1%`。同名或同规格物料请核对编码后再选择。

BOM 明细可搜索并选中物料添加，Excel 粘贴仍使用物料编码。BOM 列表可按直接引用的物料规格筛选，物料反查还会列出通过子 BOM 间接引用的路径。

## 角色权限矩阵

| 角色 | 仪表盘 | 用户管理 | 物料 | 入库 | 出库 | 库存 | BOM |
|------|--------|----------|------|------|------|------|-----|
| **admin** | ✅ | 读写 | 读写 | 读写 | 读写 | 读写 | 读写 |
| **manager** | ✅ | 只读 | 读写 | 读写 | 读写 | 读写 | 读写 |
| **operator** | ✅ | 隐藏 | 读写 | 读写 | 读写 | 读写 | 读写 |
| **viewer** | ✅ | 只读 | 只读 | 只读 | 只读 | 只读 | 只读 |

- **隐藏**：菜单不可见，API 返回 403
- **只读**：可查看列表和详情，不可增删改
- **读写**：完整 CRUD 权限

权限支持对单个用户做模块级微调，覆盖角色默认值。

---

## 项目结构

```
ERP/
├── app.py                  # Flask 应用入口 + 安全中间件
├── config.py               # 配置（密钥、限流、锁定参数）
├── models.py               # SQLAlchemy 数据模型（8 张表）
├── init_db.py              # 建表 + 初始化管理员
├── requirements.txt        # Python 依赖清单
├── start.bat / start.sh    # 启动脚本（含环境变量校验）
│
├── routes/                 # 路由层（Flask Blueprint）
│   ├── auth.py             #  登录 / 登出 / 改密 / 当前用户
│   ├── users.py            #  用户 CRUD + 启停切换 + 密码重置
│   ├── materials.py        #  物料 CRUD + 下拉搜索
│   ├── inbound.py          #  入库单 CRUD + 当日撤销
│   ├── outbound.py         #  出库单 CRUD + 当日撤销
│   ├── inventory.py        #  库存总览 / 预警 / 流水 / 导出
│   └── bom.py              #  BOM CRUD / 粘贴解析 / 递归展开 / 反查 / 变更日志
│
├── services/               # 业务逻辑层
│   ├── auth_service.py     #  认证、权限校验（DB 实时）、限流、锁定、CSRF
│   ├── user_service.py     #  用户业务逻辑
│   ├── material_service.py #  物料业务逻辑
│   ├── stock_service.py    #  库存计算、流水记录
│   └── bom_service.py      #  BOM 解析、展开、引用校验
│
├── templates/              # Jinja2 页面模板
│   ├── base.html           #  公共布局（导航、Toast）
│   ├── login.html          #  登录页
│   ├── dashboard.html      #  仪表盘
│   └── {module}.html       #  各模块页面
│
└── static/                 # 静态资源
    ├── css/style.css
    ├── js/                 #  前端 JS（main.js + 各模块 JS）
    └── vendor/             #  Bootstrap 5.3（本地化）
```

---

## API 参考

所有 API 返回统一格式：

```json
{
  "success": true,
  "message": "",
  "data": { ... }
}
```

### 认证

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/auth/login` | 登录，Body: `{user_id, password}` |
| `POST` | `/api/auth/logout` | 登出 |
| `GET` | `/api/auth/me` | 当前用户信息（从 DB 实时读取） |
| `POST` | `/api/auth/change-password` | 修改密码，Body: `{old_password, new_password}` |
| `GET` | `/api/csrf-token` | 获取 CSRF Token |

### 用户管理（需 users:read 或 users:write）

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/users?q=&page=&per_page=` | 用户列表 |
| `POST` | `/api/users` | 创建用户 |
| `GET` | `/api/users/<id>` | 用户详情 |
| `PUT` | `/api/users/<id>` | 更新用户 |
| `DELETE` | `/api/users/<id>` | 注销用户 |
| `POST` | `/api/users/<id>/toggle-active` | 启停切换 |
| `POST` | `/api/users/<id>/reset-password` | 重置密码 |

> ⚠️ 受保护操作：不可修改自己的角色/权限，不可注销自己，内置 admin 角色不可变更。

### 物料 / 入出库 / 库存 / BOM

各模块遵循 RESTful 风格，详见 `routes/` 目录下各文件。所有写操作（POST/PUT/DELETE）需附带 `X-CSRF-Token` 请求头。

---

## 安全机制

| 机制 | 说明 |
|------|------|
| **密钥保护** | `SECRET_KEY` 不设硬编码 fallback，缺失时拒绝启动 |
| **密码加密** | Werkzeug PBKDF2 (SHA-256) 加盐哈希 |
| **登录限流** | 每 IP 每分钟最多 6 次登录请求（429） |
| **账户锁定** | 连续 5 次失败 → 锁定 15 分钟（423） |
| **CSRF 防护** | 所有写操作验证 `X-CSRF-Token`，Token 绑定 Session |
| **权限实时校验** | 从数据库读取权限，不信任客户端 Session |
| **自提权防护** | 禁止用户修改自己的角色或权限 |
| **Debug 关闭** | 仅 `TIANJI_DEBUG=true` 时开启，默认关闭 |
| **安全响应头** | `X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff` 等 |
| **信息隐藏** | 500 错误不暴露堆栈；移除 `Server` 响应头 |
| **操作日志** | 所有敏感操作写入 `operation_log` 表，含 IP 地址 |

---

## 数据库表

| 表名 | 说明 |
|------|------|
| `users` | 用户（编号、姓名、部门、岗位、密码哈希、角色、权限 JSON、启用状态） |
| `materials` | 物料（编码、名称、规格、类型、品牌、存放位置、单位） |
| `inbound_records` | 入库记录（单号、物料、数量、单价、金额、来源、操作人） |
| `outbound_records` | 出库记录（单号、物料、领用人/部门、数量、用途） |
| `bom_header` | BOM 主表（编号、名称、版本、状态） |
| `bom_detail` | BOM 明细（物料编码、位置号、数量、安装方式、是否子 BOM） |
| `bom_change_log` | BOM 变更日志 |
| `operation_log` | 操作日志（用户、模块、动作、详情、IP） |

---

## 配置参考

| 环境变量 | 说明 | 默认行为 |
|----------|------|----------|
| `TIANJI_SECRET_KEY` | Session 签名密钥（≥32 字符） | 启动脚本自动生成 |
| `TIANJI_ADMIN_PASSWORD` | 首次初始化管理员密码（≥8 字符） | 启动脚本交互输入 |
| `TIANJI_DEBUG` | 开启 Debug 模式（`true`） | 关闭 |
| `TIANJI_DATABASE_URI` | 数据库连接串 | `instance/tianji.db` |

---

## 常见问题

**Q：启动报错 "TIANJI_SECRET_KEY 环境变量未设置"？**
A：直接运行 `start.bat`（Windows）或 `./start.sh`（Linux），脚本会自动生成密钥，无需手动设置。只有手动执行 `python app.py` 时才需要预先 export 环境变量。

**Q：忘记管理员密码？**
A：删除 `instance/tianji.db`，重新设置 `TIANJI_ADMIN_PASSWORD`，运行 `python init_db.py`。

**Q：如何切换端口？**
A：修改 `app.py` 末尾 `app.run(port=5000)` 中的端口号。

**Q：支持其他数据库吗？**
A：支持。设置 `TIANJI_DATABASE_URI` 即可（如 `mysql://user:pass@host/db`），需安装对应驱动。

