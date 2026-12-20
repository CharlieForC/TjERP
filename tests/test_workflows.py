"""列表查询、库存口径和权限回归。测试始终使用独立内存数据库。"""
import csv
import io
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from sqlalchemy import event

from app import create_app
from config import Config
from models import (db, User, Material, Inventory, InboundRecord, OutboundRecord,
                    BOMHeader, BOMDetail)
from services import bom_service, material_service, stock_service
from services.auth_service import ROLE_PERMISSIONS


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        with patch.object(Config, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:"):
            self.app = create_app()
        self.app.testing = True
        with self.app.app_context():
            db.create_all()
            user = User(user_id="test", user_name="测试人员", password_hash="unused",
                        department="工程部", position="技术员")
            user.set_permissions(ROLE_PERMISSIONS["admin"])
            db.session.add(user)
            db.session.add_all([
                Material(material_code=code, material_name="电阻", storage_location="A",
                         spec_model="0603" if code != "D" else None)
                for code in "ABCDE"
            ])
            db.session.add_all([
                Inventory(material_code="A", quantity=0, safety_stock=0),
                Inventory(material_code="B", quantity=5, safety_stock=5),
                Inventory(material_code="C", quantity=10, safety_stock=2, storage_location="B"),
                Inventory(material_code="E", quantity=0.1 + 0.2, safety_stock=0.3),
            ])
            db.session.commit()
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = "test"
            session["csrf_token"] = "test"
        self.headers = {"X-CSRF-Token": "test"}

    def test_status_before_pagination_and_export(self):
        for status, expected in [("out", "AD"), ("warning", "BE"), ("normal", "C"), ("attention", "ABDE")]:
            data = self.client.get("/api/inventory", query_string={"status": status}).json["data"]
            self.assertEqual("".join(r["material_code"] for r in data["items"]), expected)
        data = self.client.get("/api/inventory?status=attention&page=2&per_page=2").json["data"]
        self.assertEqual((data["total"], data["pages"]), (4, 2))
        self.assertEqual(data["items"][0]["material_code"], "D")
        self.assertEqual(data["items"][0]["storage_location"], "A")
        export = self.client.get("/api/inventory/export?status=attention&q=0603")
        rows = list(csv.reader(io.StringIO(export.data.decode("utf-8-sig"))))
        self.assertEqual([row[0] for row in rows[1:]], ["A", "B", "E"])
        self.assertEqual(rows[1][7], "缺货")
        self.assertEqual(rows[-1][7], "预警")
        self.assertEqual(len(self.client.get("/api/inventory/warning?limit=2").json["data"]), 2)

    def test_bounded_queries(self):
        with self.app.app_context():
            db.session.add_all([Material(material_code=f"S{i}", material_name="试件") for i in range(80)])
            db.session.add(BOMHeader(bom_no="P", bom_name="组件", created_by="test"))
            db.session.add_all([BOMDetail(bom_no="P", material_code=f"S{i}", quantity=1) for i in range(80)])
            db.session.commit()
            statements = []

            def capture(conn, cursor, sql, *args):
                statements.append(sql)

            event.listen(db.engine, "before_cursor_execute", capture)
            try:
                for call, maximum in [
                    (stock_service.list_inventory, 2),
                    (stock_service.list_warnings, 1),
                    (lambda: material_service.search_materials("试件"), 1),
                    (lambda: bom_service.get_bom_detail("P"), 2),
                    (lambda: bom_service.reference_types([{"material_code": f"S{i}"} for i in range(80)]), 2),
                ]:
                    statements.clear()
                    self.assertTrue(call())
                    self.assertLessEqual(len(statements), maximum)
            finally:
                event.remove(db.engine, "before_cursor_execute", capture)

    def test_dashboard_and_permissions(self):
        html = self.client.get("/dashboard").get_data(as_text=True)
        self.assertIn("近 7 天", html)
        self.assertIn("status=attention", html)
        self.assertIn("新增入库", html)
        with self.app.app_context():
            user = db.session.get(User, "test")
            user.set_permissions({"materials": "read", "bom": "read"})
            db.session.commit()
        html = self.client.get("/dashboard").get_data(as_text=True)
        self.assertNotIn("新增入库", html)
        self.assertNotIn("库存预警", html)
        self.assertNotIn("今日动态", html)
        self.assertEqual(self.client.get("/inventory").status_code, 403)
        self.assertEqual(self.client.get("/api/inventory").status_code, 403)
        self.assertEqual(self.client.get("/bom").status_code, 200)
        self.assertNotIn("safety_stock", self.client.get("/api/materials/B").json["data"])
        with self.app.app_context():
            db.session.get(User, "test").is_active = False
            db.session.commit()
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_flow_and_end_of_day(self):
        today = datetime.now().replace(hour=23, minute=59, second=59, microsecond=500000)
        with self.app.app_context():
            for i in range(31):
                db.session.add(InboundRecord(inbound_no=f"R{i}", material_code="A", quantity=1,
                                             operator_id="test", inbound_time=today - timedelta(minutes=i)))
            db.session.add(OutboundRecord(outbound_no="O1", material_code="A", quantity=2,
                                          operator_id="test", outbound_time=today - timedelta(seconds=1)))
            db.session.commit()
        path = "/api/inventory/A/flow"
        full = self.client.get(path).json["data"]
        one = self.client.get(path + "?page=1").json["data"]
        two = self.client.get(path + "?page=2").json["data"]
        self.assertEqual(len(one["items"]), 30)
        self.assertTrue(one["has_more"])
        self.assertFalse(two["has_more"])
        self.assertEqual(full, one["items"] + two["items"])
        self.assertEqual(full[1]["quantity"], -2)
        self.assertEqual(self.client.get(f"/api/inbound?end_date={today.date()}").json["data"]["total"], 31)
        self.assertIn("今日动态", self.client.get("/dashboard").get_data(as_text=True))

    def test_edit_material_preserves_threshold_and_location(self):
        self.assertEqual(self.client.get("/api/materials/C").json["data"]["safety_stock"], "2")
        updated = self.client.put("/api/materials/C", json={"material_name": "电阻器"}, headers=self.headers)
        self.assertEqual(updated.status_code, 200)
        rejected = self.client.put("/api/materials/C", headers=self.headers,
                                   json={"material_name": "不应保存", "safety_stock": -1})
        self.assertEqual(rejected.status_code, 400)
        item = self.client.get("/api/inventory?q=C").json["data"]["items"][0]
        self.assertEqual((item["safety_stock"], item["storage_location"], item["material_name"]),
                         ("2", "B", "电阻器"))

    def test_lookup_and_page_rendering(self):
        for view in ("inventory", "inbound", "outbound", "materials", "bom", "users"):
            response = self.client.get("/" + view)
            self.assertEqual(response.status_code, 200)
            self.assertIn('id="listFilters"', response.get_data(as_text=True))
            self.assertIn("no-store", response.cache_control.to_header())
        for q in ("工程", "技术"):
            self.assertEqual(self.client.get("/api/users", query_string={"q": q}).json["data"]["total"], 1)
        asset = self.client.get("/static/js/list.js")
        self.assertIn("ETag", asset.headers)
        self.assertNotIn("no-store", asset.cache_control.to_header())
        asset.close()
