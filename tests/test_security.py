import os
import unittest
from datetime import date, timedelta

from sqlalchemy import inspect, text

os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("SECRET_KEY", "test-key-not-for-production")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("RATELIMIT_STORAGE_URI", "memory://")

from app import Reservation, User, Vehicle, app, db, limiter  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402


class SecurityTests(unittest.TestCase):
    def setUp(self):
        app.config.update(
            TESTING=True,
            SECRET_KEY="test-key-not-for-production",
            WTF_CSRF_ENABLED=False,
            RATELIMIT_ENABLED=False,
        )
        limiter.enabled = False
        with app.app_context():
            db.drop_all()
            db.create_all()
        self.client = app.test_client()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def add_user(self, username="debora", is_admin=False):
        with app.app_context():
            user = User(
                username=username,
                password=generate_password_hash("correct-horse-battery-staple"),
                is_admin=is_admin,
            )
            db.session.add(user)
            db.session.commit()
            return user.id

    def add_vehicle(self, brand="Mercedes"):
        with app.app_context():
            vehicle = Vehicle(
                brand=brand,
                model="C-Class",
                category="Sedan",
                transmission="Automática",
                vehicle_type="Carro",
                daily_rate=150.0,
                people_capacity=5,
            )
            db.session.add(vehicle)
            db.session.commit()
            return vehicle.id

    def sign_in(self, username="debora"):
        return self.client.post(
            "/login",
            data={"username": username, "password": "correct-horse-battery-staple"},
        )

    def test_csrf_rejects_post_without_token(self):
        app.config["WTF_CSRF_ENABLED"] = True
        response = self.client.post("/login", data={"username": "debora", "password": "x"})
        self.assertEqual(response.status_code, 400)

    def test_regular_account_cannot_edit_shared_vehicle(self):
        self.add_user()
        vehicle_id = self.add_vehicle()
        self.sign_in()
        response = self.client.get(f"/editar_veiculo/{vehicle_id}")
        self.assertEqual(response.status_code, 403)

    def test_reservation_is_private_to_its_owner(self):
        owner_id = self.add_user("owner")
        self.add_user("other")
        vehicle_id = self.add_vehicle()
        with app.app_context():
            reservation = Reservation(
                user_id=owner_id,
                vehicle_id=vehicle_id,
                start_date=(date.today() + timedelta(days=2)).isoformat(),
                end_date=(date.today() + timedelta(days=4)).isoformat(),
                total_price=300.0,
                payment_method="PayPal",
            )
            db.session.add(reservation)
            db.session.commit()
            reservation_id = reservation.id
        self.sign_in("other")
        response = self.client.get(f"/editar_reserva/{reservation_id}")
        self.assertEqual(response.status_code, 404)

    def test_invalid_reservation_dates_do_not_create_booking(self):
        self.add_user()
        vehicle_id = self.add_vehicle()
        self.sign_in()
        start = (date.today() + timedelta(days=5)).isoformat()
        end = (date.today() + timedelta(days=4)).isoformat()
        response = self.client.post(
            "/reserve",
            data={
                "vehicle_id": str(vehicle_id),
                "start_date": start,
                "end_date": end,
                "payment": "PayPal",
            },
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertEqual(Reservation.query.count(), 0)

    def test_csv_formula_values_are_escaped(self):
        user_id = self.add_user()
        vehicle_id = self.add_vehicle("=HYPERLINK(\"https://example.invalid\")")
        with app.app_context():
            db.session.add(
                Reservation(
                    user_id=user_id,
                    vehicle_id=vehicle_id,
                    start_date=(date.today() + timedelta(days=2)).isoformat(),
                    end_date=(date.today() + timedelta(days=4)).isoformat(),
                    total_price=300.0,
                    payment_method="PayPal",
                )
            )
            db.session.commit()
        self.sign_in()
        response = self.client.get("/export/reservations")
        self.assertEqual(response.status_code, 200)
        self.assertIn("'=HYPERLINK", response.get_data(as_text=True))

    def test_security_headers_are_present(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("Content-Security-Policy", response.headers)

    def test_primary_account_pages_render(self):
        user_id = self.add_user("customer")
        vehicle_id = self.add_vehicle()
        with app.app_context():
            reservation = Reservation(
                user_id=user_id,
                vehicle_id=vehicle_id,
                start_date=(date.today() + timedelta(days=2)).isoformat(),
                end_date=(date.today() + timedelta(days=4)).isoformat(),
                total_price=300.0,
                payment_method="PayPal",
            )
            db.session.add(reservation)
            db.session.commit()
            reservation_id = reservation.id

        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(self.client.get("/register").status_code, 200)
        self.sign_in("customer")
        self.assertEqual(self.client.get("/search").status_code, 200)
        self.assertEqual(self.client.get(f"/reserve?vehicle_id={vehicle_id}").status_code, 200)
        self.assertEqual(self.client.get("/my_reservations").status_code, 200)
        self.assertEqual(self.client.get(f"/editar_reserva/{reservation_id}").status_code, 200)

    def test_new_registration_has_no_admin_privileges(self):
        response = self.client.post(
            "/register",
            data={"username": "newcustomer", "password": "a-strong-password-123"},
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            user = User.query.filter_by(username="newcustomer").one()
            self.assertFalse(user.is_admin)

    def test_legacy_user_table_gets_admin_column(self):
        from app import migrate_legacy_user_schema

        with app.app_context():
            db.drop_all()
            db.session.execute(
                text('CREATE TABLE "user" (id INTEGER PRIMARY KEY, username VARCHAR(150), password VARCHAR(150))')
            )
            db.session.commit()
            migrate_legacy_user_schema()
            columns = {column["name"] for column in inspect(db.engine).get_columns("user")}
            self.assertIn("is_admin", columns)


if __name__ == "__main__":
    unittest.main()
