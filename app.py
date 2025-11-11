import os
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from twilio.rest import Client as TwilioClient

load_dotenv()
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'devkey')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///delivery.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Models
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'admin','store','courier'
    name = db.Column(db.String(120))
    phone = db.Column(db.String(50))

class City(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    base_price = db.Column(db.Float, default=0.0)

class Delivery(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    store_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    courier_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    pickup_address = db.Column(db.String(300))
    pickup_lat = db.Column(db.Float)
    pickup_lng = db.Column(db.Float)
    city_id = db.Column(db.Integer, db.ForeignKey('city.id'))
    notes = db.Column(db.Text)
    status = db.Column(db.String(50), default='aguardando')  # aguardando, em_transito, entregue
    price = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def send_whatsapp_message(to_list, body):
    # to_list: list of "whatsapp:+55..." strings
    sid = os.getenv('TWILIO_ACCOUNT_SID')
    token = os.getenv('TWILIO_AUTH_TOKEN')
    sender = os.getenv('TWILIO_WHATSAPP_FROM')
    if not (sid and token and sender and to_list):
        app.logger.info('Twilio not configured or ADMIN_WHATSAPP_LIST empty; skipping WhatsApp notification.')
        return False
    try:
        client = TwilioClient(sid, token)
        for to in to_list:
            client.messages.create(body=body, from_=sender, to=to.strip())
        return True
    except Exception as e:
        app.logger.error('WhatsApp notify failed: %s', e)
        return False

def notify_admins(message):
    raw = os.getenv('ADMIN_WHATSAPP_LIST','')
    if not raw:
        app.logger.info('No admin WhatsApp numbers configured.')
        return False
    numbers = [s.strip() for s in raw.split(',') if s.strip()]
    return send_whatsapp_message(numbers, message)

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated

# Routes
@app.route('/')
def index():
    return render_template('index.html', site_name=os.getenv('SITE_NAME','CM Coletas e Entregas'))

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        role = request.form['role']
        email = request.form['email']
        password = request.form['password']
        name = request.form.get('name')
        phone = request.form.get('phone')
        if User.query.filter_by(email=email).first():
            flash('Email já cadastrado.', 'danger')
            return redirect(url_for('register'))
        pw_hash = generate_password_hash(password)
        user = User(email=email, password=pw_hash, role=role, name=name, phone=phone)
        db.session.add(user)
        db.session.commit()
        flash('Cadastro realizado. Faça login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if not user or not check_password_hash(user.password, password):
            flash('Credenciais inválidas.', 'danger')
            return redirect(url_for('login'))
        login_user(user)
        flash('Logado com sucesso.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Sessão finalizada.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'store':
        deliveries = Delivery.query.filter_by(store_id=current_user.id).all()
        return render_template('store_dashboard.html', deliveries=deliveries)
    elif current_user.role == 'courier':
        deliveries = Delivery.query.filter_by(courier_id=current_user.id).all()
        return render_template('courier_dashboard.html', deliveries=deliveries)
    elif current_user.role == 'admin':
        deliveries = Delivery.query.all()
        return render_template('admin_dashboard.html', deliveries=deliveries)
    else:
        return redirect(url_for('index'))

@app.route('/request_delivery', methods=['GET','POST'])
@login_required
def request_delivery():
    if current_user.role != 'store':
        flash('Somente lojas podem solicitar coletas.', 'danger')
        return redirect(url_for('dashboard'))
    cities = City.query.all()
    if request.method == 'POST':
        pickup_address = request.form['pickup_address']
        pickup_lat = request.form.get('pickup_lat') or None
        pickup_lng = request.form.get('pickup_lng') or None
        city_id = request.form.get('city_id') or None
        notes = request.form.get('notes')
        city = City.query.get(int(city_id)) if city_id else None
        price = city.base_price if city else 0.0
        delivery = Delivery(store_id=current_user.id, pickup_address=pickup_address,
                             pickup_lat=pickup_lat, pickup_lng=pickup_lng, city_id=city_id,
                             notes=notes, price=price)
        db.session.add(delivery)
        db.session.commit()
        notify_admins(f'Nova entrega solicitada ID {delivery.id} — loja: {current_user.email} — endereço: {pickup_address} — valor: R$ {delivery.price:.2f}')
        flash('Solicitação criada com sucesso.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('request_delivery.html', cities=cities, google_maps_key=os.getenv('GOOGLE_MAPS_API_KEY',''))

@app.route('/admin/cities', methods=['GET','POST'])
@login_required
@admin_required
def admin_cities():
    if request.method == 'POST':
        name = request.form['name']
        price = float(request.form['price'] or 0)
        if City.query.filter_by(name=name).first():
            flash('Cidade já existe.', 'danger')
        else:
            db.session.add(City(name=name, base_price=price))
            db.session.commit()
            flash('Cidade adicionada.', 'success')
        return redirect(url_for('admin_cities'))
    cities = City.query.all()
    return render_template('admin_cities.html', cities=cities)

@app.route('/admin/cities/<int:city_id>/edit', methods=['POST'])
@login_required
@admin_required
def admin_cities_edit(city_id):
    city = City.query.get_or_404(city_id)
    city.name = request.form['name']
    city.base_price = float(request.form['price'] or 0)
    db.session.commit()
    flash('Cidade atualizada.', 'success')
    return redirect(url_for('admin_cities'))

@app.route('/admin/reports')
@login_required
@admin_required
def admin_reports():
    total_deliveries = Delivery.query.count()
    total_value = db.session.query(db.func.sum(Delivery.price)).scalar() or 0.0
    by_city = db.session.query(City.name, db.func.count(Delivery.id), db.func.sum(Delivery.price)).join(Delivery, City.id==Delivery.city_id).group_by(City.id).all()
    return render_template('admin_reports.html', total_deliveries=total_deliveries, total_value=total_value, by_city=by_city)

@app.route('/admin/delivery/<int:d_id>/status', methods=['POST'])
@login_required
@admin_required
def admin_change_status(d_id):
    delivery = Delivery.query.get_or_404(d_id)
    delivery.status = request.form['status']
    db.session.commit()
    flash('Status atualizado.', 'success')
    return redirect(url_for('dashboard'))

@app.cli.command('db-init')
def db_init():
    db.create_all()
    admin_email = os.getenv('ADMIN_EMAIL')
    admin_password = os.getenv('ADMIN_PASSWORD', 'admin123')
    if admin_email and not User.query.filter_by(email=admin_email).first():
        u = User(email=admin_email, password=generate_password_hash(admin_password), role='admin', name='Admin')
        db.session.add(u)
        db.session.commit()
        print('Admin user created:', admin_email)
    else:
        print('Admin exists or ADMIN_EMAIL not set.')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.getenv('PORT',5000)))
