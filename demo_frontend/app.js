document.getElementById('cta-btn')?.addEventListener('click', () => {
  const el = document.getElementById('status-msg');
  if (el) el.textContent = 'Solicitacao registrada no projeto demo.';
});
