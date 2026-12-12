// Sign-in for the demo shop. The accounts are made up and checked here, in the page: there is no
// account server. Robin's account also asks for a one-time code, which the demo server
// (tests/serve-demo.ts) sends to its test mailbox, never to a real inbox. The session is a cookie
// with a fixed value per account, so that a saved sign-in is the same on every run.
const ACCOUNTS = [
  { email: "sam+tea@example.test", password: "Plum tea/42", session: "demo-sam" },
  { email: "robin@example.test", password: "Rooibos+7 evenings", session: "demo-robin", code: true },
];

const session = () => (/(?:^|;\s*)session=([^;]*)/.exec(document.cookie) || [])[1];

function signIn(account) {
  document.cookie = `session=${account.session}; path=/; SameSite=Lax`;
  location.href = "account.html";
}

async function post(path, body) {
  const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return response.ok;
}

const signinForm = document.getElementById("signin");
if (signinForm) {
  const codeForm = document.getElementById("code-form");
  const problem = document.getElementById("problem");
  let waiting; // the account whose code was sent
  signinForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = document.getElementById("email").value.trim().toLowerCase();
    const password = document.getElementById("password").value;
    const account = ACCOUNTS.find((a) => a.email === email && a.password === password);
    if (!account) {
      problem.textContent = "Wrong email or password.";
      return;
    }
    problem.textContent = "";
    if (!account.code) return signIn(account);
    waiting = account;
    await post("/api/send-code", { email: account.email });
    signinForm.hidden = true;
    document.getElementById("sent-to").textContent = account.email;
    codeForm.hidden = false;
    document.getElementById("code").focus();
  });
  codeForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (await post("/api/check-code", { email: waiting.email, code: document.getElementById("code").value })) return signIn(waiting);
    problem.textContent = "This code is wrong or was used already.";
  });
}

if (document.getElementById("account")) {
  const account = ACCOUNTS.find((a) => a.session === session());
  document.getElementById("signed-in").hidden = !account;
  document.getElementById("signed-out").hidden = !!account;
  if (account) document.getElementById("who").textContent = account.email;
  document.getElementById("sign-out").addEventListener("click", () => {
    document.cookie = "session=; path=/; max-age=0";
    location.reload();
  });
}
