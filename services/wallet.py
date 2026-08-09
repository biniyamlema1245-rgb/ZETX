from models import db, Wallet, Transaction, Deposit, Withdrawal, Simulation, AdCompletion, PaymentMethod, utcnow

DEMO_METHODS = {'Prototype Bank', 'Prototype Mobile Money', 'Prototype Wallet'}
DEFAULT_PAYMENT_METHODS = [
    ('Telebirr', 'MOBILE_MONEY', 'Telebirr', 'BINI INVEST PROTOTYPE', '09XX XXX XXX', '⌁'),
    ('CBE', 'BANK', 'Commercial Bank of Ethiopia', 'BINI INVEST PROTOTYPE', '0000000000', '▣'),
    ('Abyssinia', 'BANK', 'Bank of Abyssinia', 'BINI INVEST PROTOTYPE', '0000000000', '◇'),
    ('Dashen', 'BANK', 'Dashen Bank', 'BINI INVEST PROTOTYPE', '0000000000', '◈'),
    ('Awash', 'BANK', 'Awash Bank', 'BINI INVEST PROTOTYPE', '0000000000', '△'),
    ('Nib', 'BANK', 'Nib International Bank', 'BINI INVEST PROTOTYPE', '0000000000', '○'),
]


def ensure_payment_methods():
    for name, method_type, display_name, account_name, account_number, icon in DEFAULT_PAYMENT_METHODS:
        method = PaymentMethod.query.filter_by(name=name).first()
        if not method:
            db.session.add(PaymentMethod(name=name, type=method_type, display_name=display_name, demo_account_name=account_name, demo_account_number=account_number, icon=icon, enabled=True))
    db.session.commit()


def get_or_create_wallet(user):
    wallet = Wallet.query.filter_by(user_id=user.id).first()
    if not wallet:
        wallet = Wallet(user_id=user.id, balance=0)
        db.session.add(wallet)
        db.session.flush()
    return wallet


def create_wallet_transaction(user, amount, method, kind, payment_method_id=None):
    amount = round(float(amount), 2)
    if amount <= 0 or amount > 100000000:
        raise ValueError('Amount must be greater than 0 and no more than 100,000,000 ETB.')
    if not payment_method_id and method in DEMO_METHODS:
        method = {'Prototype Bank': 'CBE', 'Prototype Mobile Money': 'Telebirr', 'Prototype Wallet': 'Telebirr'}[method]
    payment_method = PaymentMethod.query.filter_by(id=payment_method_id, enabled=True).first() if payment_method_id else PaymentMethod.query.filter((PaymentMethod.name == method) | (PaymentMethod.display_name == method), PaymentMethod.enabled.is_(True)).first()
    if not payment_method:
        raise ValueError('Choose an enabled prototype payment method.')
    method = payment_method.display_name
    wallet = get_or_create_wallet(user)
    if kind == 'DEPOSIT':
        wallet.balance = round(wallet.balance + amount, 2)
        description = f'Prototype deposit via {method} — no real money was moved'
        tx_type = 'DEPOSIT'
    else:
        if amount > wallet.balance:
            raise ValueError('Insufficient prototype wallet balance.')
        wallet.balance = round(wallet.balance - amount, 2)
        description = f'Prototype withdrawal via {method} — no real money was moved'
        tx_type = 'WITHDRAWAL'
    wallet.updated_at = utcnow()
    transaction = Transaction(user_id=user.id, wallet_id=wallet.id, type=tx_type, amount=amount, balance_after=wallet.balance, status='COMPLETED', description=description)
    db.session.add(transaction)
    db.session.flush()
    if kind == 'DEPOSIT':
        transaction.prototype_id = f'ZETX-DEP-{transaction.id:06d}'
        record = Deposit(user_id=user.id, amount=amount, method=method, payment_method_id=payment_method.id, status='COMPLETED', transaction_id=transaction.id)
    else:
        transaction.prototype_id = f'ZETX-WD-{transaction.id:06d}'
        record = Withdrawal(user_id=user.id, amount=amount, method=method, status='COMPLETED', transaction_id=transaction.id)
    db.session.add(record)
    db.session.commit()
    return wallet, transaction


def wallet_summary(user):
    wallet = get_or_create_wallet(user)
    simulation = Simulation.query.filter_by(user_id=user.id).order_by(Simulation.created_at.desc()).first()
    ad_rewards = sum(tx.amount for tx in Transaction.query.join(Simulation).filter(Simulation.user_id == user.id, Transaction.type == 'AD_REWARD').all())
    deposited = sum(tx.amount for tx in Transaction.query.filter_by(wallet_id=wallet.id, type='DEPOSIT').all())
    withdrawn = sum(tx.amount for tx in Transaction.query.filter_by(wallet_id=wallet.id, type='WITHDRAWAL').all())
    simulated_withdrawn = sum(tx.amount for sim in Simulation.query.filter_by(user_id=user.id).all() for tx in sim.transactions if tx.type == 'SIMULATED_WITHDRAWAL')
    return wallet, simulation, ad_rewards, deposited, withdrawn + simulated_withdrawn
