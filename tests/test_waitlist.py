"""Lista de espera de la Din Box: la landing apunta a la gente y solo el admin la ve."""

from app import config

TOKEN = "admin-token-de-prueba-largo-123456"
H = {"Authorization": f"Bearer {TOKEN}"}
OK = {"name": "  Ramón   Pérez ", "phone": "+52 55 1234 5678", "businessType": "tienda"}


def test_joining_saves_name_phone_and_type(anon, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN)
    r = anon.post("/api/waitlist", json=OK)
    assert r.status_code == 200 and r.json() == {"ok": True, "firstName": "Ramón"}
    rows = anon.get("/api/admin/waitlist", headers=H).json()
    assert rows["count"] == 1
    assert rows["waitlist"][0] | {"createdAt": 0, "updatedAt": 0} == {
        "name": "Ramón Pérez", "phone": "5512345678", "businessType": "Tienda o abarrotes", "createdAt": 0, "updatedAt": 0}


def test_joining_twice_updates_instead_of_duplicating(anon, monkeypatch):
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN)
    anon.post("/api/waitlist", json=OK)
    anon.post("/api/waitlist", json={**OK, "name": "Ramón P.", "businessType": "comida"})
    rows = anon.get("/api/admin/waitlist", headers=H).json()["waitlist"]
    assert [(r["name"], r["businessType"]) for r in rows] == [("Ramón P.", "Comida, café o restaurante")]


def test_bad_input_says_what_to_fix(anon):
    assert anon.post("/api/waitlist", json={**OK, "name": " "}).json()["detail"] == "Escribe tu nombre."
    assert anon.post("/api/waitlist", json={**OK, "phone": "1234"}).json()["detail"] == "Escribe tu WhatsApp a 10 dígitos."
    assert anon.post("/api/waitlist", json={**OK, "businessType": "banco"}).json()["detail"] == "Elige a qué te dedicas."


def test_one_browser_cannot_flood_the_list(anon):
    codes = [anon.post("/api/waitlist", json={**OK, "phone": f"55000000{i:02d}"}).status_code for i in range(6)]
    assert codes == [200] * 5 + [429]


def test_only_the_admin_sees_the_list(anon, monkeypatch):
    assert anon.get("/api/admin/waitlist").status_code == 404   # sin ADMIN_TOKEN no existe
    monkeypatch.setattr(config, "ADMIN_TOKEN", TOKEN)
    assert anon.get("/api/admin/waitlist").status_code == 401
    assert anon.get("/api/admin/waitlist", headers={"Authorization": "Bearer otro"}).status_code == 401
