"""物料规格校验和跨模块检索回归测试，始终使用内存数据库。"""
import unittest
from unittest.mock import patch

from app import create_app
from config import Config
from models import Material, User, db


class MaterialSearchTest(unittest.TestCase):
    def setUp(self):
        with patch.object(Config, "SQLALCHEMY_DATABASE_URI", "sqlite:///:memory:"):
            app = create_app()
        app.testing = True
        with app.app_context():
            db.create_all()
            user = User(user_id="tester", user_name="测试", password_hash="unused")
            user.set_permissions({m: "write" for m in ("materials", "inventory", "inbound", "outbound", "bom")})
            db.session.add_all([user, Material(material_code="OLD", material_name="旧物料")])
            db.session.commit()
        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = "tester"
            session["csrf_token"] = "test-token"
        self.headers = {"X-CSRF-Token": "test-token"}

    def post(self, path, **data):
        response = self.client.post("/api/" + path, json=data, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.json)
        return response.json["data"]

    def search(self, path, keyword):
        response = self.client.get("/api/" + path, query_string={"q": keyword})
        self.assertEqual(response.status_code, 200, response.json)
        return response.json["data"]

    def test_required_on_create_only(self):
        data = dict(material_code="R1", material_name="电阻")
        for extra in ({}, {"spec_model": None}, {"spec_model": ""}, {"spec_model": "  "}):
            response = self.client.post("/api/materials", json={**data, **extra}, headers=self.headers)
            self.assertEqual(response.status_code, 400)
            self.assertIn("规格", response.json["message"])
        created = self.post("materials", **data, spec_model=" 0603 1% ")
        self.assertEqual(created["spec_model"], "0603 1%")
        response = self.client.put("/api/materials/OLD", json={"material_name": "旧件"}, headers=self.headers)
        self.assertEqual(response.status_code, 200)

    def test_search_and_stock_documents(self):
        for code, spec in [("R1", "0603 1%"), ("R2", "0805 1K")]:
            self.post("materials", material_code=code, material_name="电阻", spec_model=spec, material_type="贴片")
            inbound = self.post("inbound", material_code=code, quantity=10)
            self.post("outbound", material_code=code, quantity=2)
        for path in ("materials", "materials/search", "inventory", "inbound", "outbound"):
            for query in (" 060 ", "1%"):
                data = self.search(path, query)
                rows = data if isinstance(data, list) else data["items"]
                self.assertEqual([(r["material_code"], r["spec_model"]) for r in rows], [("R1", "0603 1%")])
            by_code = self.search(path, "R1")
            rows = by_code if isinstance(by_code, list) else by_code["items"]
            self.assertEqual([r["material_code"] for r in rows], ["R1"])
        self.assertEqual(self.search("materials/search", "060")[0]["stock_quantity"], 8)
        self.assertEqual(len(self.search("materials/search", "电阻")), 2)
        self.assertEqual(self.search("materials", "贴片")["total"], 2)
        self.assertEqual(self.search("inbound", inbound["inbound_no"])["total"], 1)
        csv = self.client.get("/api/inventory/export", query_string={"q": "060"}).get_data(as_text=True)
        self.assertIn("0603 1%", csv)
        self.assertNotIn("0805", csv)

    def test_bom_search_and_nested_references(self):
        for code in ("R1", "R2"):
            self.post("materials", material_code=code, material_name="电阻", spec_model="0603 1%")
        self.post("bom", bom_no="B1", bom_name="子板",
                  details=[dict(material_code=code, quantity=1) for code in ("R1", "R2")])
        self.post("bom", bom_no="B2", bom_name="主板", details=[dict(material_code="B1", quantity=2)])
        self.assertEqual(self.search("bom", "0603")["total"], 1)
        matches = self.search("bom/reverse-search", "060")
        self.assertCountEqual([r["path"] for r in matches],
                              [["B1", "R1"], ["B1", "R2"], ["B2", "B1", "R1"], ["B2", "B1", "R2"]])
        self.assertEqual(len(self.search("bom/reverse-search", "B1")), 1)
        exact = self.client.get("/api/bom/reverse-search?material_code=R1").json["data"]
        self.assertEqual(len(exact), 2)
