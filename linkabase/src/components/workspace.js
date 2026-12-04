function showToday(chart) {
  const table = chart.querySelector('.gantt-table');
  const key = chart.querySelector('.gantt-today-key');
  const now = new Date();
  const year = String(now.getFullYear()).padStart(4, '0');
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  const iso = `${year}-${month}-${day}`;
  // Convert the browser's local calendar date to a day index without a time-zone offset.
  const today = Date.parse(iso) / 86400000;
  const start = Number(table.dataset.startDay);
  const end = Number(table.dataset.endDay);
  const visible = today >= start && today < end;
  key.hidden = !visible;
  table.classList.toggle('gantt-has-today', visible);
  if (visible) {
    table.style.setProperty('--gantt-today', `${100 * (today - start) / (end - start)}%`);
    const label = key.querySelector('time');
    label.dateTime = iso;
    label.textContent = new Intl.DateTimeFormat('en', {dateStyle: 'medium'}).format(now);
  }
}

export default function(component) {
  const {data, parentElement, setTriggerValue} = component;
  const root = parentElement.querySelector('#surface');
  // All dynamic values in this markup are escaped by the Python templates.
  root.innerHTML = data.html;
  const names = {text:'--ink',muted:'--muted',line:'--line',bg:'--paper',accent:'--accent',card:'--card'};
  for (const [key, variable] of Object.entries(names)) root.style.setProperty(variable, data.colors[key]);
  const click = event => {
    const button = event.target.closest('button[data-action]');
    if (!button || !root.contains(button)) return;
    setTriggerValue('action', {kind: button.dataset.action, id: button.dataset.id || ''});
  };
  root.addEventListener('click', click);
  const chart = root.querySelector('.topic-gantt:has(.gantt-table)');
  let timer;
  if (chart) {
    showToday(chart);
    timer = window.setInterval(() => showToday(chart), 60000);
  }
  return () => {
    root.removeEventListener('click', click);
    window.clearInterval(timer);
  };
}
