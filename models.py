from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash


db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    referral_code = db.Column(db.String(20), unique=True, nullable=True)
    referred_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    notifications_enabled = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    simulations = db.relationship('Simulation', backref='user', lazy=True, cascade='all, delete-orphan')
    wallet = db.relationship('Wallet', backref='user', uselist=False, cascade='all, delete-orphan')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Simulation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    starting_amount = db.Column(db.Float, nullable=False)
    current_balance = db.Column(db.Float, nullable=False)
    target_amount = db.Column(db.Float, nullable=False)
    growth_rate = db.Column(db.Float, default=0.20, nullable=False)
    interval_days = db.Column(db.Integer, default=3, nullable=False)
    next_growth_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='ACTIVE', nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    ads_completed = db.Column(db.Integer, default=0, nullable=False)
    transactions = db.relationship('Transaction', backref='simulation', lazy=True, cascade='all, delete-orphan')


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    simulation_id = db.Column(db.Integer, db.ForeignKey('simulation.id'), nullable=True)
    type = db.Column(db.String(30), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    balance_after = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    description = db.Column(db.String(255), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    wallet_id = db.Column(db.Integer, db.ForeignKey('wallet.id'), nullable=True)
    status = db.Column(db.String(30), default='COMPLETED', nullable=False)
    prototype_id = db.Column(db.String(40), unique=True, nullable=True)


class Wallet(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    balance = db.Column(db.Float, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    transactions = db.relationship('Transaction', backref='wallet', lazy=True)


class Deposit(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    method = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(30), default='COMPLETED', nullable=False)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transaction.id'), nullable=False)
    payment_method_id = db.Column(db.Integer, db.ForeignKey('payment_method.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class Withdrawal(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    method = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(30), default='COMPLETED', nullable=False)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transaction.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class AdCompletion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    simulation_id = db.Column(db.Integer, db.ForeignKey('simulation.id'), nullable=False)
    ad_number = db.Column(db.Integer, nullable=False)
    reward_amount = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    __table_args__ = (db.UniqueConstraint('simulation_id', 'ad_number', name='unique_simulation_ad'),)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class Advertisement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    advertiser = db.Column(db.String(120), nullable=False)
    video_url = db.Column(db.String(255), nullable=True)
    duration_seconds = db.Column(db.Integer, default=15, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    watches = db.relationship('AdWatch', backref='advertisement', lazy=True, cascade='all, delete-orphan')


class AdWatch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    advertisement_id = db.Column(db.Integer, db.ForeignKey('advertisement.id'), nullable=False)
    session_token = db.Column(db.String(64), unique=True, nullable=True)
    started_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    completed_at = db.Column(db.DateTime, nullable=True)
    claimed_at = db.Column(db.DateTime, nullable=True)
    reward_amount = db.Column(db.Float, default=0, nullable=False)
    status = db.Column(db.String(20), default='WATCHING', nullable=False)
    __table_args__ = (db.UniqueConstraint('user_id', 'advertisement_id', 'started_at', name='unique_ad_watch_start'),)
    events = db.relationship('AdWatchEvent', backref='watch', lazy=True, cascade='all, delete-orphan')


class AdWatchEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ad_watch_id = db.Column(db.Integer, db.ForeignKey('ad_watch.id'), nullable=False)
    event_type = db.Column(db.String(20), nullable=False)
    position_seconds = db.Column(db.Float, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class SystemConfig(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(60), unique=True, nullable=False)
    value = db.Column(db.String(120), nullable=False)


class PaymentMethod(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    type = db.Column(db.String(30), nullable=False)
    display_name = db.Column(db.String(100), nullable=False)
    enabled = db.Column(db.Boolean, default=True, nullable=False)
    demo_account_name = db.Column(db.String(120), nullable=False)
    demo_account_number = db.Column(db.String(40), nullable=False)
    icon = db.Column(db.String(20), default='◇', nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    deposits = db.relationship('Deposit', backref='payment_method', lazy=True)
