// Seeded bugs for the benchmark: bench/bugs.json says what each one does and how a tester
// would notice it. None is on by default. ?bug=<id>[,<id>] on any page switches them on for
// the visit (kept in sessionStorage); ?bug= with no id switches them off. The demo server
// started with --bug switches them on for every page it serves, with nothing in the address.
const bug = (() => {
  const seeded = [
    "wrong-size", "double-add", "rooibos-adds-assam", "add-needs-mouse", "tab-order-wrong",
    "subscribe-error-hidden", "rooibos-size-unlabelled", "small-subscribe-button", "button-text-cut",
    "no-focus-ring", "dark-low-contrast", "motion-ignores-reduce", "phone-sideways-scroll",
    "phone-buttons-below-fold", "phone-no-cart-link", "phone-footer-covers", "title-wrong",
    "receipt-email-placeholder", "cart-page-error", "cart-total-wrong", "order-empty-cart",
    "order-fails-silently", "order-redirects-home", "count-not-reset",
  ];
  const asked = new URLSearchParams(location.search).get("bug");
  if (asked !== null) sessionStorage.setItem("bug", asked);
  const served = document.querySelector('meta[name="seeded-bugs"]');
  const on = new Set();
  for (const id of `${served ? served.content : ""},${sessionStorage.getItem("bug") || ""}`.split(",").map((s) => s.trim()).filter(Boolean)) {
    if (seeded.includes(id)) on.add(id);
    else console.warn(`Unknown seeded bug "${id}", ignored: bench/bugs.json lists them`);
  }
  // The bugs drawn by style.css hang on a class of <html>, such as bug-dark-low-contrast
  for (const id of on) document.documentElement.classList.add(`bug-${id}`);
  return (id) => on.has(id);
})();

const cart = () => JSON.parse(localStorage.getItem("cart") || "[]");
const count = () => { document.getElementById("cart-link").textContent = `Cart (${cart().length})`; };
count();

// Seeded bug rooibos-adds-assam: the Rooibos button was copied from the Assam one and kept its tea
const rooibos = document.querySelector('button[data-tea="Rooibos"]');
if (rooibos && bug("rooibos-adds-assam")) rooibos.dataset.tea = "Assam";
// Seeded bug rooibos-size-unlabelled: a typo in the label's "for" leaves the list with no name
const rooibosLabel = document.querySelector('label[for="size-rooibos"]');
if (rooibosLabel && bug("rooibos-size-unlabelled")) rooibosLabel.htmlFor = "size-roibos";

for (const button of document.querySelectorAll("button[data-tea]")) {
  const add = () => {
    const select = document.getElementById(button.dataset.size);
    // Seeded bug wrong-size: reads the first option instead of the chosen one
    const size = bug("wrong-size") ? select.options[0].value : select.value;
    localStorage.setItem("cart", JSON.stringify([...cart(), `${button.dataset.tea}, ${size}`]));
    document.getElementById("added").textContent = `${button.dataset.tea} (${size}) is in your cart.`;
    // Seeded bug for the demo: the header still says "Cart (0)" until the page is reloaded (count() is not called).
  };
  // Seeded bug add-needs-mouse: listens to the pointer, so Enter and Space on the button do nothing
  const event = bug("add-needs-mouse") ? "pointerdown" : "click";
  button.addEventListener(event, add);
  // Seeded bug double-add: the handler is bound twice
  if (bug("double-add")) button.addEventListener(event, () => add());
}

const subscribe = document.getElementById("subscribe");
if (subscribe) {
  // Seeded bug tab-order-wrong: a positive tabindex makes Subscribe the first stop of Tab
  if (bug("tab-order-wrong")) subscribe.tabIndex = 1;
  subscribe.addEventListener("click", () => {
    // Seeded bug subscribe-error-hidden: the request fails (no such address) and its answer is never read
    if (bug("subscribe-error-hidden")) fetch("api/subscribe", { method: "POST", body: subscribe.previousElementSibling.value }).catch(() => {});
    subscribe.textContent = "Subscribed";
  });
}

const items = document.getElementById("items");
if (items) {
  // Seeded bug title-wrong: the page kept the title of the page it was copied from
  if (bug("title-wrong")) document.title = "Pebble Tea - loose leaf tea";
  // Seeded bug receipt-email-placeholder: the label was swapped for a placeholder
  if (bug("receipt-email-placeholder")) {
    const label = document.querySelector('label[for="email"]');
    document.getElementById("email").placeholder = label.textContent;
    label.remove();
  }
  for (const item of cart()) {
    const li = document.createElement("li");
    // Seeded bug cart-page-error: written for items kept as objects, it throws on the text the cart holds
    li.textContent = bug("cart-page-error") ? `${item.tea.trim()}, ${item.size}` : item;
    items.append(li);
  }
  // Seeded bug cart-total-wrong: the prices are text, so + joins them (8 and 7 make 87)
  if (bug("cart-total-wrong") && cart().length) {
    const price = { Sencha: "8", Assam: "7", Rooibos: "6" };
    const total = document.createElement("p");
    total.id = "total";
    total.textContent = `Total: ${cart().map((item) => price[item.split(",")[0]]).reduce((sum, p) => sum + p)} EUR`;
    items.after(total);
  }
  document.getElementById("empty").hidden = cart().length > 0;
  // Seeded bug order-empty-cart: the form shows even when there is nothing to order
  document.getElementById("order").hidden = cart().length === 0 && !bug("order-empty-cart");
  document.getElementById("order").addEventListener("submit", (event) => {
    event.preventDefault();
    // Seeded bug order-fails-silently: the error is caught and dropped, so nothing tells the person
    if (bug("order-fails-silently")) {
      try {
        sendOrder(cart());
      } catch {
        // dropped
      }
      return;
    }
    localStorage.removeItem("cart");
    // Seeded bug order-redirects-home: goes back to the home page before any confirmation
    if (bug("order-redirects-home")) return location.assign("index.html");
    document.getElementById("order").hidden = true;
    document.getElementById("items").replaceChildren();
    document.getElementById("total")?.remove();
    document.getElementById("thanks").hidden = false;
    // Seeded bug count-not-reset: the header keeps the old count after the order
    if (!bug("count-not-reset")) count();
  });
}
