// Choose your delivery: a weekday, a time slot, gift wrap and a note for the driver.
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

const form = document.getElementById("delivery");
const summary = document.getElementById("summary");
form.addEventListener("submit", (event) => {
  event.preventDefault();
  // The field gives YYYY-MM-DD whatever the language of the browser; the summary is written in English
  const date = new Date(`${document.getElementById("day").value}T12:00:00Z`);
  if (date.getUTCDay() === 0 || date.getUTCDay() === 6) {
    summary.textContent = "We do not deliver at weekends: choose a weekday.";
    return;
  }
  const day = `${DAYS[date.getUTCDay()]} ${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
  const gift = document.getElementById("gift").checked ? ", gift-wrapped" : "";
  summary.textContent = `Delivery on ${day}, ${document.getElementById("slot").value}${gift}.`;
});
