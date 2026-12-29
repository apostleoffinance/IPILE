import http from "k6/http";
import { check, sleep } from "k6";

const base = (__ENV.BASE_URL || "").replace(/\/$/, "");
const email = __ENV.IPILE_TEST_EMAIL;
const password = __ENV.IPILE_TEST_PASSWORD;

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

export default function () {
  const login = http.post(
    `${base}/api/v1/auth/login`,
    JSON.stringify({ email, password }),
    { headers: { "Content-Type": "application/json" } },
  );
  check(login, { "synthetic login succeeds": (r) => r.status === 200 });

  if (login.status === 200) {
    const overview = http.get(`${base}/api/v1/overview`);
    check(overview, { "overview is available": (r) => r.status === 200 });

    const businessReport = http.get(`${base}/api/v1/businesses/reports/consolidated`);
    check(businessReport, { "business report is available": (r) => r.status === 200 });
  }
  sleep(1);
}
