import os
import hmac
import secrets
import uuid
from functools import wraps
from flask import Flask, jsonify, redirect, render_template, request, session, url_for, flash
from flask import abort
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
from models import db, User, Simulation, Transaction, AdCompletion, Notification, Wallet, Deposit, Withdrawal, Advertisement, AdWatch, SystemConfig, PaymentMethod, utcnow
from services.simulation import start_simulation, apply_due_growth, complete_ad, demo_withdrawal
from services.wallet import create_wallet_transaction, wallet_summary, get_or_create_wallet, ensure_payment_methods
from services.ads import ensure_demo_ads, get_ad_limit, start_watch, complete_watch, claim_watch, record_watch_event

load_dotenv()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv('SECRET_KEY', 'dev-only-change-this-secret'),
        SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL', 'sqlite:///bini_invest.db'),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        MAX_CONTENT_LENGTH=50 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)
    app.jinja_env.globals['min'] = min

    @app.before_request
    def protect_post_requests():
        if request.method != 'POST':
            return
        expected = session.get('csrf_token')
        provided = request.form.get('csrf_token') or request.headers.get('X-CSRFToken')
        if not expected or not provided or not hmac.compare_digest(expected, provided):
            if request.path.startswith('/api/'):
                return jsonify(error='Invalid CSRF token.'), 400
            abort(400, description='Invalid CSRF token.')

    with app.app_context():
        db.create_all()
        upgrade_schema()
        ensure_demo_ads()
        ensure_payment_methods()
        if not SystemConfig.query.filter_by(key='ads_per_cycle').first():
            db.session.add(SystemConfig(key='ads_per_cycle', value='3'))
            db.session.commit()

    def current_user():
        user_id = session.get('user_id')
        return db.session.get(User, user_id) if user_id else None

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user():
                if request.path.startswith('/api/'):
                    return jsonify(error='Authentication required.'), 401
                return redirect(url_for('login'))
            return view(*args, **kwargs)
        return wrapped

    def serialize_transaction(tx):
        return {'id': tx.id, 'prototype_id': tx.prototype_id, 'type': tx.type, 'amount': tx.amount, 'balance_after': tx.balance_after, 'status': tx.status, 'created_at': tx.created_at.isoformat(), 'description': tx.description}

    def serialize_notification(item):
        return {'id': item.id, 'message': item.message, 'read': item.read, 'created_at': item.created_at.isoformat()}

    def serialize_ad_watch(watch):
        return {'id': watch.id, 'advertisement_id': watch.advertisement_id, 'title': watch.advertisement.title, 'advertiser': watch.advertisement.advertiser, 'video_url': watch.advertisement.video_url, 'duration_seconds': watch.advertisement.duration_seconds, 'started_at': watch.started_at.isoformat(), 'completed_at': watch.completed_at.isoformat() if watch.completed_at else None, 'claimed_at': watch.claimed_at.isoformat() if watch.claimed_at else None, 'reward_amount': watch.reward_amount, 'status': watch.status, 'session_token': watch.session_token}

    def settle(simulation):
        apply_due_growth(simulation)
        return simulation

    @app.context_processor
    def inject_globals():
        session.setdefault('csrf_token', secrets.token_urlsafe(32))
        return {'current_user': current_user(), 'utcnow': utcnow, 'csrf_token': session['csrf_token']}

    @app.route('/')
    def landing():
        return render_template('landing.html')

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            email = request.form.get('email', '').strip().lower()
            password = request.form.get('password', '')
            if len(username) < 3 or len(password) < 8 or '@' not in email:
                flash('Use a valid username, email, and password of at least 8 characters.', 'error')
            elif User.query.filter((User.username == username) | (User.email == email)).first():
                flash('That username or email is already registered.', 'error')
            else:
                referral = request.form.get('referral_code', '').strip().upper()
                inviter = User.query.filter_by(referral_code=referral).first() if referral else None
                user = User(username=username, email=email, referral_code=make_referral_code(), referred_by_id=inviter.id if inviter else None)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                session['user_id'] = user.id
                return redirect(url_for('dashboard'))
        return render_template('register_plus.html')

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            user = User.query.filter_by(email=request.form.get('email', '').strip().lower()).first()
            if user and user.check_password(request.form.get('password', '')):
                csrf_token = session.get('csrf_token')
                session.clear()
                session['user_id'] = user.id
                session['csrf_token'] = csrf_token or secrets.token_urlsafe(32)
                return redirect(url_for('dashboard'))
            flash('Email or password not recognised.', 'error')
        return render_template('auth.html', mode='login')

    @app.get('/logout')
    def logout():
        session.clear()
        return redirect(url_for('landing'))

    @app.get('/dashboard')
    @login_required
    def dashboard():
        user = current_user()
        simulation = Simulation.query.filter_by(user_id=user.id).order_by(Simulation.created_at.desc()).first()
        if simulation:
            settle(simulation)
        transactions = Transaction.query.join(Simulation).filter(Simulation.user_id == user.id).order_by(Transaction.created_at.desc()).limit(8).all()
        progress_pct = min(100, (simulation.current_balance / simulation.target_amount) * 100) if simulation else 0
        notifications = Notification.query.filter_by(user_id=user.id).order_by(Notification.created_at.desc()).limit(5).all()
        template = 'wallet_dashboard.html' if simulation else 'dashboard.html'
        wallet, _, ad_rewards, deposited, withdrawn = wallet_summary(user)
        return render_template(template, simulation=simulation, transactions=transactions, notifications=notifications, progress_pct=progress_pct, wallet=wallet, ad_rewards=ad_rewards, deposited=deposited, withdrawn=withdrawn)

    @app.get('/activity')
    @login_required
    def activity():
        items = Transaction.query.join(Simulation).filter(Simulation.user_id == current_user().id).order_by(Transaction.created_at.desc()).all()
        tx_type = request.args.get('type')
        search = request.args.get('q', '').strip().lower()
        if tx_type:
            items = [item for item in items if item.type == tx_type]
        if search:
            items = [item for item in items if search in item.description.lower() or search in item.type.lower()]
        return render_template('activity.html', transactions=items)

    @app.get('/wallet')
    @login_required
    def wallet_page():
        wallet, simulation, ad_rewards, deposited, withdrawn = wallet_summary(current_user())
        transactions = Transaction.query.filter_by(wallet_id=wallet.id).order_by(Transaction.created_at.desc()).all()
        return render_template('wallet_plus.html', wallet=wallet, simulation=simulation, transactions=transactions, ad_rewards=ad_rewards, deposited=deposited, withdrawn=withdrawn, payment_methods=PaymentMethod.query.filter_by(enabled=True).order_by(PaymentMethod.id.asc()).all())

    @app.get('/watch-earn')
    @login_required
    def watch_earn():
        ensure_demo_ads()
        user = current_user()
        watches = AdWatch.query.filter(AdWatch.user_id == user.id, AdWatch.started_at >= utcnow().replace(hour=0, minute=0, second=0, microsecond=0)).order_by(AdWatch.started_at.desc()).all()
        ads = Advertisement.query.filter_by(active=True).order_by(Advertisement.id.asc()).all()
        simulation = Simulation.query.filter_by(user_id=user.id).order_by(Simulation.created_at.desc()).first()
        completed = [watch for watch in watches if watch.status in ('COMPLETED', 'CLAIMED')]
        return render_template('watch_earn.html', ads=ads, watches=watches, completed=len(completed), limit=get_ad_limit(), simulation=simulation)

    @app.get('/profile')
    @login_required
    def profile():
        return render_template('profile_plus.html', invited_users=User.query.filter_by(referred_by_id=current_user().id).count())

    @app.post('/settings')
    @login_required
    def settings_update():
        user = current_user()
        password = request.form.get('password', '')
        if password and len(password) < 8:
            flash('New password must be at least 8 characters.', 'error')
        elif password:
            user.set_password(password); flash('Password updated.', 'success')
        user.notifications_enabled = request.form.get('notifications') == 'on'
        db.session.commit()
        return redirect(url_for('profile'))

    @app.post('/account/delete')
    @login_required
    def delete_account():
        db.session.delete(current_user()); db.session.commit(); session.clear()
        return redirect(url_for('landing'))

    @app.get('/help')
    def help_page():
        return render_template('help.html')

    @app.get('/admin')
    @login_required
    def admin():
        user = current_user()
        if not user.is_admin:
            return redirect(url_for('dashboard'))
        simulations = Simulation.query.order_by(Simulation.updated_at.desc()).all()
        return render_template('admin_plus.html', users=User.query.count(), simulations=Simulation.query.count(), balance=sum(s.current_balance for s in simulations), completed=Simulation.query.filter_by(status='CLOSED').count(), withdrawals=Transaction.query.filter(Transaction.type.in_(['DEMO_WITHDRAWAL', 'SIMULATED_WITHDRAWAL'])).count(), activity=Transaction.query.order_by(Transaction.created_at.desc()).limit(10).all(), ad_limit=get_ad_limit())

    @app.get('/admin/advertisements')
    @login_required
    def admin_advertisements():
        if not current_user().is_admin:
            return redirect(url_for('dashboard'))
        return render_template('admin_ads_video.html', advertisements=Advertisement.query.order_by(Advertisement.id.asc()).all())

    @app.get('/admin/payment-methods')
    @login_required
    def admin_payment_methods():
        if not current_user().is_admin:
            return redirect(url_for('dashboard'))
        ensure_payment_methods()
        return render_template('admin_payments.html', payment_methods=PaymentMethod.query.order_by(PaymentMethod.id.asc()).all())

    @app.post('/api/register')
    def api_register():
        data = request.get_json(silent=True) or {}
        username, email, password = str(data.get('username', '')).strip(), str(data.get('email', '')).strip().lower(), str(data.get('password', ''))
        if len(username) < 3 or len(password) < 8 or '@' not in email:
            return jsonify(error='Valid username, email, and 8+ character password required.'), 400
        if User.query.filter((User.username == username) | (User.email == email)).first():
            return jsonify(error='Username or email already exists.'), 409
        referral = str(data.get('referral_code', '')).strip().upper()
        inviter = User.query.filter_by(referral_code=referral).first() if referral else None
        user = User(username=username, email=email, referral_code=make_referral_code(), referred_by_id=inviter.id if inviter else None); user.set_password(password); db.session.add(user); db.session.commit(); session['user_id'] = user.id
        return jsonify(message='Registered', user={'id': user.id, 'username': user.username}), 201

    @app.post('/api/login')
    def api_login():
        data = request.get_json(silent=True) or {}
        user = User.query.filter_by(email=str(data.get('email', '')).strip().lower()).first()
        if not user or not user.check_password(str(data.get('password', ''))):
            return jsonify(error='Invalid credentials.'), 401
        csrf_token = session.get('csrf_token')
        session.clear(); session['user_id'] = user.id; session['csrf_token'] = csrf_token or secrets.token_urlsafe(32)
        return jsonify(message='Logged in')

    @app.post('/api/logout')
    def api_logout():
        session.clear(); return jsonify(message='Logged out')

    @app.get('/api/dashboard')
    @login_required
    def api_dashboard():
        user = current_user(); simulation = Simulation.query.filter_by(user_id=user.id).order_by(Simulation.created_at.desc()).first()
        if not simulation: return jsonify(simulation=None, transactions=[], notifications=[])
        settle(simulation)
        notifications = Notification.query.filter_by(user_id=user.id).order_by(Notification.created_at.desc()).limit(8).all()
        return jsonify(simulation=serialize_simulation(simulation), transactions=[serialize_transaction(t) for t in simulation.transactions[-20:][::-1]], notifications=[serialize_notification(n) for n in notifications])

    @app.get('/api/wallet')
    @login_required
    def api_wallet():
        wallet, simulation, ad_rewards, deposited, withdrawn = wallet_summary(current_user())
        return jsonify(wallet={'id': wallet.id, 'balance': wallet.balance, 'original_simulation': simulation.starting_amount if simulation else 0, 'simulated_profit': round((simulation.current_balance - simulation.starting_amount), 2) if simulation else 0, 'ad_rewards': ad_rewards, 'total_deposited': deposited, 'total_withdrawn': withdrawn, 'simulation_status': simulation.status if simulation else 'NOT_STARTED'})

    @app.get('/api/wallet/transactions')
    @login_required
    def api_wallet_transactions():
        wallet = get_or_create_wallet(current_user())
        return jsonify(transactions=[serialize_transaction(tx) for tx in Transaction.query.filter_by(wallet_id=wallet.id).order_by(Transaction.created_at.desc()).all()])

    @app.post('/api/wallet/deposit')
    @login_required
    def api_wallet_deposit():
        data = request.get_json(silent=True) or {}
        try: wallet, tx = create_wallet_transaction(current_user(), data.get('amount'), data.get('method'), 'DEPOSIT', data.get('payment_method_id'))
        except (TypeError, ValueError) as exc: return jsonify(error=str(exc)), 400
        return jsonify(message='Deposit added to prototype wallet. Prototype payment details only.', transaction=serialize_transaction(tx), prototype_transaction_id=tx.prototype_id, balance=wallet.balance), 201

    @app.post('/api/wallet/withdraw')
    @login_required
    def api_wallet_withdraw():
        data = request.get_json(silent=True) or {}
        try: wallet, tx = create_wallet_transaction(current_user(), data.get('amount'), data.get('method'), 'WITHDRAWAL')
        except (TypeError, ValueError) as exc: return jsonify(error=str(exc)), 400
        return jsonify(message='PROTOTYPE WITHDRAWAL COMPLETED — NO REAL MONEY WAS MOVED', transaction=serialize_transaction(tx), balance=wallet.balance), 201

    @app.get('/api/payment-methods')
    @login_required
    def api_payment_methods():
        ensure_payment_methods()
        return jsonify(payment_methods=[serialize_payment_method(method) for method in PaymentMethod.query.filter_by(enabled=True).order_by(PaymentMethod.id.asc()).all()])

    @app.get('/api/watch-earn')
    @login_required
    def api_watch_earn():
        ensure_demo_ads()
        user = current_user()
        today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        watches = AdWatch.query.filter(AdWatch.user_id == user.id, AdWatch.started_at >= today).order_by(AdWatch.started_at.desc()).all()
        return jsonify(limit=get_ad_limit(), ads=[{'id': ad.id, 'title': ad.title, 'advertiser': ad.advertiser, 'video_url': ad.video_url, 'duration_seconds': ad.duration_seconds} for ad in Advertisement.query.filter_by(active=True).all()], watches=[serialize_ad_watch(watch) for watch in watches])

    @app.post('/api/watch-earn/<int:advertisement_id>/start')
    @login_required
    def api_watch_start(advertisement_id):
        try: watch = start_watch(current_user(), advertisement_id)
        except ValueError as exc: return jsonify(error=str(exc)), 409
        return jsonify(watch=serialize_ad_watch(watch)), 201

    @app.post('/api/watch-earn/<int:watch_id>/complete')
    @login_required
    def api_watch_complete(watch_id):
        try: watch = complete_watch(current_user(), watch_id, request.headers.get('X-Ad-Session'))
        except ValueError as exc: return jsonify(error=str(exc)), 409
        return jsonify(message='Advertisement completed. Claim your prototype reward.', watch=serialize_ad_watch(watch))

    @app.post('/api/watch-earn/<int:watch_id>/claim')
    @login_required
    def api_watch_claim(watch_id):
        try: watch, transaction = claim_watch(current_user(), watch_id, request.headers.get('X-Ad-Session'))
        except ValueError as exc: return jsonify(error=str(exc)), 409
        return jsonify(message='PROTOTYPE REWARD — NO REAL MONEY', watch=serialize_ad_watch(watch), transaction=serialize_transaction(transaction))

    @app.post('/api/watch-earn/<int:watch_id>/events')
    @login_required
    def api_watch_event(watch_id):
        data = request.get_json(silent=True) or {}
        try: watch = record_watch_event(current_user(), watch_id, request.headers.get('X-Ad-Session'), str(data.get('event', '')).upper(), data.get('position_seconds', 0))
        except ValueError as exc: return jsonify(error=str(exc)), 409
        return jsonify(event_recorded=True, status=watch.status)

    @app.post('/api/admin/ad-limit')
    @login_required
    def api_admin_ad_limit():
        if not current_user().is_admin:
            return jsonify(error='Admin access required.'), 403
        data = request.get_json(silent=True) or {}
        try: limit = int(data.get('limit', 0))
        except (TypeError, ValueError): limit = 0
        if limit < 1 or limit > 20:
            return jsonify(error='Demo ad limit must be between 1 and 20.'), 400
        config = SystemConfig.query.filter_by(key='ads_per_cycle').first() or SystemConfig(key='ads_per_cycle')
        config.value = str(limit); db.session.add(config); db.session.commit()
        return jsonify(limit=limit, message='Demo ad limit updated.')

    @app.post('/api/admin/advertisements')
    @login_required
    def api_admin_ad_create():
        if not current_user().is_admin: return jsonify(error='Admin access required.'), 403
        data = request.get_json(silent=True) or {}
        try: duration = int(data.get('duration_seconds', 0))
        except (TypeError, ValueError): duration = 0
        title, advertiser = str(data.get('title', '')).strip(), str(data.get('advertiser', '')).strip()
        if not title or not advertiser or duration < 30 or duration > 180:
            return jsonify(error='Title, advertiser, and duration from 30 to 180 seconds are required.'), 400
        ad = Advertisement(title=title, advertiser=advertiser, duration_seconds=duration, active=True); db.session.add(ad); db.session.commit()
        return jsonify(id=ad.id, message='Prototype advertisement created.'), 201

    @app.post('/api/admin/advertisements/upload')
    @login_required
    def api_admin_ad_upload():
        if not current_user().is_admin: return jsonify(error='Admin access required.'), 403
        file = request.files.get('video')
        title, advertiser = request.form.get('title', '').strip(), request.form.get('advertiser', '').strip()
        try: duration = int(request.form.get('duration_seconds', 0))
        except (TypeError, ValueError): duration = 0
        if not file or not title or not advertiser or duration < 30 or duration > 180:
            return jsonify(error='Title, advertiser, video, and a duration from 30 to 180 seconds are required.'), 400
        original = secure_filename(file.filename or '')
        extension = os.path.splitext(original)[1].lower()
        if extension not in {'.mp4', '.webm'}:
            return jsonify(error='Only MP4 and WebM video files are allowed.'), 400
        if file.content_length and file.content_length > app.config['MAX_CONTENT_LENGTH']:
            return jsonify(error='Video file must be 50 MB or smaller.'), 400
        folder = os.path.join(app.root_path, 'static', 'videos', 'ads'); os.makedirs(folder, exist_ok=True)
        filename = f'{uuid.uuid4().hex}{extension}'; file.save(os.path.join(folder, filename))
        ad = Advertisement(title=title, advertiser=advertiser, video_url=url_for('static', filename=f'videos/ads/{filename}'), duration_seconds=duration, active=True)
        db.session.add(ad); db.session.commit()
        return jsonify(id=ad.id, video_url=ad.video_url, message='Prototype video advertisement uploaded.'), 201

    @app.post('/api/admin/advertisements/<int:advertisement_id>')
    @login_required
    def api_admin_ad_update(advertisement_id):
        if not current_user().is_admin: return jsonify(error='Admin access required.'), 403
        ad = db.session.get(Advertisement, advertisement_id)
        if not ad: return jsonify(error='Advertisement not found.'), 404
        data = request.get_json(silent=True) or {}
        try: duration = int(data.get('duration_seconds', ad.duration_seconds))
        except (TypeError, ValueError): duration = 0
        if duration < 30 or duration > 180: return jsonify(error='Duration must be between 30 and 180 seconds.'), 400
        ad.title = str(data.get('title', ad.title)).strip() or ad.title; ad.advertiser = str(data.get('advertiser', ad.advertiser)).strip() or ad.advertiser; ad.duration_seconds = duration; ad.active = bool(data.get('active', ad.active)); db.session.commit()
        return jsonify(message='Prototype advertisement updated.')

    @app.delete('/api/admin/advertisements/<int:advertisement_id>')
    @login_required
    def api_admin_ad_delete(advertisement_id):
        if not current_user().is_admin: return jsonify(error='Admin access required.'), 403
        ad = db.session.get(Advertisement, advertisement_id)
        if not ad: return jsonify(error='Advertisement not found.'), 404
        if ad.watches: return jsonify(error='Ads with watch history can only be deactivated.'), 409
        if ad.video_url:
            path = os.path.join(app.root_path, ad.video_url.lstrip('/').replace('/', os.sep))
            if os.path.isfile(path): os.remove(path)
        db.session.delete(ad); db.session.commit()
        return jsonify(message='Prototype advertisement deleted.')

    @app.post('/api/admin/payment-methods/<int:method_id>')
    @login_required
    def api_admin_payment_method_update(method_id):
        if not current_user().is_admin: return jsonify(error='Admin access required.'), 403
        method = db.session.get(PaymentMethod, method_id)
        if not method: return jsonify(error='Payment method not found.'), 404
        data = request.get_json(silent=True) or {}
        method.display_name = str(data.get('display_name', method.display_name)).strip() or method.display_name
        method.demo_account_name = str(data.get('demo_account_name', method.demo_account_name)).strip() or method.demo_account_name
        method.demo_account_number = str(data.get('demo_account_number', method.demo_account_number)).strip() or method.demo_account_number
        method.icon = str(data.get('icon', method.icon)).strip() or method.icon
        if 'enabled' in data: method.enabled = bool(data['enabled'])
        db.session.commit()
        return jsonify(message='Prototype payment method updated.')

    @app.post('/api/simulations')
    @login_required
    def api_start():
        data = request.get_json(silent=True) or {}
        try: amount = float(data.get('amount', 0))
        except (TypeError, ValueError): amount = 0
        if amount < 100 or amount > 100000000: return jsonify(error='Amount must be between 100 ETB and 100,000,000 ETB.'), 400
        try: simulation = start_simulation(current_user(), round(amount, 2))
        except ValueError as exc: return jsonify(error=str(exc)), 409
        return jsonify(simulation=serialize_simulation(simulation)), 201

    @app.get('/api/simulations/')
    @login_required
    def api_simulations():
        items = Simulation.query.filter_by(user_id=current_user().id).order_by(Simulation.created_at.desc()).all()
        for item in items: settle(item)
        return jsonify(simulations=[serialize_simulation(item) for item in items])

    @app.get('/api/simulations/<int:simulation_id>/transactions')
    @login_required
    def api_transactions(simulation_id):
        simulation = Simulation.query.filter_by(id=simulation_id, user_id=current_user().id).first_or_404(); settle(simulation)
        return jsonify(transactions=[serialize_transaction(t) for t in Transaction.query.filter_by(simulation_id=simulation.id).order_by(Transaction.created_at.desc()).all()])

    @app.post('/api/simulations/<int:simulation_id>/demo-withdrawal')
    @login_required
    def api_withdrawal(simulation_id):
        simulation = Simulation.query.filter_by(id=simulation_id, user_id=current_user().id).first_or_404()
        try: amount = demo_withdrawal(simulation, current_user())
        except ValueError as exc: return jsonify(error=str(exc)), 400
        return jsonify(message='Prototype withdrawal recorded. No funds were sent.', amount=amount)

    @app.post('/api/simulations/<int:simulation_id>/ads/<int:ad_number>')
    @login_required
    def api_ad_complete(simulation_id, ad_number):
        simulation = Simulation.query.filter_by(id=simulation_id, user_id=current_user().id).first_or_404()
        try: reward = complete_ad(simulation, current_user(), ad_number)
        except ValueError as exc: return jsonify(error=str(exc)), 409
        return jsonify(message=f'Advertisement {ad_number}/3 completed.', ad_number=ad_number, reward=reward, ads_completed=simulation.ads_completed)

    @app.get('/api/transactions')
    @login_required
    def api_all_transactions():
        query = Transaction.query.join(Simulation).filter(Simulation.user_id == current_user().id)
        tx_type = request.args.get('type')
        if tx_type: query = query.filter(Transaction.type == tx_type)
        return jsonify(transactions=[serialize_transaction(t) for t in query.order_by(Transaction.created_at.desc()).all()])

    @app.get('/api/referrals')
    @login_required
    def api_referrals():
        user = current_user()
        return jsonify(referral_code=user.referral_code, invited_users=User.query.filter_by(referred_by_id=user.id).count())

    @app.post('/api/notifications/<int:notification_id>/read')
    @login_required
    def api_notification_read(notification_id):
        item = Notification.query.filter_by(id=notification_id, user_id=current_user().id).first_or_404(); item.read = True; db.session.commit()
        return jsonify(message='Notification marked read.')

    @app.get('/api/calculator')
    def api_calculator():
        try: amount = max(0, float(request.args.get('amount', 0))); periods = min(100, max(0, int(request.args.get('periods', 0))))
        except (TypeError, ValueError): return jsonify(error='Invalid calculator inputs.'), 400
        balance = round(amount * ((1 + 0.20) ** periods), 2)
        return jsonify(starting_amount=amount, balance=balance, profit=round(balance - amount, 2), periods=periods)

    return app


def serialize_simulation(simulation):
    return {'id': simulation.id, 'starting_amount': simulation.starting_amount, 'current_balance': simulation.current_balance, 'target_amount': simulation.target_amount, 'growth_rate': simulation.growth_rate, 'interval_days': simulation.interval_days, 'next_growth_at': simulation.next_growth_at.isoformat(), 'status': simulation.status, 'ads_completed': simulation.ads_completed, 'created_at': simulation.created_at.isoformat()}


def serialize_payment_method(method):
    return {'id': method.id, 'name': method.name, 'type': method.type, 'display_name': method.display_name, 'enabled': method.enabled, 'demo_account_name': method.demo_account_name, 'demo_account_number': method.demo_account_number, 'icon': method.icon}


def make_referral_code():
    while True:
        code = 'ZETX-' + secrets.token_hex(3).upper()
        if not User.query.filter_by(referral_code=code).first():
            return code


def upgrade_schema():
    inspector = db.inspect(db.engine)
    transaction_columns = inspector.get_columns('transaction')
    simulation_column = next(column for column in transaction_columns if column['name'] == 'simulation_id')
    if not simulation_column['nullable']:
        db.session.execute(db.text('PRAGMA foreign_keys=OFF'))
        db.session.execute(db.text('CREATE TABLE "transaction_new" (id INTEGER PRIMARY KEY, simulation_id INTEGER, amount FLOAT NOT NULL, balance_after FLOAT NOT NULL, created_at DATETIME NOT NULL, description VARCHAR(255) NOT NULL, type VARCHAR(30) NOT NULL, user_id INTEGER, wallet_id INTEGER, status VARCHAR(30) NOT NULL DEFAULT \'COMPLETED\', FOREIGN KEY(simulation_id) REFERENCES simulation(id), FOREIGN KEY(user_id) REFERENCES user(id), FOREIGN KEY(wallet_id) REFERENCES wallet(id))'))
        db.session.execute(db.text('INSERT INTO "transaction_new" (id, simulation_id, amount, balance_after, created_at, description, type) SELECT id, simulation_id, amount, balance_after, created_at, description, type FROM "transaction"'))
        db.session.execute(db.text('DROP TABLE "transaction"'))
        db.session.execute(db.text('ALTER TABLE "transaction_new" RENAME TO "transaction"'))
        db.session.execute(db.text('PRAGMA foreign_keys=ON'))
        db.session.commit()
        inspector = db.inspect(db.engine)
    additions = {'user': [('referral_code', 'VARCHAR(20)'), ('referred_by_id', 'INTEGER'), ('notifications_enabled', 'BOOLEAN NOT NULL DEFAULT 1')], 'simulation': [('ads_completed', 'INTEGER NOT NULL DEFAULT 0')], 'transaction': [('user_id', 'INTEGER'), ('wallet_id', 'INTEGER'), ('status', "VARCHAR(30) NOT NULL DEFAULT 'COMPLETED'" ), ('prototype_id', 'VARCHAR(40)')], 'deposit': [('payment_method_id', 'INTEGER')], 'ad_watch': [('session_token', 'VARCHAR(64)')], 'advertisement': [('video_url', 'VARCHAR(255)')]}
    quote = db.engine.dialect.identifier_preparer.quote
    for table, columns in additions.items():
        existing = {column['name'] for column in inspector.get_columns(table)}
        for name, definition in columns:
            if name not in existing:
                db.session.execute(db.text(f'ALTER TABLE {quote(table)} ADD COLUMN {quote(name)} {definition}'))
    db.session.commit()
    for user in User.query.filter_by(referral_code=None).all():
        user.referral_code = make_referral_code()
    db.session.commit()


app = create_app()

if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG', '0') == '1')
