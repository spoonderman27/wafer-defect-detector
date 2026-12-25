// Where the answers come from. Here it is the server on the computer.
// The iPhone app has its own copy of this file (phone/source.js), which answers inside the phone.
export async function api(path, { method = "GET", body } = {}) {
  let answer;
  try {
    answer = await fetch(`api/${path}`, body ? { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { method });
  } catch {
    throw new Error("The dashboard does not answer. On the computer: start it again with “Open dashboard.cmd”. On a phone: is the computer on, and in the same Wi-Fi?");
  }
  if (answer.headers.get("Content-Type")?.includes("csv")) return answer.text();
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The server could not answer this question.");
  return data;
}
