import tempfile
import unittest
from pathlib import Path

try:
    from app import create_app
    from models import User, db
    from werkzeug.security import check_password_hash
    FLASK_AVAILABLE = True
except ModuleNotFoundError as exc:
    if exc.name not in {"flask", "flask_sqlalchemy", "flask_wtf", "flask_login"}:
        raise
    create_app = None
    User = None
    db = None
    check_password_hash = None
    FLASK_AVAILABLE = False

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(FLASK_AVAILABLE, "Install requirements.txt to run Flask integration tests.")
class FlaskAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temp.name) / "outputs"
        (self.output_dir / "static").mkdir(parents=True)
        (self.output_dir / "static" / "test.png").write_bytes(b"test-output")
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-only-secret-key",
            "WTF_CSRF_ENABLED": False,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "UPLOAD_FOLDER": str(Path(self.temp.name) / "uploads"),
            "DATA_PATH": str(ROOT / "data" / "H4_Wh.csv"),
            "POWER_PATH": str(ROOT / "data" / "H4_W.csv"),
            "OUTPUT_DIR": str(self.output_dir),
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def register(self):
        return self.client.post("/register", data={
            "email": "student@example.com",
            "password": "GridScope123!",
            "confirm_password": "GridScope123!",
            "submit": "Create account",
        }, follow_redirects=True)

    def login(self):
        return self.client.post("/login", data={
            "email": "student@example.com",
            "password": "GridScope123!",
            "submit": "Sign in",
        }, follow_redirects=True)

    def test_protected_research_pages_and_outputs_redirect_when_logged_out(self):
        for route in ["/dashboard", "/dataset", "/profile", "/students",
                      "/research-output/static/test.png"]:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 302, route)
            self.assertIn("/login", response.location)

    def test_registration_login_and_dashboard(self):
        registration = self.register()
        self.assertEqual(registration.status_code, 200)
        self.assertIn(b"Account created successfully", registration.data)
        dashboard = self.login()
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Research dashboard", dashboard.data)
        self.assertIn(b"Dataset explorer", self.client.get("/dataset").data)
        self.assertEqual(self.client.get("/research-output/static/test.png").status_code, 200)

    def test_password_is_hashed(self):
        self.register()
        with self.app.app_context():
            user = User.query.filter_by(email="student@example.com").first()
            self.assertIsNotNone(user)
            self.assertNotEqual(user.password, "GridScope123!")
            self.assertTrue(check_password_hash(user.password, "GridScope123!"))

    def test_duplicate_registration_is_rejected(self):
        self.register()
        response = self.client.post("/register", data={
            "email": "student@example.com",
            "password": "GridScope123!",
            "confirm_password": "GridScope123!",
        }, follow_redirects=True)
        self.assertIn(b"already exists", response.data)

    def test_invalid_credentials_are_rejected(self):
        self.register()
        response = self.client.post("/login", data={
            "email": "student@example.com",
            "password": "incorrect-password",
        }, follow_redirects=True)
        self.assertIn(b"Invalid email or password", response.data)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_logout_ends_session_and_protected_page_requires_login_again(self):
        self.register()
        self.login()
        response = self.client.post("/logout", data={"submit": "Confirm"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"You are signed out", response.data)
        protected = self.client.get("/dashboard")
        self.assertEqual(protected.status_code, 302)


if __name__ == "__main__":
    unittest.main()
