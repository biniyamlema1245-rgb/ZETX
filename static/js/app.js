document.addEventListener('DOMContentLoaded', () => {
  const money = value => `ETB ${Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
  document.querySelectorAll('[data-modal-open]').forEach(button => button.addEventListener('click', () => { const modal = document.getElementById(button.dataset.modalOpen); modal?.classList.add('open'); if (button.dataset.modalOpen === 'depositModal') modal?.querySelectorAll('[data-deposit-step]').forEach(panel => { panel.hidden = panel.dataset.depositStep !== 'methods'; }); }));
  document.querySelectorAll('[data-modal-close]').forEach(button => button.addEventListener('click', () => button.closest('.modal')?.classList.remove('open')));
  document.querySelectorAll('.modal').forEach(modal => modal.addEventListener('click', event => { if (event.target === modal) modal.classList.remove('open'); }));
  const depositModal = document.querySelector('#depositModal');
  let selectedPaymentMethod = null;
  let selectedDepositAmount = 0;
  const showDepositStep = step => depositModal?.querySelectorAll('[data-deposit-step]').forEach(panel => { panel.hidden = panel.dataset.depositStep !== step; });
  document.querySelectorAll('[data-payment-method]').forEach(card => card.addEventListener('click', () => {
    selectedPaymentMethod = {id: Number(card.dataset.paymentMethod), name: card.dataset.methodName, accountName: card.dataset.accountName, accountNumber: card.dataset.accountNumber};
    depositModal.querySelector('[data-selected-name]').textContent = selectedPaymentMethod.name;
    depositModal.querySelector('[data-account-name]').textContent = selectedPaymentMethod.accountName;
    depositModal.querySelector('[data-account-number]').textContent = selectedPaymentMethod.accountNumber;
    showDepositStep('details');
  }));
  depositModal?.querySelector('[data-deposit-back]')?.addEventListener('click', () => showDepositStep('methods'));
  depositModal?.querySelector('[data-deposit-confirm-back]')?.addEventListener('click', () => showDepositStep('details'));
  depositModal?.querySelector('[data-deposit-details]')?.addEventListener('submit', event => {
    event.preventDefault(); selectedDepositAmount = Number(new FormData(event.currentTarget).get('amount'));
    if (!(selectedDepositAmount > 0)) return;
    depositModal.querySelector('[data-review-amount]').textContent = money(selectedDepositAmount);
    depositModal.querySelector('[data-review-method]').textContent = selectedPaymentMethod.name;
    showDepositStep('confirm');
  });
  depositModal?.querySelector('[data-confirm-deposit]')?.addEventListener('click', async event => {
    const button = event.currentTarget; button.disabled = true;
    const response = await fetch('/api/wallet/deposit', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify({amount: selectedDepositAmount, payment_method_id: selectedPaymentMethod.id})});
    const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to confirm prototype deposit.'); button.disabled = false; return; }
    depositModal.querySelector('[data-success-id]').textContent = data.prototype_transaction_id;
    depositModal.querySelector('[data-success-balance]').textContent = money(data.balance);
    showDepositStep('success');
  });
  document.querySelectorAll('[data-wallet-form]').forEach(form => form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]'); button.disabled = true;
    const payload = Object.fromEntries(new FormData(form));
    const response = await fetch(`/api/wallet/${form.dataset.walletForm}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify({amount: Number(payload.amount), method: payload.method})});
    const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to complete this prototype transaction.'); button.disabled = false; return; }
    alert(data.message); window.location.reload();
  }));
  document.querySelectorAll('[data-wallet-tilt]').forEach(scene => {
    const card = scene.querySelector('.wallet-card');
    const tilt = (x, y) => { const rect = scene.getBoundingClientRect(); const px = (x - rect.left) / rect.width - .5; const py = (y - rect.top) / rect.height - .5; card.style.transform = `rotateX(${(-py * 10).toFixed(2)}deg) rotateY(${(px * 14 - 9).toFixed(2)}deg)`; };
    scene.addEventListener('pointermove', event => tilt(event.clientX, event.clientY));
    scene.addEventListener('pointerleave', () => { card.style.transform = ''; });
  });
  const calcAmount = document.querySelector('#calcAmount');
  const calcPeriods = document.querySelector('#calcPeriods');
  const periodValue = document.querySelector('#periodValue');
  const updateCalculator = () => {
    if (!calcAmount || !calcPeriods) return;
    const amount = Math.max(0, Number(calcAmount.value) || 0);
    const periods = Number(calcPeriods.value) || 0;
    const balance = amount * Math.pow(1.2, periods);
    periodValue.textContent = periods;
    document.querySelector('#calcBalance').textContent = money(balance);
    document.querySelector('#calcProfit').textContent = money(balance - amount);
  };
  calcAmount?.addEventListener('input', updateCalculator); calcPeriods?.addEventListener('input', updateCalculator); updateCalculator();

  document.querySelectorAll('[data-countdown]').forEach(element => {
    const target = new Date(element.dataset.countdown).getTime();
    const tick = () => {
      const remaining = Math.max(0, target - Date.now());
      const days = Math.floor(remaining / 86400000); const hours = Math.floor((remaining % 86400000) / 3600000); const minutes = Math.floor((remaining % 3600000) / 60000); const seconds = Math.floor((remaining % 60000) / 1000);
      element.textContent = `${days}d ${String(hours).padStart(2, '0')}h ${String(minutes).padStart(2, '0')}m ${String(seconds).padStart(2, '0')}s`;
    }; tick(); setInterval(tick, 1000);
  });

  document.querySelector('#startForm')?.addEventListener('submit', async event => {
    event.preventDefault(); const button = event.currentTarget.querySelector('button'); button.disabled = true;
    const response = await fetch('/api/simulations', { method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content}, body: JSON.stringify({amount: Number(document.querySelector('#startAmount').value)}) });
    const data = await response.json(); if (!response.ok) { alert(data.error || 'Unable to start simulation.'); button.disabled = false; return; } window.location.reload();
  });

  document.querySelector('.cashout-btn')?.addEventListener('click', async event => {
    if (!confirm('Record a fictional prototype withdrawal? No real funds will be sent.')) return;
    const button = event.currentTarget; button.disabled = true;
    const response = await fetch(`/api/simulations/${button.dataset.simulationId}/demo-withdrawal`, {method: 'POST', headers: {'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content}}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to complete prototype withdrawal.'); button.disabled = false; return; } window.location.reload();
  });

  document.querySelectorAll('.ad-step:not(:disabled)').forEach(button => {
    button.addEventListener('click', async () => {
      button.disabled = true;
      const token = document.querySelector('meta[name="csrf-token"]').content;
      const response = await fetch(`/api/simulations/${button.dataset.simulationId}/ads/${button.dataset.adNumber}`, {method: 'POST', headers: {'X-CSRFToken': token}});
      const data = await response.json();
      if (!response.ok) { alert(data.error || 'This prototype advertisement could not be completed.'); button.disabled = false; return; }
      window.location.reload();
    });
  });

  const adPlayer = document.querySelector('#adPlayer');
  const adTimer = adPlayer?.querySelector('[data-ad-timer]');
  const adProgress = adPlayer?.querySelector('[data-ad-timer-progress]');
  const adFinish = adPlayer?.querySelector('[data-ad-finish]');
  const adMessage = adPlayer?.querySelector('[data-ad-player-message]');
  const adVideo = adPlayer?.querySelector('[data-ad-video]');
  let activeWatchId = null;
  let activeSessionToken = null;
  let adInterval = null;
  let lastVideoProgress = 0;
  const sendVideoEvent = (event, position = 0) => activeWatchId && fetch(`/api/watch-earn/${activeWatchId}/events`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf, 'X-Ad-Session': activeSessionToken}, body: JSON.stringify({event, position_seconds: position})).catch(() => {});
  const openAdPlayer = watch => {
    if (!adPlayer) return;
    activeWatchId = watch.id; activeSessionToken = watch.session_token; adPlayer.classList.add('open'); adPlayer.setAttribute('aria-hidden', 'false');
    if (adVideo) { adVideo.pause(); adVideo.removeAttribute('src'); if (watch.video_url) { adVideo.src = watch.video_url; adVideo.hidden = false; adPlayer.querySelector('.ad-player-orb')?.setAttribute('hidden', 'hidden'); adVideo.load(); } else { adVideo.hidden = true; adPlayer.querySelector('.ad-player-orb')?.removeAttribute('hidden'); } }
    sendVideoEvent('START');
    adFinish.disabled = true; adFinish.textContent = 'Completing...';
    const started = new Date(watch.started_at).getTime(); const duration = watch.duration_seconds * 1000;
    const tick = () => {
      const remaining = Math.max(0, started + duration - Date.now());
      adTimer.textContent = Math.ceil(remaining / 1000); adProgress.style.width = `${Math.min(100, ((duration - remaining) / duration) * 100)}%`;
      if (Math.floor((duration - remaining) / 1000) > lastVideoProgress) { lastVideoProgress = Math.floor((duration - remaining) / 1000); sendVideoEvent('PROGRESS', lastVideoProgress); }
      if (!remaining) { clearInterval(adInterval); adFinish.disabled = false; adFinish.textContent = 'Complete Advertisement'; adMessage.textContent = 'Advertisement completed. Claim your prototype reward next.'; }
    };
    clearInterval(adInterval); lastVideoProgress = 0; tick(); adInterval = setInterval(tick, 250); sendVideoEvent('PLAY');
  };
  document.querySelectorAll('.watch-ad-btn').forEach(button => button.addEventListener('click', async () => {
    const response = await fetch(`/api/watch-earn/${button.dataset.adId}/start`, {method: 'POST', headers: {'X-CSRFToken': csrf}}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to start this prototype advertisement.'); return; } openAdPlayer(data.watch);
  }));
  document.querySelectorAll('.resume-ad-btn').forEach(button => button.addEventListener('click', async () => {
    const data = await fetch('/api/watch-earn').then(response => response.json()); const watch = (data.watches || []).find(item => String(item.id) === button.dataset.watchId);
    if (watch) openAdPlayer(watch);
  }));
  adPlayer?.querySelector('[data-ad-player-close]')?.addEventListener('click', () => { if (adFinish.disabled) return; adPlayer.classList.remove('open'); clearInterval(adInterval); });
  adVideo?.addEventListener('play', () => sendVideoEvent('PLAY', adVideo.currentTime));
  adVideo?.addEventListener('pause', () => sendVideoEvent('PAUSE', adVideo.currentTime));
  adVideo?.addEventListener('timeupdate', () => { if (Math.floor(adVideo.currentTime) % 2 === 0) sendVideoEvent('PROGRESS', adVideo.currentTime); });
  adVideo?.addEventListener('ended', () => sendVideoEvent('COMPLETED', adVideo.duration));
  adFinish?.addEventListener('click', async () => {
    const response = await fetch(`/api/watch-earn/${activeWatchId}/complete`, {method: 'POST', headers: {'X-CSRFToken': csrf, 'X-Ad-Session': activeSessionToken}}); const data = await response.json();
    if (!response.ok) { adMessage.textContent = data.error || 'The server has not accepted completion yet.'; return; }
    adPlayer.classList.remove('open'); window.location.reload();
  });
  document.querySelectorAll('.claim-ad-btn').forEach(button => button.addEventListener('click', async () => {
    button.disabled = true;
    const response = await fetch(`/api/watch-earn/${button.dataset.watchId}/claim`, {method: 'POST', headers: {'X-CSRFToken': csrf, 'X-Ad-Session': button.dataset.sessionToken}}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to claim this prototype reward.'); button.disabled = false; return; }
    alert(`${data.message}\n+ ETB ${Number(data.transaction.amount).toFixed(2)}`); window.location.reload();
  }));
  document.querySelector('[data-admin-limit]')?.addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget; const button = form.querySelector('button'); button.disabled = true;
    const response = await fetch('/api/admin/ad-limit', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify({limit: Number(form.limit.value)})}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to update the prototype limit.'); button.disabled = false; return; } alert(data.message); window.location.reload();
  });
  document.querySelector('[data-ad-admin-create]')?.addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget; const payload = Object.fromEntries(new FormData(form));
    const response = await fetch('/api/admin/advertisements', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify({title: payload.title, advertiser: payload.advertiser, duration_seconds: Number(payload.duration_seconds)})}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to create advertisement.'); return; } alert(data.message); window.location.reload();
  });
  document.querySelectorAll('[data-ad-admin-update]').forEach(form => form.addEventListener('submit', async event => {
    event.preventDefault(); const payload = Object.fromEntries(new FormData(form));
    const response = await fetch(`/api/admin/advertisements/${form.dataset.adAdminUpdate}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify({title: payload.title, advertiser: payload.advertiser, duration_seconds: Number(payload.duration_seconds), active: Boolean(payload.active)})}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to update advertisement.'); return; } alert(data.message); window.location.reload();
  }));
  document.querySelectorAll('[data-payment-admin-update]').forEach(form => form.addEventListener('submit', async event => {
    event.preventDefault(); const payload = Object.fromEntries(new FormData(form));
    const response = await fetch(`/api/admin/payment-methods/${form.dataset.paymentAdminUpdate}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf}, body: JSON.stringify({display_name: payload.display_name, demo_account_name: payload.demo_account_name, demo_account_number: payload.demo_account_number, icon: payload.icon, enabled: Boolean(payload.enabled)})}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to update payment method.'); return; } alert(data.message); window.location.reload();
  }));
  document.querySelector('[data-video-admin-upload]')?.addEventListener('submit', async event => {
    event.preventDefault(); const form = event.currentTarget; const button = form.querySelector('button'); button.disabled = true;
    const response = await fetch('/api/admin/advertisements/upload', {method: 'POST', headers: {'X-CSRFToken': csrf}, body: new FormData(form)}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to upload this video.'); button.disabled = false; return; } alert(data.message); window.location.reload();
  });
  document.querySelectorAll('[data-ad-delete]').forEach(button => button.addEventListener('click', async () => {
    if (!confirm('Delete this local prototype advertisement?')) return;
    const response = await fetch(`/api/admin/advertisements/${button.dataset.adDelete}`, {method: 'DELETE', headers: {'X-CSRFToken': csrf}}); const data = await response.json();
    if (!response.ok) { alert(data.error || 'Unable to delete this advertisement.'); return; } window.location.reload();
  }));

  const chartCanvas = document.querySelector('#growthChart');
  if (chartCanvas) {
    const panel = chartCanvas.closest('.chart-panel'); const values = window.simulationHistory || [];
    fetch('/api/dashboard').then(response => response.json()).then(data => {
      const history = (data.transactions || []).filter(tx => tx.type === 'SIMULATION_START' || tx.type === 'SIMULATED_GROWTH').reverse();
      const labels = history.map((_, index) => `Event ${index}`); const points = history.map(tx => tx.balance_after);
      new Chart(chartCanvas, {type: 'line', data: {labels, datasets: [{data: points, borderColor: '#2f966d', backgroundColor: 'rgba(47,150,109,.12)', fill: true, borderWidth: 3, pointRadius: 4, pointBackgroundColor: '#f4f7f2', pointBorderWidth: 2, tension: .38}]}, options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {display: false}, tooltip: {callbacks: {label: context => money(context.raw)}}}, scales: {x: {display: false}, y: {grid: {color: 'rgba(39,63,55,.08)'}, ticks: {callback: value => `ETB ${Number(value).toLocaleString()}`, color: '#7d8b85'}, border: {display: false}}}}});
    }).catch(() => { panel.classList.add('chart-error'); });
  }
});
