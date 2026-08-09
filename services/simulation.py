from datetime import timedelta
from models import db, Simulation, Transaction, AdCompletion, Notification, utcnow

GROWTH_RATE = 0.20
INTERVAL_DAYS = 3
TARGET_MULTIPLIER = 2


def apply_due_growth(simulation, now=None):
    now = now or utcnow()
    if simulation.status != 'ACTIVE':
        return 0

    events = 0
    while simulation.next_growth_at <= now and simulation.current_balance < simulation.target_amount:
        growth = round(simulation.current_balance * simulation.growth_rate, 2)
        simulation.current_balance = round(simulation.current_balance + growth, 2)
        events += 1
        db.session.add(Transaction(
            simulation_id=simulation.id,
            type='SIMULATED_GROWTH',
            amount=growth,
            balance_after=simulation.current_balance,
            description=f'{int(simulation.growth_rate * 100)}% simulated growth event',
        ))
        if simulation.current_balance >= simulation.target_amount:
            simulation.current_balance = round(simulation.current_balance, 2)
            simulation.status = 'TARGET_REACHED'
            simulation.next_growth_at = now
            break
        simulation.next_growth_at += timedelta(days=simulation.interval_days)

    if events:
        simulation.updated_at = now
        db.session.commit()
    return events


def start_simulation(user, amount):
    active = Simulation.query.filter_by(user_id=user.id, status='ACTIVE').first()
    if active:
        raise ValueError('You already have an active simulation.')
    now = utcnow()
    simulation = Simulation(
        user_id=user.id,
        starting_amount=amount,
        current_balance=amount,
        target_amount=round(amount * TARGET_MULTIPLIER, 2),
        growth_rate=GROWTH_RATE,
        interval_days=INTERVAL_DAYS,
        next_growth_at=now + timedelta(days=INTERVAL_DAYS),
        status='ACTIVE',
    )
    db.session.add(simulation)
    db.session.flush()
    db.session.add(Transaction(
        simulation_id=simulation.id,
        type='SIMULATION_START',
        amount=amount,
        balance_after=amount,
        description='Simulation started with fictional funds',
    ))
    db.session.add(Notification(user_id=user.id, message='Your prototype simulation has started.'))
    db.session.commit()
    return simulation


def complete_ad(simulation, user, ad_number):
    apply_due_growth(simulation)
    if simulation.status != 'TARGET_REACHED':
        raise ValueError('Your simulation must reach the 2x target before ads can be completed.')
    if ad_number not in (1, 2, 3):
        raise ValueError('Invalid advertisement number.')
    if AdCompletion.query.filter_by(simulation_id=simulation.id, ad_number=ad_number).first():
        raise ValueError('This advertisement has already been completed.')
    if AdCompletion.query.filter_by(simulation_id=simulation.id).count() != ad_number - 1:
        raise ValueError('Complete the advertisements in order.')
    reward = round(simulation.starting_amount * 0.05, 2)
    db.session.add(AdCompletion(simulation_id=simulation.id, ad_number=ad_number, reward_amount=reward))
    simulation.ads_completed = ad_number
    db.session.add(Transaction(simulation_id=simulation.id, type='AD_REWARD', amount=reward, balance_after=simulation.current_balance, description=f'Prototype advertising reward {ad_number}/3 — no real money'))
    db.session.add(Notification(user_id=user.id, message=f'You have completed advertisement {ad_number}/3.'))
    db.session.commit()
    return reward


def demo_withdrawal(simulation, user):
    apply_due_growth(simulation)
    if simulation.status != 'TARGET_REACHED':
        raise ValueError('The 2x target has not been reached yet.')
    if simulation.ads_completed != 3:
        raise ValueError('Complete all 3 simulated advertisements first.')
    ad_rewards = sum(item.reward_amount for item in AdCompletion.query.filter_by(simulation_id=simulation.id).all())
    amount = round(simulation.current_balance + ad_rewards, 2)
    db.session.add(Transaction(
        simulation_id=simulation.id,
        type='SIMULATED_WITHDRAWAL',
        amount=amount,
        balance_after=0,
        description='Prototype withdrawal completed — no real funds were sent',
    ))
    simulation.status = 'CLOSED'
    simulation.current_balance = 0
    simulation.updated_at = utcnow()
    db.session.add(Notification(user_id=user.id, message='Prototype withdrawal completed. No real funds were sent.'))
    db.session.commit()
    return amount
