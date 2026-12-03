const preferences = document.querySelector('[data-notification-preferences]');
if (preferences) {
  const controls = preferences.querySelector('[data-notification-selection]');
  controls.hidden = false;
  controls.addEventListener('click', (event) => {
    const selection = event.target.closest('[data-select-events]')?.dataset.selectEvents;
    if (!selection) return;
    preferences.querySelectorAll('input[name="eventos"]').forEach((checkbox) => {
      checkbox.checked = selection === 'all';
    });
  });
}
