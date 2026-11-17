import http from 'k6/http';
import { check, fail } from 'k6';
import { SharedArray } from 'k6/data';
import { Counter } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const USERNAME = __ENV.USERNAME || 'demo';
const PASSWORD = __ENV.PASSWORD || 'demo';
const MODE = (__ENV.MODE || 'mixed').toLowerCase();
const RATE = Number(__ENV.RATE || 1);
const DURATION = __ENV.DURATION || '30s';
const PREALLOCATED_VUS = Number(__ENV.PREALLOCATED_VUS || 40);
const MAX_VUS = Number(__ENV.MAX_VUS || 200);

if (!['mixed', 'heavy'].includes(MODE)) {
  throw new Error('MODE должен быть mixed или heavy');
}
if (!Number.isInteger(RATE) || RATE < 1) {
  throw new Error('RATE должен быть целым числом не меньше 1');
}
if (!Number.isInteger(PREALLOCATED_VUS) || PREALLOCATED_VUS < 1 ||
    !Number.isInteger(MAX_VUS) || MAX_VUS < PREALLOCATED_VUS) {
  throw new Error('Проверьте PREALLOCATED_VUS и MAX_VUS');
}

const fixture = JSON.parse(open('./fixtures.json'));
const AVAILABLE_SLOTS = new SharedArray('available_slots', () => fixture.slots);
const BOOKED_APPOINTMENTS = new SharedArray(
  'booked_appointments',
  () => fixture.appointment_ids,
);

const expectedBusinessRefusals = new Counter('expected_business_refusals');

const GET_200 = http.expectedStatuses(200);
const CREATE_201_OR_409 = http.expectedStatuses(201, 409);
const CANCEL_200_OR_409 = http.expectedStatuses(200, 409);

const scenario = {
  executor: 'constant-arrival-rate',
  exec: MODE === 'mixed' ? 'mixedProfile' : 'heavyOperation',
  rate: RATE,
  timeUnit: '1s',
  duration: DURATION,
  preAllocatedVUs: PREALLOCATED_VUS,
  maxVUs: MAX_VUS,
  gracefulStop: '5s',
  tags: { mode: MODE },
};

export const options = {
  discardResponseBodies: true,
  scenarios: MODE === 'mixed'
    ? { mixed_profile: scenario }
    : { heavy_operation: scenario },
  thresholds: {
    'http_req_duration{phase:load}': ['p(95)<500'],
    'http_req_failed{phase:load}': ['rate<0.01'],
  },
};

function requestParams(operation, responseCallback = GET_200) {
  return {
    responseCallback,
    tags: {
      phase: 'load',
      operation,
    },
  };
}

function randomItem(items) {
  return items[Math.floor(Math.random() * items.length)];
}

function verify(response, operation, acceptedStatuses) {
  const accepted = acceptedStatuses.includes(response.status);
  if (response.status === 409) {
    expectedBusinessRefusals.add(1, { operation });
  }
  check(response, {
    [`${operation}: ожидаемый HTTP-статус`]: () => accepted,
  });
}

function getRequest(path, operation) {
  const response = http.get(
    `${BASE_URL}${path}`,
    requestParams(operation, GET_200),
  );
  verify(response, operation, [200]);
}

function createAppointment() {
  const slot = randomItem(AVAILABLE_SLOTS);
  const payload = JSON.stringify({
    specialist_id: slot.specialist_id,
    service_id: slot.service_id,
    slot_id: slot.id,
  });
  const response = http.post(
    `${BASE_URL}/api/appointments`,
    payload,
    {
      ...requestParams('create_appointment', CREATE_201_OR_409),
      headers: { 'Content-Type': 'application/json' },
    },
  );
  verify(response, 'create_appointment', [201, 409]);
}

function cancelAppointment() {
  const appointmentId = randomItem(BOOKED_APPOINTMENTS);
  const response = http.post(
    `${BASE_URL}/api/appointments/${appointmentId}/cancel`,
    null,
    requestParams('cancel_appointment', CANCEL_200_OR_409),
  );
  verify(response, 'cancel_appointment', [200, 409]);
}

function installSessionCookie(data) {
  http.cookieJar().set(BASE_URL, 'session_user_id', data.sessionCookie);
}

export function setup() {
  if (AVAILABLE_SLOTS.length === 0 || BOOKED_APPOINTMENTS.length === 0) {
    fail('Пустой load/fixtures.json. Выполните python load/prepare_data.py');
  }

  const response = http.post(
    `${BASE_URL}/api/auth/login`,
    JSON.stringify({ username: USERNAME, password: PASSWORD }),
    {
      headers: { 'Content-Type': 'application/json' },
      tags: { phase: 'setup', operation: 'login' },
    },
  );

  if (response.status !== 200) {
    fail(`Авторизация не прошла: HTTP ${response.status}. Проверьте USERNAME/PASSWORD.`);
  }

  const cookieValues = response.cookies.session_user_id;
  if (!cookieValues || cookieValues.length === 0 || !cookieValues[0].value) {
    fail('Сервер не вернул cookie session_user_id после авторизации.');
  }

  return { sessionCookie: cookieValues[0].value };
}

// Смешанный профиль: один вызов API на одну итерацию, вход выполнен в setup.
// Сумма весов — 100%.
export function mixedProfile(data) {
  installSessionCookie(data);
  const choice = Math.random() * 100;

  if (choice < 5) {
    getRequest('/api/specialists', 'specialists');                         // 5%
  } else if (choice < 15) {
    getRequest('/api/services', 'services');                               // 10%
  } else if (choice < 50) {
    getRequest('/api/slots?available=true&limit=50', 'slots');             // 35%
  } else if (choice < 70) {
    getRequest('/api/appointments?page=1&size=20', 'appointments_list');   // 20%
  } else if (choice < 80) {
    const id = randomItem(BOOKED_APPOINTMENTS);
    getRequest(`/api/appointments/${id}`, 'appointment_detail');           // 10%
  } else if (choice < 90) {
    createAppointment();                                                   // 10%
  } else if (choice < 95) {
    cancelAppointment();                                                   // 5%
  } else {
    getRequest('/api/summary', 'summary');                                 // 5%
  }
}

// Самая тяжёлая операция по замерам ДЗ 1 — поиск свободных слотов.
export function heavyOperation(data) {
  installSessionCookie(data);
  getRequest('/api/slots?available=true&limit=50', 'slots');
}
