from flask_login import UserMixin
from sqlalchemy import false

from extensions import db


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default=false())


class Vehicle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    brand = db.Column(db.String(100), nullable=False)
    model = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50))
    transmission = db.Column(db.String(20))
    vehicle_type = db.Column(db.String(20), nullable=False)
    daily_rate = db.Column(db.Float, nullable=False)
    people_capacity = db.Column(db.Integer)
    image_url = db.Column(db.String(500))
    last_revision = db.Column(db.String(10))
    next_revision = db.Column(db.String(10))
    last_inspection = db.Column(db.String(10))


class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicle.id", ondelete="RESTRICT"), nullable=False, index=True)
    start_date = db.Column(db.String(10), nullable=False)
    end_date = db.Column(db.String(10), nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(50))
