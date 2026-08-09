from datetime import timedelta
import secrets
from models import db, Advertisement, AdWatch, AdWatchEvent, Simulation, Transaction, Notification, utcnow
from services.wallet import get_or_create_wallet

DEFAULT_AD_LIMIT = 3
DEFAULT_DURATION = 30


def get_ad_limit():
    from models import SystemConfig
    config = SystemConfig.query.filter_by(key='ads_per_cycle').first()
    return max(1, int(config.value)) if config else DEFAULT_AD_LIMIT


def ensure_demo_ads():
    if Advertisement.query.filter_by(active=True).count() == 0:
        for index in range(1, 4):
            db.session.add(Advertisement(title=f'Demo Spotlight {index}', advertiser='ZETX Prototype Ads', duration_seconds=DEFAULT_DURATION, active=True))
        db.session.commit()
    for advertisement in Advertisement.query.all():
        if advertisement.duration_seconds < 30 or advertisement.duration_seconds > 180:
            advertisement.duration_seconds = min(180, max(30, advertisement.duration_seconds))
        if 'Demo' in advertisement.title:
            advertisement.title = advertisement.title.replace('Demo', 'Prototype')
        if 'Demo' in advertisement.advertiser:
            advertisement.advertiser = advertisement.advertiser.replace('Demo', 'Prototype')
    db.session.commit()


def cycle_watches(user):
    today = utcnow().date()
    return AdWatch.query.filter(AdWatch.user_id == user.id, AdWatch.started_at >= utcnow().replace(hour=0, minute=0, second=0, microsecond=0), AdWatch.status.in_(['COMPLETED', 'CLAIMED'])).all()


def start_watch(user, advertisement_id):
    simulation = Simulation.query.filter_by(user_id=user.id).order_by(Simulation.created_at.desc()).first()
    if not simulation:
        raise ValueError('Start a prototype simulation before watching advertisements.')
    limit = get_ad_limit()
    if len(cycle_watches(user)) >= limit:
        raise ValueError('Daily prototype limit reached.')
    advertisement = Advertisement.query.filter_by(id=advertisement_id, active=True).first()
    if not advertisement:
        raise ValueError('That prototype advertisement is unavailable.')
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    active_session = AdWatch.query.filter_by(user_id=user.id, status='WATCHING').first()
    if active_session:
        if active_session.advertisement_id == advertisement.id:
            return active_session
        raise ValueError('Finish your current prototype advertisement first.')
    existing = AdWatch.query.filter(AdWatch.user_id == user.id, AdWatch.advertisement_id == advertisement.id, AdWatch.started_at >= today).first()
    if existing:
        if existing.status == 'WATCHING':
            return existing
        raise ValueError('This prototype advertisement has already been used today.')
    watch = AdWatch(user_id=user.id, advertisement_id=advertisement.id, session_token=secrets.token_urlsafe(32), started_at=utcnow(), status='WATCHING')
    db.session.add(watch)
    db.session.commit()
    return watch


def complete_watch(user, watch_id, session_token):
    watch = AdWatch.query.filter_by(id=watch_id, user_id=user.id).first()
    if not watch:
        raise ValueError('Prototype advertisement watch not found.')
    if not session_token or not secrets.compare_digest(watch.session_token or '', session_token):
        raise ValueError('Invalid advertisement session.')
    if watch.status != 'WATCHING':
        raise ValueError('This advertisement is no longer watchable.')
    if not AdWatchEvent.query.filter(AdWatchEvent.ad_watch_id == watch.id, AdWatchEvent.event_type.in_(['PLAY', 'PROGRESS'])).first():
        raise ValueError('Playback activity was not recorded for this advertisement.')
    now = utcnow()
    if now < watch.started_at + timedelta(seconds=watch.advertisement.duration_seconds):
        remaining = int((watch.started_at + timedelta(seconds=watch.advertisement.duration_seconds) - now).total_seconds())
        raise ValueError(f'Keep watching until the timer finishes ({remaining}s remaining).')
    watch.completed_at = now
    watch.status = 'COMPLETED'
    db.session.commit()
    return watch


def claim_watch(user, watch_id, session_token):
    watch = AdWatch.query.filter_by(id=watch_id, user_id=user.id).first()
    if not watch or not session_token or not secrets.compare_digest(watch.session_token or '', session_token) or watch.status != 'COMPLETED' or not watch.completed_at:
        raise ValueError('Complete the prototype advertisement before claiming.')
    simulation = Simulation.query.filter_by(user_id=user.id).order_by(Simulation.created_at.desc()).first()
    if not simulation:
        raise ValueError('A prototype simulation is required for rewards.')
    reward = round(simulation.starting_amount * 0.05, 2)
    wallet = get_or_create_wallet(user)
    wallet.balance = round(wallet.balance + reward, 2)
    wallet.updated_at = utcnow()
    transaction = Transaction(user_id=user.id, wallet_id=wallet.id, type='AD_REWARD', amount=reward, balance_after=wallet.balance, status='COMPLETED', description='Prototype advertisement reward — no real money')
    db.session.add(transaction)
    db.session.flush()
    watch.reward_amount = reward
    watch.claimed_at = utcnow()
    watch.status = 'CLAIMED'
    db.session.add(Notification(user_id=user.id, message=f'Prototype reward claimed: ETB {reward:,.2f}. No real money.'))
    db.session.commit()
    return watch, transaction


def record_watch_event(user, watch_id, session_token, event_type, position_seconds=0):
    watch = AdWatch.query.filter_by(id=watch_id, user_id=user.id).first()
    if not watch or not session_token or not secrets.compare_digest(watch.session_token or '', session_token):
        raise ValueError('Invalid advertisement session.')
    if event_type not in {'START', 'PLAY', 'PAUSE', 'PROGRESS', 'COMPLETED', 'CLAIMED'}:
        raise ValueError('Invalid video event.')
    try:
        position = max(0, min(float(position_seconds), float(watch.advertisement.duration_seconds)))
    except (TypeError, ValueError):
        position = 0
    db.session.add(AdWatchEvent(ad_watch_id=watch.id, event_type=event_type, position_seconds=round(position, 2)))
    db.session.commit()
    return watch