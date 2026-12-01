import { lineChart, barChart, color } from "./charts.js";

const get = (n) => fetch(`data/${n}.json`).then((r) => r.json());
const [meta, daily, latest, ranking, diurnal, exceed] = await Promise.all(["meta", "daily", "latest", "ranking", "diurnal", "exceedance"].map(get));
const $ = (id) => document.getElementById(id);
const AQI_CLASS = { "Good": "b-good", "Moderate": "b-warn", "Unhealthy for sensitive groups": "b-warn" };
const badge = (c) => `<span class="badge ${AQI_CLASS[c] || "b-bad"}">${c}</span>`;

const ageH = (Date.now() - Date.parse(meta.generated_at)) / 3.6e6;
$("fresh").innerHTML = `Last pipeline run: ${meta.generated_at.replace("T", " ").replace("+00:00", " UTC")} ${ageH > 36 ? '<span class="badge b-bad">stale</span>' : '<span class="badge b-good">fresh</span>'}`;

const dhaka = latest.find((r) => r.city === "Dhaka");
$("kpis").innerHTML = [
  [`${dhaka.pm2_5_24h} μg/m³`, "Dhaka PM2.5, last 24 h mean"],
  [`${(dhaka.pm2_5_24h / 15).toFixed(1)}×`, "the WHO 24-hour guideline"],
  [badge(dhaka.category), `Dhaka AQI now: ${dhaka.aqi_now}`],
  [meta.overall.rows.toLocaleString(), `hourly rows, ${meta.overall.days} days, ${meta.overall.cities} cities`],
].map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join("");

const cities = [...new Set(daily.map((d) => d.city))];
lineChart($("daily"), {
  series: cities.map((c) => ({ name: c, points: daily.filter((d) => d.city === c && d.complete).map((d) => [Date.parse(d.day), d.pm2_5]) })),
  yLabel: "μg/m³", refLines: [{ y: 15, label: "WHO 15" }], height: 320,
});
$("latest").innerHTML = `<thead><tr><th>city</th><th class="num">PM2.5</th><th class="num">PM10</th><th class="num">AQI now</th><th>category</th></tr></thead><tbody>${latest.map((r) => `<tr><td>${r.city}</td><td class="num">${r.pm2_5_24h}</td><td class="num">${r.pm10_24h}</td><td class="num">${r.aqi_now ?? "—"}</td><td>${r.category ? badge(r.category) : "—"}</td></tr>`).join("")}</tbody>`;
barChart($("ranking"), { labels: ranking.map((r) => r.city), values: ranking.map((r) => r.pm2_5_7d), valueFmt: (v) => `${v} μg/m³`, colors: ranking.map((_, i) => color(i)) });
lineChart($("diurnal"), { series: [{ name: "Dhaka", points: diurnal.map((d) => [d.hour, d.dhaka]) }, { name: "All cities", points: diurnal.map((d) => [d.hour, d.all_cities]) }], time: false, yLabel: "μg/m³", height: 240 });
$("exceed").innerHTML = `<thead><tr><th>city</th><th class="num">days</th><th class="num">over WHO</th><th class="num">share</th><th class="num">worst day</th></tr></thead><tbody>${exceed.map((r) => `<tr><td>${r.city}</td><td class="num">${r.complete_days}</td><td class="num">${r.days_over_who}</td><td class="num">${r.pct_over_who}%</td><td class="num">${r.worst_day_pm2_5}</td></tr>`).join("")}</tbody>`;
