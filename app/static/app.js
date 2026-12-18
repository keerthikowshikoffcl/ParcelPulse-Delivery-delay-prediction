const form = $('entry');
let generation = 0,
  timer;
const pct = (p) => (100 * p).toFixed(1) + '%';

function signals() {
  const values = Object.fromEntries(new FormData(form));
  delete values.reference;
  return Object.fromEntries(Object.entries(values).map(([k, v]) => [k, Number(v)]));
}

function render(row) {
  const high = row.priority === 'Review';
  $('priority').className = 'badge ' + row.priority.toLowerCase();
  $('priority').textContent = row.priority;
  $('percent').textContent = pct(row.probability);
  $('arc').style.color = high ? '#ed8040' : '#139d73';
  $('arc').setAttribute('stroke-dasharray', row.probability * 100 + ' 100');
  $('effects').replaceChildren();
  for (const { feature, log_odds: v } of row.effects) {
    const line = node('div'),
      track = node('i'),
      bar = node('u', '', v > 0 ? 'up' : '');
    bar.style.width = (100 * Math.abs(v)) / (Math.abs(row.effects[0].log_odds) || 1) + '%';
    track.append(bar);
    line.append(node('span', feature), track, node('b', (v > 0 ? '+' : '') + v.toFixed(2)));
    $('effects').append(line);
  }
  $('advice').textContent = high
    ? 'Review the promised delivery window.'
    : 'Continue monitoring this shipment.';
  $('why').textContent =
    'Review at 65% or above. Orange raises risk and blue lowers it relative to the model baseline.';
}

function schedule() {
  const version = ++generation;
  clearTimeout(timer);
  announce();
  $('level').textContent = form.elements.traffic.value + ' / 10';
  if (!form.checkValidity()) {
    $('percent').textContent = '—';
    $('effects').replaceChildren();
    $('priority').textContent = '';
    $('arc').setAttribute('stroke-dasharray', '0 100');
    $('advice').textContent = 'Complete the route fields.';
    return;
  }
  timer = setTimeout(async () => {
    try {
      const row = await api('preview', signals());
      if (version === generation) render(row);
    } catch (e) {
      if (version === generation) announce(e.message);
    }
  }, 140);
}
form.oninput = schedule;
$('reset').onclick = () => {
  form.reset();
  schedule();
};
form.onsubmit = async (e) => {
  e.preventDefault();
  $('save').disabled = true;
  try {
    const saved = await api('dispatches', {
      reference: form.elements.reference.value,
      signals: signals(),
    });
    $('saved').textContent = saved.reference + ' saved · ' + pct(saved.probability);
    rows(await api('history'));
  } catch (e) {
    announce(e.message);
  } finally {
    $('save').disabled = false;
  }
};

function rows(list) {
  $('history').replaceChildren();
  $('empty').hidden = !!list.length;
  for (const row of list) {
    const tr = node('tr'),
      s = row.signals;
    for (const v of [
      row.reference,
      s.distance_km + ' km',
      s.traffic + ' / 10',
      s.minutes_left + ' min',
      pct(row.probability),
    ])
      tr.append(node('td', v));
    const action = node('td'),
      cell = node('td'),
      load = node('button', 'Load', 'link');
    load.onclick = () => {
      for (const [k, v] of Object.entries(s)) form.elements[k].value = v;
      form.elements.reference.value = row.reference;
      schedule();
      form.scrollIntoView({
        behavior: 'smooth',
      });
    };
    action.append(node('span', row.priority, 'badge ' + row.priority.toLowerCase()));
    cell.append(load);
    tr.append(action, cell);
    $('history').append(tr);
  }
}
$('metricsBtn').onclick = async () => {
  try {
    const data = await api('metrics');
    $('comparison').replaceChildren();
    for (const [key, name] of [
      ['logistic', 'Logistic regression'],
      ['neural_net', 'Neural network'],
    ]) {
      const m = data[key];
      $('comparison').append(
        node('h3', name),
        node('div', 'ROC AUC ' + m.roc_auc + ' · Brier ' + m.brier + ' · False alarms ' + m.fp),
      );
    }
    $('metrics').showModal();
  } catch (e) {
    announce(e.message);
  }
};
$('close').onclick = () => $('metrics').close();
watch('stream', rows);
schedule();
