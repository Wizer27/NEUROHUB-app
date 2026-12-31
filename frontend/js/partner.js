// Promo codes from bloggers: the code from a link (?promo=CODE), the field in the plans dialog
// and the partner's own page in the account.
import { api } from "./api.js";
import { h, icon, toast, errorText } from "./dom.js";
import { lang } from "./i18n.js";
import { rubles } from "./plans.js";

const ru = lang === "ru";
const PROMO_KEY = "veora_promo";

/** Keeps the code from ?promo=CODE until it's used. */
export function rememberPromo() {
  const url = new URL(location.href);
  const code = url.searchParams.get("promo");
  if (code === null) return;
  if (/^[a-z0-9]{3,20}$/i.test(code.trim())) savePromo(code.trim().toUpperCase());
  url.searchParams.delete("promo");
  history.replaceState(null, "", url.pathname + url.search + url.hash);
}
export function savedPromo() {
  try { return localStorage.getItem(PROMO_KEY); } catch { return null; }
}
function savePromo(code) {
  try { code ? localStorage.setItem(PROMO_KEY, code) : localStorage.removeItem(PROMO_KEY); } catch { /* private mode */ }
}

/** The price with a promo code; the server rounds the same way. */
export const promoPrice = (price, promo) => (promo ? Math.round((price * (100 - promo.discount)) / 100) : price);

/** The field above the plans. onChange gets { code, discount } when a code works, null when it's removed. */
export function promoBox(onChange) {
  const wrap = h("div", { class: "promo-code" });

  async function apply(code, quiet) {
    try {
      const promo = await api.promoCheck(code);
      savePromo(promo.code);
      applied(promo);
    } catch (e) {
      // A code this account can't use is forgotten; a network error isn't the code's fault.
      if (e?.status === 400) savePromo(null);
      if (!quiet || e?.status === 400) toast(errorText(e), quiet ? "info" : "error");
      form();
    }
  }
  function applied(promo) {
    wrap.replaceChildren(
      h("span", { class: "promo-code-on" }, icon("check"),
        h("span", {}, ru ? `Промокод ${promo.code}: −${promo.discount}% на первую оплату` : `Promo code ${promo.code}: −${promo.discount}% off the first payment`)),
      h("button", { class: "sub-link", type: "button", onclick: () => { savePromo(null); onChange(null); form(); } }, ru ? "Убрать" : "Remove"));
    onChange(promo);
  }
  function form() {
    const input = h("input", { class: "input", maxlength: "20", autocomplete: "off", spellcheck: "false",
      placeholder: ru ? "Промокод" : "Promo code", "aria-label": ru ? "Промокод" : "Promo code" });
    const btn = h("button", { class: "btn", type: "submit" }, ru ? "Применить" : "Apply");
    wrap.replaceChildren(h("form", { class: "promo-code-form", onsubmit: async (e) => {
      e.preventDefault();
      const code = input.value.trim();
      if (!code) { input.focus(); return; }
      btn.disabled = true;
      await apply(code, false);
    } }, input, btn));
  }

  form();
  const saved = savedPromo();
  if (saved) apply(saved, true);
  return wrap;
}

/** "−10% with promo code" at the top of the landing page for people who came from a partner's link. */
export async function landingPromo(slot) {
  const code = savedPromo();
  if (!code || !slot) return;
  try {
    const promo = (await api.promo(code))?.result;
    if (!promo) return;
    slot.replaceChildren(h("a", { class: "l-promo", href: "#plans" },
      h("b", {}, `−${promo.discount}%`),
      h("span", {}, ru ? `Промокод ${promo.code}: скидка на первую подписку` : `Promo code ${promo.code}: off your first plan`)));
  } catch { /* the plans dialog checks the code again */ }
}

const STATUS = ru
  ? { hold: "На проверке", due: "К выплате", paid: "Выплачено", refunded: "Возврат" }
  : { hold: "On hold", due: "To be paid", paid: "Paid", refunded: "Refunded" };

/** The partner's page inside the account; an empty node for everyone else. */
export function partnerSection() {
  const wrap = h("section", { class: "invite partner", hidden: true });
  api.partner().then(({ result: p }) => {
    if (!p) { wrap.remove(); return; }
    const link = `${location.origin}/?promo=${p.code}`;
    const copy = async (text) => {
      try { await navigator.clipboard.writeText(text); toast(ru ? "Скопировано" : "Copied", "ok"); } catch { toast(text, "info"); }
    };
    const stat = (label, value) => h("div", { class: "partner-stat" }, h("small", {}, label), h("strong", {}, value));
    const day = (iso) => new Date(iso).toLocaleDateString(ru ? "ru-RU" : undefined, { day: "numeric", month: "short" });
    wrap.replaceChildren(...[
      h("div", { class: "invite-head" },
        h("span", { class: "invite-icon" }, icon("gift")),
        h("div", {},
          h("h3", {}, ru ? "Кабинет партнёра" : "Partner page"),
          h("p", { class: "muted small" }, ru
            ? `Вашим подписчикам −${p.discount}% на первую подписку. Вам ${p.share_month}% с первой оплаты за месяц и ${p.share_year}% с первой оплаты за год.`
            : `Your audience gets −${p.discount}% off the first plan. You get ${p.share_month}% of the first monthly payment and ${p.share_year}% of a yearly one.`))),
      !p.active && h("p", { class: "small" }, ru ? "Промокод сейчас выключен." : "The promo code is off right now."),
      h("div", { class: "invite-link" },
        h("input", { class: "input", value: link, readonly: true, "aria-label": ru ? "Ссылка партнёра" : "Partner link", onclick: (e) => e.target.select() }),
        h("button", { class: "btn", type: "button", onclick: () => copy(link) }, icon("copy"), ru ? "Ссылка" : "Link"),
        h("button", { class: "btn", type: "button", onclick: () => copy(p.code) }, icon("copy"), p.code)),
      h("div", { class: "partner-stats" },
        stat(ru ? "Продажи" : "Sales", String(p.totals.count)),
        stat(STATUS.hold, rubles(p.totals.hold)), stat(STATUS.due, rubles(p.totals.due)), stat(STATUS.paid, rubles(p.totals.paid))),
      p.sales.length
        ? h("ul", { class: "partner-sales" }, p.sales.map((s) => h("li", { class: s.status },
          h("span", {}, day(s.date)),
          h("span", { class: "grow" }, `${s.plan} · ${ru ? (s.months === 12 ? "год" : "месяц") : (s.months === 12 ? "year" : "month")} · ${rubles(s.amount)}`),
          h("strong", {}, `+${rubles(s.commission)}`),
          h("small", {}, STATUS[s.status]))))
        : h("p", { class: "muted small" }, ru ? "Продаж пока нет. Здесь появится каждая покупка по вашему коду." : "No sales yet. Every purchase with your code will show up here."),
      h("p", { class: "muted small" }, ru
        ? `Продажа проверяется ${p.hold_days} дней на случай возврата. Выплаты раз в месяц, от ${rubles(p.min_payout)}.`
        : `A sale is on hold for ${p.hold_days} days in case of a refund. Payouts are monthly, from ${rubles(p.min_payout)}.`),
    ].filter(Boolean));
    wrap.hidden = false;
  }).catch(() => wrap.remove());
  return wrap;
}
