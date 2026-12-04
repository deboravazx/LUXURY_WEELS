import csv
import os
import re
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from io import StringIO
from urllib.parse import urlsplit

import click
from flask import Flask, abort, flash, make_response, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import func, inspect, text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db, login_manager


APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
if APP_ENV not in {"development", "production"}:
    raise RuntimeError("APP_ENV precisa ser development ou production.")

secret_key = os.environ.get("SECRET_KEY")
if not secret_key:
    if APP_ENV == "production":
        raise RuntimeError("Configure SECRET_KEY com um valor aleatório antes de iniciar em produção.")
    secret_key = secrets.token_urlsafe(32)

database_url = os.environ.get("DATABASE_URL")
if not database_url:
    base_dir = os.path.abspath(os.path.dirname(__file__))
    database_dir = os.path.join(base_dir, "database")
    os.makedirs(database_dir, exist_ok=True)
    database_url = "sqlite:///" + os.path.join(database_dir, "luxury.db")

rate_limit_storage = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secret_key,
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get(
        "SESSION_COOKIE_SECURE", "true" if APP_ENV == "production" else "false"
    ).strip().lower() == "true",
    REMEMBER_COOKIE_HTTPONLY=True,
    REMEMBER_COOKIE_SAMESITE="Lax",
    REMEMBER_COOKIE_SECURE=os.environ.get(
        "SESSION_COOKIE_SECURE", "true" if APP_ENV == "production" else "false"
    ).strip().lower() == "true",
    RATELIMIT_STORAGE_URI=rate_limit_storage,
)

if APP_ENV == "production" and not app.config["SESSION_COOKIE_SECURE"]:
    raise RuntimeError("SESSION_COOKIE_SECURE precisa estar ativo em produção.")

db.init_app(app)
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Entre na sua conta para continuar."
login_manager.login_message_category = "warning"
CSRFProtect(app)
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    storage_uri=app.config["RATELIMIT_STORAGE_URI"],
)

from models import Reservation, User, Vehicle  # noqa: E402

DUMMY_PASSWORD_HASH = generate_password_hash(secrets.token_urlsafe(32))


def parse_iso_date(value):
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def parse_date_range(start_value, end_value, *, require_future=True):
    start = parse_iso_date(start_value)
    end = parse_iso_date(end_value)
    if not start or not end:
        return None, "Informe datas válidas."
    if end <= start:
        return None, "A data final deve ser posterior à data inicial."
    if require_future and start < date.today():
        return None, "A data inicial não pode estar no passado."
    return (start, end), None


def reservation_conflict(vehicle_id, start, end, exclude_id=None):
    query = Reservation.query.filter(
        Reservation.vehicle_id == vehicle_id,
        Reservation.start_date < end.isoformat(),
        Reservation.end_date > start.isoformat(),
    )
    if exclude_id is not None:
        query = query.filter(Reservation.id != exclude_id)
    return query.first() is not None


def vehicle_available_for_period(vehicle, start, end):
    if vehicle.next_revision:
        due_date = parse_iso_date(vehicle.next_revision)
        if due_date and end > due_date:
            return False, "O veículo precisa passar por revisão antes da data final."
    if vehicle.last_inspection:
        inspected_on = parse_iso_date(vehicle.last_inspection)
        if inspected_on and start > inspected_on + timedelta(days=365):
            return False, "A inspeção do veículo estará vencida no início da reserva."
    return True, None


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def csv_safe(value):
    text_value = "" if value is None else str(value)
    if text_value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text_value
    return text_value


def validate_vehicle_form(form):
    fields = {
        "brand": (form.get("brand") or "").strip(),
        "model": (form.get("model") or "").strip(),
        "category": (form.get("category") or "").strip(),
        "vehicle_type": (form.get("vehicle_type") or "").strip(),
        "transmission": (form.get("transmission") or "").strip(),
        "image_url": (form.get("image_url") or "").strip(),
    }

    if not fields["brand"] or len(fields["brand"]) > 100:
        raise ValueError("A marca é obrigatória e deve ter até 100 caracteres.")
    if not fields["model"] or len(fields["model"]) > 100:
        raise ValueError("O modelo é obrigatório e deve ter até 100 caracteres.")
    if len(fields["category"]) > 50:
        raise ValueError("A categoria pode ter até 50 caracteres.")
    if fields["vehicle_type"] not in {"Carro", "Moto"}:
        raise ValueError("Escolha um tipo de veículo válido.")
    if fields["transmission"] not in {"", "Manual", "Automática"}:
        raise ValueError("Escolha uma transmissão válida.")

    try:
        rate = Decimal((form.get("daily_rate") or "").strip())
    except (InvalidOperation, AttributeError):
        raise ValueError("Informe uma diária válida.")
    if not rate.is_finite() or rate <= 0 or rate > Decimal("100000"):
        raise ValueError("A diária deve ser maior que zero e menor que 100.000 €.")

    try:
        capacity = int(form.get("people_capacity") or "0")
    except (TypeError, ValueError):
        raise ValueError("Informe uma capacidade válida.")
    if not 1 <= capacity <= 50:
        raise ValueError("A capacidade deve estar entre 1 e 50 pessoas.")

    if fields["image_url"]:
        parsed_url = urlsplit(fields["image_url"])
        if (
            parsed_url.scheme != "https"
            or not parsed_url.netloc
            or parsed_url.username
            or parsed_url.password
            or len(fields["image_url"]) > 500
        ):
            raise ValueError("A imagem deve usar um endereço HTTPS válido.")

    maintenance_dates = {}
    for field in ("last_revision", "next_revision", "last_inspection"):
        value = (form.get(field) or "").strip()
        if value and not parse_iso_date(value):
            raise ValueError("As datas de manutenção precisam estar no formato correto.")
        maintenance_dates[field] = value or None

    return {
        **fields,
        "daily_rate": float(rate),
        "people_capacity": capacity,
        **maintenance_dates,
    }


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


@app.template_filter("safe_image_url")
def safe_image_url(value):
    if not value:
        return ""
    parsed_url = urlsplit(value)
    if parsed_url.scheme == "https" and parsed_url.netloc and not parsed_url.username:
        return value
    return ""


@app.after_request
def add_security_headers(response):
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'; script-src 'self' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "font-src 'self' data: https://cdn.jsdelivr.net; img-src 'self' data: https:; "
        "connect-src 'self'",
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cache-Control", "no-store")
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    return render_template("error.html", code=400, message="O formulário expirou. Atualize a página e tente novamente."), 400


@app.errorhandler(403)
def handle_forbidden(error):
    return render_template("error.html", code=403, message="Você não tem autorização para acessar esta página."), 403


@app.errorhandler(404)
def handle_not_found(error):
    return render_template("error.html", code=404, message="A página ou o recurso solicitado não foi encontrado."), 404


@app.errorhandler(429)
def handle_rate_limit(error):
    return render_template("error.html", code=429, message="Muitas tentativas. Aguarde um pouco e tente novamente."), 429


@app.errorhandler(500)
def handle_internal_error(error):
    db.session.rollback()
    return render_template("error.html", code=500, message="Ocorreu um erro interno. Tente novamente."), 500


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute")
@limiter.limit("25 per hour")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("search"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter(func.lower(User.username) == username).first() if username else None
        password_hash = user.password if user else DUMMY_PASSWORD_HASH
        password_valid = bool(password) and len(password) <= 128 and check_password_hash(password_hash, password)
        if user and password_valid:
            session.clear()
            login_user(user, remember=False, fresh=True)
            session.permanent = True
            return redirect(url_for("search"))
        flash("Não foi possível entrar com esses dados.", "danger")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per hour")
def register():
    if current_user.is_authenticated:
        return redirect(url_for("search"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")

        if not re.fullmatch(r"[a-z0-9_.-]{3,50}", username):
            flash("Use entre 3 e 50 caracteres: letras, números, ponto, hífen ou sublinhado.", "warning")
            return render_template("register.html"), 400
        if len(password) < 12 or len(password) > 128:
            flash("A senha deve ter entre 12 e 128 caracteres.", "warning")
            return render_template("register.html"), 400

        existing_user = User.query.filter(func.lower(User.username) == username).first()
        if existing_user:
            flash("Não foi possível criar a conta com os dados informados.", "warning")
            return render_template("register.html"), 400

        user = User(username=username, password=generate_password_hash(password), is_admin=False)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Não foi possível criar a conta com os dados informados.", "warning")
            return render_template("register.html"), 400

        flash("Conta criada. Entre para continuar.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("home"))


@app.route("/search")
@login_required
def search():
    brand = request.args.get("brand", "").strip()[:100]
    category = request.args.get("category", "").strip()[:50]
    vehicle_type = request.args.get("vehicle_type", "").strip()
    max_price_value = request.args.get("max_price", "").strip()
    start_value = request.args.get("start_date", "")
    end_value = request.args.get("end_date", "")

    query = Vehicle.query
    if brand:
        query = query.filter(Vehicle.brand.ilike(f"%{brand}%"))
    if category:
        query = query.filter(Vehicle.category.ilike(f"%{category}%"))
    if vehicle_type in {"Carro", "Moto"}:
        query = query.filter(Vehicle.vehicle_type == vehicle_type)
    if max_price_value:
        try:
            max_price = Decimal(max_price_value)
        except InvalidOperation:
            max_price = None
        if max_price is not None and max_price.is_finite() and max_price >= 0:
            query = query.filter(Vehicle.daily_rate <= float(max_price))

    vehicles = query.all()
    if start_value or end_value:
        date_range, error = parse_date_range(start_value, end_value)
        if error:
            flash(error, "warning")
        else:
            start, end = date_range
            vehicles = [
                vehicle
                for vehicle in vehicles
                if not reservation_conflict(vehicle.id, start, end)
                and vehicle_available_for_period(vehicle, start, end)[0]
            ]
    return render_template("search.html", vehicles=vehicles)


@app.route("/reserve", methods=["GET", "POST"])
@login_required
def reserve():
    if request.method == "GET":
        vehicle_id = request.args.get("vehicle_id", type=int)
        vehicle = db.session.get(Vehicle, vehicle_id) if vehicle_id else None
        if not vehicle:
            abort(404)
        return render_template("reserve.html", vehicle=vehicle)

    vehicle_id = request.form.get("vehicle_id", type=int)
    vehicle = db.session.get(Vehicle, vehicle_id) if vehicle_id else None
    if not vehicle:
        abort(404)

    date_range, error = parse_date_range(
        request.form.get("start_date", ""),
        request.form.get("end_date", ""),
    )
    if error:
        flash(error, "warning")
        return redirect(url_for("reserve", vehicle_id=vehicle.id))

    start, end = date_range
    available, error = vehicle_available_for_period(vehicle, start, end)
    if not available:
        flash(error, "warning")
        return redirect(url_for("search"))
    if reservation_conflict(vehicle.id, start, end):
        flash("O veículo não está disponível nesse período.", "warning")
        return redirect(url_for("search"))

    payment = request.form.get("payment", "")
    if payment not in {"Cartão de Crédito", "PayPal", "Multibanco"}:
        flash("Escolha uma forma de pagamento válida.", "warning")
        return redirect(url_for("reserve", vehicle_id=vehicle.id))

    total_price = Decimal(str(vehicle.daily_rate)) * (end - start).days
    db.session.add(
        Reservation(
            user_id=current_user.id,
            vehicle_id=vehicle.id,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            total_price=float(total_price),
            payment_method=payment,
        )
    )
    db.session.commit()
    flash("Reserva realizada. Confira os detalhes em Minhas Reservas.", "success")
    return redirect(url_for("my_reservations"))


@app.route("/my_reservations")
@login_required
def my_reservations():
    reservations = Reservation.query.filter_by(user_id=current_user.id).order_by(Reservation.start_date.desc()).all()
    vehicle_ids = {reservation.vehicle_id for reservation in reservations}
    vehicles = {
        vehicle.id: vehicle
        for vehicle in Vehicle.query.filter(Vehicle.id.in_(vehicle_ids)).all()
    } if vehicle_ids else {}
    total_spent = sum(reservation.total_price or 0 for reservation in reservations)
    latest_date = max((reservation.start_date for reservation in reservations), default=None)
    return render_template(
        "my_reservations.html",
        reservations=reservations,
        vehicles=vehicles,
        total_reservas=len(reservations),
        total_gasto=total_spent,
        ultima_data=latest_date,
    )


@app.route("/editar_reserva/<int:reserva_id>", methods=["GET", "POST"])
@login_required
def editar_reserva(reserva_id):
    reserva = Reservation.query.filter_by(id=reserva_id, user_id=current_user.id).first_or_404()
    vehicle = db.session.get(Vehicle, reserva.vehicle_id)
    if not vehicle:
        abort(404)

    if request.method == "POST":
        date_range, error = parse_date_range(
            request.form.get("start_date", ""),
            request.form.get("end_date", ""),
        )
        if error:
            flash(error, "warning")
            return redirect(url_for("editar_reserva", reserva_id=reserva.id))

        start, end = date_range
        available, error = vehicle_available_for_period(vehicle, start, end)
        if not available:
            flash(error, "warning")
            return redirect(url_for("editar_reserva", reserva_id=reserva.id))
        if reservation_conflict(vehicle.id, start, end, exclude_id=reserva.id):
            flash("O veículo não está disponível nesse período.", "warning")
            return redirect(url_for("editar_reserva", reserva_id=reserva.id))

        reserva.start_date = start.isoformat()
        reserva.end_date = end.isoformat()
        reserva.total_price = float(Decimal(str(vehicle.daily_rate)) * (end - start).days)
        db.session.commit()
        flash("Reserva atualizada com sucesso.", "success")
        return redirect(url_for("my_reservations"))

    return render_template("editar_reserva.html", reserva=reserva)


@app.route("/cancel_reservation/<int:reservation_id>", methods=["POST"])
@login_required
def cancel_reservation(reservation_id):
    reservation = Reservation.query.filter_by(id=reservation_id, user_id=current_user.id).first_or_404()
    db.session.delete(reservation)
    db.session.commit()
    flash("Reserva cancelada.", "success")
    return redirect(url_for("my_reservations"))


@app.route("/export/reservations")
@login_required
def export_reservations():
    reservations = Reservation.query.filter_by(user_id=current_user.id).order_by(Reservation.id).all()
    vehicle_ids = {reservation.vehicle_id for reservation in reservations}
    vehicles = {
        vehicle.id: vehicle
        for vehicle in Vehicle.query.filter(Vehicle.id.in_(vehicle_ids)).all()
    } if vehicle_ids else {}

    output = StringIO()
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["LUXURY WHEELS - RELATÓRIO DE RESERVAS"])
    writer.writerow([csv_safe(f"Usuário: {current_user.username}")])
    writer.writerow([f"Data de Exportação: {datetime.now().strftime('%d/%m/%Y %H:%M')}"])
    writer.writerow([])
    writer.writerow([
        "ID Reserva", "Marca", "Modelo", "Categoria", "Tipo", "Transmissão",
        "Data Início", "Data Fim", "Dias", "Valor/Dia (€)", "Método Pagamento", "Valor Total (€)",
    ])

    total_days = 0
    total_spent = 0.0
    for reservation in reservations:
        vehicle = vehicles.get(reservation.vehicle_id)
        if not vehicle:
            continue
        start = parse_iso_date(reservation.start_date)
        end = parse_iso_date(reservation.end_date)
        days = max((end - start).days, 0) if start and end else 0
        total_days += days
        total_spent += reservation.total_price or 0
        writer.writerow([
            reservation.id,
            csv_safe(vehicle.brand),
            csv_safe(vehicle.model),
            csv_safe(vehicle.category or "N/A"),
            csv_safe(vehicle.vehicle_type),
            csv_safe(vehicle.transmission or "N/A"),
            start.strftime("%d/%m/%Y") if start else "",
            end.strftime("%d/%m/%Y") if end else "",
            days,
            f"{vehicle.daily_rate:.2f}".replace(".", ","),
            csv_safe(reservation.payment_method or "N/A"),
            f"{(reservation.total_price or 0):.2f}".replace(".", ","),
        ])

    writer.writerow([])
    writer.writerow(["RESUMO"])
    writer.writerow(["Total de Reservas:", len(reservations)])
    writer.writerow(["Total de Dias:", total_days])
    writer.writerow(["Valor Total Gasto (€):", f"{total_spent:.2f}".replace(".", ",")])
    average = total_spent / len(reservations) if reservations else 0
    writer.writerow(["Valor Médio por Reserva (€):", f"{average:.2f}".replace(".", ",")])

    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=luxury_wheels_reservas.csv"
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response


@app.route("/editar_veiculo/<int:vehicle_id>", methods=["GET", "POST"])
@admin_required
def editar_veiculo(vehicle_id):
    vehicle = db.session.get(Vehicle, vehicle_id)
    if not vehicle:
        abort(404)
    if request.method == "POST":
        try:
            values = validate_vehicle_form(request.form)
        except ValueError as error:
            flash(str(error), "warning")
            return render_template("editar_veiculo.html", vehicle=vehicle), 400
        for field, value in values.items():
            setattr(vehicle, field, value)
        db.session.commit()
        flash("Veículo atualizado.", "success")
        return redirect(url_for("search"))
    return render_template("editar_veiculo.html", vehicle=vehicle)


def migrate_legacy_user_schema():
    if "user" not in inspect(db.engine).get_table_names():
        return
    columns = {column["name"] for column in inspect(db.engine).get_columns("user")}
    if "is_admin" not in columns:
        db.session.execute(text('ALTER TABLE "user" ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE'))
        db.session.commit()


def init_database():
    db.create_all()
    migrate_legacy_user_schema()


@app.cli.command("init-db")
def init_db_command():
    """Cria as tabelas e aplica a migração de permissões de administrador."""
    init_database()
    click.echo("Banco de dados pronto.")


@app.cli.command("promote-admin")
@click.argument("username")
def promote_admin_command(username):
    """Dá acesso de administrador a uma conta existente."""
    normalized_username = username.strip().lower()
    user = User.query.filter_by(username=normalized_username).first()
    if not user:
        raise click.ClickException("Essa conta não existe. Crie a conta antes de promovê-la.")
    user.is_admin = True
    db.session.commit()
    click.echo(f"Permissão de administrador ativada para {normalized_username}.")


@app.cli.command("demote-admin")
@click.argument("username")
def demote_admin_command(username):
    """Remove o acesso de administrador de uma conta."""
    normalized_username = username.strip().lower()
    user = User.query.filter_by(username=normalized_username).first()
    if not user:
        raise click.ClickException("Essa conta não existe.")
    user.is_admin = False
    db.session.commit()
    click.echo(f"Permissão de administrador removida de {normalized_username}.")


if __name__ == "__main__":
    with app.app_context():
        init_database()
    app.run(debug=False)
