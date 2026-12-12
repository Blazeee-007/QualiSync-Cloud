const origin = "http://127.0.0.1:8080/api/v1";
const statuses = {
  backend: process.env.BACKEND_RESULT,
  delivery: process.env.DELIVERY_RESULT,
  browser: process.env.BROWSER_RESULT,
};
const status = Object.values(statuses).every(value => value === "success") ? "Passed" : "Failed";

async function post(path, body, token) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(origin + path, {
    method: "POST", headers, body: JSON.stringify(body), signal: AbortSignal.timeout(8000),
  });
  if (!response.ok) throw new Error(path + " returned HTTP " + response.status);
  return response.json();
}

const account = await post("/auth/login", {
  username: "admin", password: process.env.BOOTSTRAP_ADMIN_PASSWORD,
});
try {
  await post("/deployments", {
    environment: "ci", version: "0.1.0", commit: process.env.GITHUB_SHA,
    pipeline: process.env.GITHUB_RUN_ID + "/" + process.env.GITHUB_RUN_ATTEMPT, status,
    validation: Object.entries(statuses).map(([name, value]) => name + "=" + value).join(", "),
  }, account.access_token);
} finally {
  await post("/auth/logout", { refresh_token: account.refresh_token });
}
