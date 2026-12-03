// Нагрузочный тест сервиса «Запись на приём к специалисту» (вариант 3)
// Префикс: konstantin_simonov. ДЗ 2 «Нагрузочное испытание и профилирование сервиса».
//
// Два сценария (выбираются параметром SCENARIO):
//   mixed — смешанный профиль: операции по весам профиля нагрузки (таблица PROFILE);
//   heavy — только самая тяжёлая операция по замерам ДЗ 1: GET /summary (p50 = 361,7 мс).
// Открытая модель нагрузки: исполнитель constant-arrival-rate, частота в запросах в секунду.
// Частота и длительность ступени — параметры запуска RATE и DURATION.
//
// Пример запуска (из корня репозитория, сервис поднят docker compose):
//   docker run --rm --network 1_default -v "${PWD}/load:/scripts" \
//     -e SCENARIO=mixed -e RATE=8 -e DURATION=30s grafana/k6:0.55.0 run /scripts/k6_dz2.js
import http from 'k6/http';
import { check } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const SCENARIO = __ENV.SCENARIO || 'mixed';
// race — вспомогательная проверка одновременного доступа: RATE пользователей разом записываются на один слот.
const RATE = parseInt(__ENV.RATE || '2', 10);
const DURATION = __ENV.DURATION || '30s';
const BASE_URL = __ENV.BASE_URL || 'http://api:8000';
const AUTH_USER = __ENV.AUTH_USER || 'konstantin_simonov';
const AUTH_PASS = __ENV.AUTH_PASS || 'secret123';
const OUT = __ENV.OUT || '';            // путь файла с итогами ступени (JSON)
const PREFIX = 'konstantin_simonov';    // личный префикс в данных теста

// Профиль нагрузки: вес — доля операции в общем потоке, сумма весов = 100.
// Вход и выход в профиль не входят: вход выполняется один раз в setup().
export const PROFILE = [
  { op: 'journal',        weight: 25 }, // журнал записей — основной экран регистратора
  { op: 'journal_active', weight: 10 }, // журнал с фильтром «активные» — сверка записей на смену
  { op: 'card',           weight: 21 }, // карточка записи — звонок или приход пациента
  { op: 'slots',          weight: 30 }, // поиск свободных слотов — на одну запись 3 поиска
  { op: 'booking',        weight: 10 }, // запись на приём
  { op: 'cancel',         weight: 2  }, // отмена — около 15–20 % записей
  { op: 'summary',        weight: 2  }, // сводка — руководитель, несколько раз за день
];

// Порог подраздела 2.1 методички: p95 < 500 мс и доля ошибок < 1 %.
// Порог относится только к запросам сценария; вход в setup() в него не попадает.
export const options = {
  scenarios: SCENARIO === 'race' ? {
    race: { executor: 'per-vu-iterations', vus: RATE, iterations: 1, exec: 'race' },
  } : {
    [SCENARIO]: {
      executor: 'constant-arrival-rate',
      rate: RATE,
      timeUnit: '1s',
      duration: DURATION,
      preAllocatedVUs: Math.max(10, RATE * 2),
      maxVUs: Math.min(2000, Math.max(100, RATE * 20)),
      exec: SCENARIO === 'heavy' ? 'heavy' : 'mixed',
    },
  },
  thresholds: {
    [`http_req_duration{scenario:${SCENARIO}}`]: [{ threshold: 'p(95)<500', abortOnFail: false }],
    [`http_req_failed{scenario:${SCENARIO}}`]: [{ threshold: 'rate<0.01', abortOnFail: false }],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(90)', 'p(95)', 'p(99)'],
  discardResponseBodies: true,
};

// Отказы по правилам варианта — ожидаемые ответы, а не ошибки:
// 409 — слот уже занят, 400 — длительность слота меньше нормы услуги.
const BOOKING_EXPECTED = http.expectedStatuses({ min: 200, max: 299 }, 400, 409);

const opTrend = {};
const opCount = {};
for (const p of PROFILE) { opTrend[p.op] = new Trend(`op_${p.op}`, true); opCount[p.op] = new Counter(`n_${p.op}`); }
const unexpected = new Counter('unexpected_responses');
const ruleRejects = new Counter('rule_rejects');
const raceOk = new Counter('race_success');
const raceStatus = new Counter('race_status');

export function setup() {
  const res = http.post(`${BASE_URL}/api/login`,
    JSON.stringify({ username: AUTH_USER, password: AUTH_PASS }),
    { headers: { 'Content-Type': 'application/json' }, responseType: 'text' });
  if (res.status !== 200) throw new Error(`вход не выполнен: ${res.status}`);
  const token = res.json('token');

  // Пул свободных слотов для записи: то, что пациент видит в поиске (услуга 15 мин, две недели).
  const pool = [];
  if (SCENARIO === 'mixed' || SCENARIO === 'race') {
    for (let d = 10; d < 24; d++) {
      const r = http.get(`${BASE_URL}/slots/available?service_id=2&date=2026-10-${d}`,
        { headers: { Authorization: `Bearer ${token}` }, responseType: 'text' });
      if (r.status === 200) for (const s of r.json('available_slots')) pool.push(s.slot_id);
    }
  }
  return { token, pool };
}

function pickOp() {
  let x = Math.random() * 100;
  for (const p of PROFILE) { if ((x -= p.weight) < 0) return p.op; }
  return PROFILE[PROFILE.length - 1].op;
}

const rnd = (a, b) => a + Math.floor(Math.random() * (b - a + 1));

function call(op, data) {
  const params = { headers: { Authorization: `Bearer ${data.token}` }, tags: { op } };
  let res;
  switch (op) {
    case 'journal':
      res = http.get(`${BASE_URL}/appointments?page=${rnd(1, 5)}`, params); break;
    case 'journal_active':
      res = http.get(`${BASE_URL}/appointments?status=active&page=1`, params); break;
    case 'card':
      res = http.get(`${BASE_URL}/appointments/${rnd(1, 60000)}`, params); break;
    case 'slots':
      res = http.get(`${BASE_URL}/slots/available?service_id=${rnd(1, 30)}&date=2026-10-${rnd(10, 23)}`, params); break;
    case 'booking': {
      params.headers['Content-Type'] = 'application/json';
      params.responseCallback = BOOKING_EXPECTED;
      const slot = data.pool.length ? data.pool[rnd(0, data.pool.length - 1)] : rnd(1, 200000);
      res = http.post(`${BASE_URL}/api/appointments`, JSON.stringify({
        service_id: 2, slot_id: slot,
        client_name: `${PREFIX} нагрузка ${__VU}-${__ITER}`, client_phone: '+7 (900) 000-00-00',
      }), params);
      if (res.status === 409 || res.status === 400) ruleRejects.add(1, { op, status: String(res.status) });
      break;
    }
    case 'cancel':
      res = http.post(`${BASE_URL}/api/appointments/${rnd(1, 60000)}/cancel`, null, params); break;
    case 'summary':
      res = http.get(`${BASE_URL}/summary`, params); break;
  }
  opTrend[op].add(res.timings.duration);
  opCount[op].add(1);
  const ok = op === 'booking' ? [200, 201, 400, 409].includes(res.status) : res.status === 200;
  if (!ok) {
    unexpected.add(1, { op, status: String(res.status) });
    console.error(`${PREFIX} ${op} -> ${res.status} ${res.error || ''}`);
  }
  check(res, { 'ожидаемый ответ': () => ok });
}

export function mixed(data) { call(pickOp(), data); }
export function heavy(data) { call('summary', data); }

// Одновременная запись на один и тот же слот (SLOT): по правилам варианта успешной может быть только одна.
export function race(data) {
  const res = http.post(`${BASE_URL}/api/appointments`, JSON.stringify({
    service_id: 2, slot_id: parseInt(__ENV.SLOT || '0', 10) || data.pool[0],
    client_name: `${PREFIX} гонка ${__VU}`, client_phone: '+7 (900) 000-00-00',
  }), { headers: { Authorization: `Bearer ${data.token}`, 'Content-Type': 'application/json' },
        responseCallback: BOOKING_EXPECTED, tags: { op: 'race' } });
  raceStatus.add(1, { status: String(res.status) });
  if (res.status === 200 || res.status === 201) raceOk.add(1);
}

function v(metrics, name, field) {
  const m = metrics[name];
  return m && m.values && m.values[field] !== undefined ? m.values[field] : null;
}

export function handleSummary(data) {
  const m = data.metrics;
  const key = `{scenario:${SCENARIO}}`;
  const byOp = {};
  for (const p of PROFILE) {
    if (m[`op_${p.op}`]) byOp[p.op] = { count: v(m, `n_${p.op}`, 'count'),
      med: v(m, `op_${p.op}`, 'med'), p95: v(m, `op_${p.op}`, 'p(95)'), max: v(m, `op_${p.op}`, 'max') };
  }
  const result = {
    scenario: SCENARIO, rate: RATE, duration: DURATION,
    reqs: v(m, 'iterations', 'count'),
    actual_rps: v(m, 'iterations', 'rate'),
    iterations: v(m, 'iterations', 'count'),
    dropped_iterations: v(m, 'dropped_iterations', 'count') || 0,
    med: v(m, `http_req_duration${key}`, 'med'),
    p95: v(m, `http_req_duration${key}`, 'p(95)'),
    p99: v(m, `http_req_duration${key}`, 'p(99)'),
    max: v(m, `http_req_duration${key}`, 'max'),
    error_rate: v(m, `http_req_failed${key}`, 'rate'),
    unexpected: v(m, 'unexpected_responses', 'count') || 0,
    rule_rejects: v(m, 'rule_rejects', 'count') || 0,
    race_success: v(m, 'race_success', 'count') || 0,
    thresholds_ok: !Object.values(m).some((x) => x.thresholds && Object.values(x.thresholds).some((t) => !t.ok)),
    by_op: byOp,
  };
  const out = { stdout: `\n${PREFIX} ${SCENARIO} rate=${RATE}: ${JSON.stringify(result)}\n` };
  if (OUT) out[OUT] = JSON.stringify(result, null, 2);
  return out;
}
