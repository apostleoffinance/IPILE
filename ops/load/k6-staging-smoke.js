import http from "k6/http";
import { check, sleep } from "k6";

const base = (__ENV.BASE_URL || "").replace(/\/$/, "");
const email = __ENV.IPILE_TEST_EMAIL;
const password = __ENV.IPILE_TEST_PASSWORD;
const cookieName = __ENV.SESSION_COOKIE_NAME || "ffos_session";
const householdId = __ENV.HOUSEHOLD_ID;

if (!base || !email || !password) {
  throw new Error("Set BASE_URL, IPILE_TEST_EMAIL and IPILE_TEST_PASSWORD for a dedicated synthetic staging user.");
}

export const options = {
  stages: [
    { duration: "1m", target: 5 },
    { duration: "3m", target: 15 },
    { duration: "1m", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<1500"],
  },
};

export function setup() {
  const response = http.post(
    `${base}/api/v1/auth/login`,
    JSON.stringify({ email, password }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(response, { "synthetic login succeeds": (r) => r.status === 200 });
  const sessionCookie = response.cookies[cookieName]?.[0]?.value;
  if (!sessionCookie) {
    throw new Error(`Login did not return the ${cookieName} session cookie.`);
  }
  return { sessionCookie };
}

export default function (data) {
  const headers = { Cookie: `${cookieName}=${data.sessionCookie}` };
  if (householdId) headers["X-Household-Id"] = householdId;

  const overview = http.get(`${base}/api/v1/overview`, { headers });
  check(overview, { "overview is available": (r) => r.status === 200 });

  const businessReport = http.get(
    `${base}/api/v1/businesses/reports/consolidated`,
    { headers },
  );
  check(businessReport, { "business report is available": (r) => r.status === 200 });
  sleep(1);
}
