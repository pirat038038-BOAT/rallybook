// worker/leagueCalendar.ts
var base = "https://www.flashscore.co.uk/volleyball/";
var pairs = (path) => [path, path + "-women"];
var paths = [
  "france/ligue-b",
  "iran/super-league",
  ...pairs("turkey/1-ligi"),
  ...pairs("germany/2-bundesliga-north"),
  ...pairs("germany/2-bundesliga-south"),
  "germany/2-bundesliga-pro-women",
  "germany/2-bundesliga-play-offs",
  ...pairs("austria/2-bundesliga"),
  ...pairs("croatia/prva-liga"),
  ...pairs("czech-republic/1-liga"),
  ...pairs("denmark/1-division-east"),
  ...pairs("denmark/1-division-west"),
  "belarus/division-a",
  "belarus/championship-women",
  "bosnia-herzegovina/premijer-liga",
  ...pairs("latvia/nacionala-liga"),
  ...pairs("ukraine/superleague"),
  ...pairs("ukraine/ukrainian-cup"),
  ...pairs("australia/avl"),
  ...pairs("indonesia/proliga"),
  "india/prime-volleyball",
  "philippines/pvl-women",
  "philippines/spikers-turf",
  "argentina/liga-women",
  "peru/lnsv",
  "poland/i-liga-women",
  "bulgaria/bulgaria-cup",
  ...pairs("greece/greek-cup"),
  ...pairs("portugal/taca-de-portugal"),
  ...pairs("switzerland/swiss-cup"),
  "estonia/emv",
  "spain/copa-de-la-reina-women",
  "spain/copa-del-rey",
  "russia/cup-of-siberia-and-far-east-women",
  "europe/bene-conference",
  ...pairs("africa/african-club-championship"),
  ...pairs("italy/coppa-italia-a2"),
  ...pairs("south-america/south-american-club-championship")
];
var groups = (items) => Array.from({ length: Math.ceil(items.length / 8) }, (_, i) => items.slice(i * 8, i * 8 + 8));
var leagueGroups = groups(paths);
var countryNames = { "Turkey": "Turkiye", "Czech Republic": "Czechia" };
var day = (t) => new Date(t + 252e5).toISOString().slice(0, 10);
var url = (slug) => base + slug + "/fixtures/";
var codes = "AA AD AB AC AE AF PX PY ER AG AH BA BB BC BD BE BF BG BH BI BJ".split(" ");
var status = (a, c) => c === "4" ? "postponed" : c === "5" ? "cancelled" : a === "1" ? "scheduled" : a === "2" ? "live" : a === "3" && ["3", "54"].includes(c) ? "finished" : "unknown";
var field = (s) => Object.fromEntries(s.split("¬").filter((v) => v.includes("÷")).map((v) => v.split("÷", 2)));
var text = (s) => s?.replace(/&amp;/g, "&").replace(/&#39;/g, "'").trim();
var validId = (v) => !!v && /^[0-9a-zA-Z]{4,20}$/.test(v);
var count = (s) => /^\d{1,3}$/.test(s) ? Number(s) : null;
function parseLeague(html, slug, checked = Date.now()) {
  const league3 = text(html.match(/class="heading__name">([^<]{1,122})</)?.[1] || "");
  const season2 = html.match(/class="heading__info">\s*((?:19|20)\d\d(?:[/-](?:\d{2}|\d{4}))?)\s*</)?.[1];
  const gender = slug.endsWith("-women") ? "F" : "M";
  if (!season2 || !league3 || /\bwomen\b/i.test(league3) !== (gender === "F")) throw Error("Unverified league heading");
  const games = /* @__PURE__ */ new Map();
  let country = "", competition = "";
  const feeds = /initialFeeds\[['"](?:results|fixtures)['"]\]\s*=\s*\{\s*data:\s*\x60(SA÷12¬[^\x60]*)\x60/g;
  for (const feed of html.matchAll(feeds)) {
    let group = null;
    for (const event of feed[1].split("~")) {
      if (event.startsWith("ZA÷")) {
        const g = field(event);
        group = null;
        if (g.ZL !== "/volleyball/" + slug + "/") continue;
        if (!validId(g.ZEE) || !validId(g.ZC) || !g.ZY || !g.ZA || country && country !== g.ZY || competition && competition !== g.ZEE) throw Error("Inconsistent tournament");
        group = g;
        country = g.ZY;
        competition = g.ZEE;
      } else if (group && event.startsWith("AA÷")) {
        const m = field(event);
        if (!validId(m.AA) || !/^\d{10}$/.test(m.AD) || !m.AE || !m.AF || m.AE === m.AF || !validId(m.PX) || !validId(m.PY) || m.PX === m.PY) throw Error("Unverified league fixture");
        const row = [group.ZC, group.ZA, ...codes.map((k) => m[k] ?? null)];
        const old = games.get(m.AA);
        if (old && JSON.stringify(old) !== JSON.stringify(row)) throw Error("Ambiguous calendar ID");
        games.set(m.AA, row);
      }
    }
  }
  if (!games.size) throw Error("Missing league results or fixtures");
  return { checked, league: league3, season: season2, gender, competition, country: countryNames[country] || country, games: [...games.values()] };
}
function unpackLeague(page2, slug, first, last) {
  const { country, gender, league: league3, season: season2, competition, checked } = page2;
  const rows = [];
  for (const [stage, heading, ...values] of page2.games) {
    const instant2 = Number(values[1]) * 1e3;
    const date = day(instant2);
    if (date < first || date > last) continue;
    const g = Object.fromEntries(codes.map((k, i) => [k, values[i]]));
    const state2 = status(g.AB, g.AC);
    const row = {
      id: g.AA,
      home: text(g.AE),
      away: text(g.AF),
      country,
      gender,
      league: league3,
      season: season2,
      season_source: url(slug),
      start: new Date(instant2).toISOString(),
      status: state2,
      url: "https://m.flashscore.co.uk/match/" + g.AA + "/",
      round: [heading.split(" - ").slice(1).join(" - "), g.ER].filter(Boolean).join(" · ") || null,
      raw: {
        league_label: heading,
        league_path: slug,
        calendar_status: g.AC,
        home_flash_id: g.PX,
        away_flash_id: g.PY,
        time_source: url(slug),
        time_checked_at: new Date(checked).toISOString(),
        season_evidence: { kind: "league_calendar", competition, stage, fixture: g.AA, season: season2 }
      }
    };
    if (state2 === "finished" || state2 === "live") {
      row.home_score = count(g.AG);
      row.away_score = count(g.AH);
      if (state2 === "finished" && (!Number.isInteger(row.home_score) || !Number.isInteger(row.away_score) || Math.max(row.home_score, row.away_score) > 3 || row.home_score === row.away_score)) continue;
      if (g.AC !== "54") for (let j = 1; j <= 5; j++) {
        const a = count(g["B" + String.fromCharCode(63 + j * 2)]), b = count(g["B" + String.fromCharCode(64 + j * 2)]);
        if (a == null || b == null) break;
        row["home_set" + j] = a;
        row["away_set" + j] = b;
      }
    }
    rows.push(row);
  }
  return rows;
}
async function leagueBatch(get, slugs, first, last, storage) {
  const result = { rows: [], failedCalendars: [], calendarCount: 0 };
  let rateLimited = false;
  for (let i = 0; i < slugs.length; i += 2) {
    await Promise.all(slugs.slice(i, i + 2).map(async (slug) => {
      try {
        const key2 = "volley-league-1/" + slug;
        let page2 = await storage.get(key2);
        const now2 = Date.now();
        const ttl = page2?.games?.some((g) => day(g[3] * 1e3) === day(now2)) ? 9 * 6e4 : 2 * 36e5;
        if (!page2 || now2 - page2.checked >= ttl || page2.checked > now2) {
          if (rateLimited) throw Error("Calendar service busy");
          page2 = parseLeague(await get(url(slug)), slug);
          if (JSON.stringify(page2).length < 88e3) await storage.put(key2, page2).catch(() => {
          });
        }
        result.rows.push(...unpackLeague(page2, slug, first, last));
        result.calendarCount++;
      } catch (e) {
        if (/HTTP (?:403|429|503)/.test(String(e))) rateLimited = true;
        result.failedCalendars.push(slug);
      }
    }));
  }
  return result;
}
async function readLeagues(read, first, last, extra2 = []) {
  const out = { rows: [], failedCalendars: [], calendarCount: 0 };
  const all = [...leagueGroups, ...groups(extra2.filter((k) => !paths.includes(k)))];
  for (let i = 0; i < all.length; i += 2) {
    await Promise.all(all.slice(i, i + 2).map(async (group, n) => {
      try {
        const chunk = await read(i + n, group);
        if (!Array.isArray(chunk?.rows) || chunk.calendarCount + chunk.failedCalendars.length !== group.length) throw Error("Invalid chunk");
        out.rows.push(...chunk.rows.filter((r) => {
          const d = day(Date.parse(r.start));
          return d >= first && d <= last;
        }));
        out.failedCalendars.push(...chunk.failedCalendars);
        out.calendarCount += chunk.calendarCount;
      } catch {
        out.failedCalendars.push(...group);
      }
    }));
  }
  return out;
}
var name = (s) => s.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]/g, "");
var same = (a, b) => a.id === b.id && a.gender === b.gender && a.country === b.country && name(a.home) === name(b.home) && name(a.away) === name(b.away);
function mergeCalendars(pages, week, previous) {
  const rows = /* @__PURE__ */ new Map();
  const prior = new Map(previous.map((r) => [r.id, r]));
  for (const r of pages.rows) rows.set(r.id, r);
  for (const m of week || []) {
    const calendar2 = rows.get(m.id);
    const proof = calendar2 || prior.get(m.id);
    if (proof && same(proof, m) && proof.raw.season_evidence?.kind === "league_calendar") {
      if (calendar2?.status === "finished" && ["scheduled", "live"].includes(m.status)) continue;
      const r = {
        ...m,
        league: proof.league,
        season: proof.season,
        season_source: proof.season_source,
        round: proof.round || m.round,
        raw: { ...proof.raw, ...m.raw }
      };
      if (m.start.length === 10 && calendar2) r.start = calendar2.start;
      if (Date.parse(r.start) !== Date.parse(proof.start)) {
        delete r.raw.time_source;
        delete r.raw.time_checked_at;
      }
      if (m.status === "finished" && calendar2?.status === "finished" && m.home_set1 == null && m.home_score === calendar2.home_score && m.away_score === calendar2.away_score)
        for (let i = 1; i <= 5; i++) for (const side of ["home", "away"]) r[side + "_set" + i] = calendar2[side + "_set" + i];
      rows.set(r.id, r);
    } else if (!calendar2) rows.set(m.id, m);
  }
  for (const row of rows.values()) {
    if (row.status === "scheduled" && row.start.length > 10) {
      row.raw.time_basis = "provider_schedule";
      row.raw.time_note = "เวลาตามตารางของ Flashscore อาจเปลี่ยนได้เมื่อผู้จัดประกาศยืนยัน";
    } else if (row.raw.time_basis === "provider_schedule") {
      delete row.raw.time_basis;
      delete row.raw.time_note;
    }
  }
  return { ...pages, rows: [...rows.values()], weekUnavailable: week === null };
}
function reconcileLeagues(parts) {
  const supplement2 = parts.find((p) => p.source.key === "flash");
  if (!supplement2) return;
  const key2 = (m) => {
    const pair2 = [m.home, m.away].map((t) => name(String(t || "").replace(/\s+(?:\(W\)|W)$/i, ""))).sort();
    if (!pair2[0] || pair2[0] === pair2[1]) return null;
    return [m.date, m.country, m.gender, ...pair2].join("|");
  };
  const covered = /* @__PURE__ */ new Set();
  for (const p of parts) if (p !== supplement2) for (const r of p.rows) {
    const k = key2(r);
    if (k && !r.stale) covered.add(k);
  }
  supplement2.rows = supplement2.rows.filter((m) => !covered.has(key2(m) || ""));
  supplement2.source.count = supplement2.rows.length;
}

// worker/asia.ts
import { load } from "./slim.mjs";
var jp = "https://www.svleague.jp";
var kr = "https://user-api.kovo.co.kr";
var krPage = "https://kovo.co.kr/games/v-leagues/schedules";
var sides = ["home", "away"];
var title = (g) => g === "F" ? "Women" : "Men";
var pad = (n) => String(n).padStart(2, "0");
var clean = (s) => s?.trim().replace(/\s+/g, " ") || null;
var link = (s) => s ? new URL(s, jp).href : null;
function day2(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || new Date(value).toISOString().slice(0, 10) !== value) throw Error("Invalid schedule day");
  return value;
}
function tomorrow(date) {
  return new Date(Date.parse(day2(date)) + 864e5).toISOString().slice(0, 10);
}
function bangkok(stamp3) {
  if (stamp3.length === 10) return stamp3;
  return new Date(Date.parse(stamp3) + 7 * 36e5).toISOString().slice(0, 10);
}
function localTime(date, note) {
  const m = note?.match(/\b(\d{1,2}):([0-5]\d)(?::([0-5]\d))?\b/);
  if (!m) return date;
  if (+m[1] > 23) throw Error("Invalid match time");
  return date + "T" + pad(+m[1]) + ":" + m[2] + ":" + (m[3] || "00") + "+09:00";
}
function jpDay($, date, season2, gender) {
  const list2 = $("dl#match-list");
  const headers2 = list2.length ? list2.children("dt") : $.root().children("dt");
  const games = list2.length ? list2.children("dd") : $.root().children("dd");
  if (!headers2.length || games.length !== headers2.length) throw Error("Invalid SV.LEAGUE rows on " + date);
  return games.toArray().map((node, i) => {
    const header = headers2.eq(i);
    const game = $(node);
    const href = (name2) => game.find("a").filter((_, el) => clean($(el).text()) === name2).first().attr("href");
    const detail2 = href("Detail");
    const id2 = detail2?.match(/^\/en\/match\/detail\/(\d+)\/?$/)?.[1];
    const teams = game.children("ul").children("li");
    if (!id2 || teams.length !== 2) throw Error("Invalid SV.LEAGUE fixture on " + date);
    const channels = header.children("ul").children("li");
    const broadcasts = channels.find("ul > li").toArray().map((el) => ({
      name: clean($(el).text()),
      logo: null,
      url: null
    }));
    for (const el of channels.children("a[href]").toArray()) {
      const a = $(el);
      const img = a.children("img");
      const logo2 = link(img.attr("src"));
      const name2 = clean(img.attr("alt")) || clean(a.text()) || logo2?.split("/").pop()?.split(".")[0] || null;
      broadcasts.push({ name: name2, logo: logo2, url: link(a.attr("href")) });
    }
    const note = clean(game.children("div.time").text());
    const raw = {
      conference: clean(header.find("div > b > em").text()),
      broadcasts,
      ticket_url: link(href("Ticket")),
      live_url: link(game.find("div.live > a").attr("href")),
      schedule_note: note
    };
    const row = {
      id: id2,
      url: jp + detail2,
      country: "Japan",
      league: "SV.LEAGUE " + title(gender),
      gender,
      season: season2,
      round: clean(header.children("div").children("b").text()),
      venue: clean(header.children("div").children("p").text()),
      raw,
      start: localTime(date, note)
    };
    sides.forEach((side, index) => {
      const team2 = teams.eq(index);
      const label3 = clean(team2.children("b").text());
      const cells = team2.children("div.game").children("span");
      if (!label3 || cells.length !== 6 || clean(team2.children("em").text()) !== side.toUpperCase()) {
        throw Error("Invalid SV.LEAGUE score columns for " + id2);
      }
      row[side] = label3;
      row[side + "_logo"] = link(team2.children("img").attr("src"));
      cells.each((n, el) => {
        const value = clean($(el).text());
        if (value && !/^\d+$/.test(value)) throw Error("Invalid SV.LEAGUE points");
        row[side + (n === 5 ? "_score" : "_set" + (n + 1))] = value ? Number(value) : null;
      });
    });
    if (/postpon/i.test(note || "")) row.status = "postponed";
    else if (/cancel/i.test(note || "")) row.status = "cancelled";
    else if (row.home_score === 3 || row.away_score === 3) row.status = "finished";
    else if (raw.live_url) row.status = "live";
    else if (row.home_score === null && row.away_score === null) row.status = "scheduled";
    else row.status = "unknown";
    return row;
  });
}
function japan(gender) {
  const base3 = jp + "/en/match/sv/" + title(gender).toLowerCase() + "/";
  return async (get, first, last, previous) => {
    const end = tomorrow(last);
    const rows = [];
    for (let month = first.slice(0, 7); month <= end.slice(0, 7); ) {
      const [y, m] = month.split("-").map(Number);
      const year = m >= 7 ? y : y - 1;
      const season2 = year + "-" + String(year + 1).slice(-2);
      const monthly = base3 + "?s=" + year + "&y=" + y + "&m=" + m;
      const $ = load(await get(monthly));
      if (!$("select#select-ym").length || !$("dl#match-list").length) throw Error("Missing SV.LEAGUE calendar");
      const option = $('#select-ym > option[value="' + y + ":" + m + '"]');
      if (option.length) {
        if (!option.is("[selected]")) throw Error("Incorrect SV.LEAGUE month");
        const days = $('div[id^="div_day_"]');
        if (!days.length) throw Error("Missing SV.LEAGUE dates");
        const active = $("#select-d").attr("value");
        for (const el of days.toArray()) {
          const d = Number($(el).attr("id").slice("div_day_".length));
          const date = day2(month + "-" + pad(d));
          if (date < first || date > end) continue;
          const page2 = String(d) === active ? $ : load(await get(monthly + "&d=" + d + "&mode=ajax"));
          rows.push(...jpDay(page2, date, season2, gender));
        }
      }
      month = new Date(Date.UTC(y, m, 1)).toISOString().slice(0, 7);
    }
    if (!rows.length) return [];
    const prior = new Map(previous.map((row) => [String(row.id), row]));
    const teams = /* @__PURE__ */ new Map();
    for (const item of previous) {
      for (const side of sides) {
        const logo2 = item[side + "_logo"];
        if (logo2 && item[side] && item.raw?.[side + "_url"]) {
          teams.set(logo2, { name: item[side], url: item.raw[side + "_url"], short: item.raw[side + "_short"] });
        }
      }
    }
    if (rows.some((row) => sides.some((side) => teams.get(row[side + "_logo"])?.short !== row[side]))) {
      const $ = load(await get(base3.replace("/match/", "/team/")));
      for (const el of $("li > div img[src]").toArray()) {
        const logo2 = link($(el).attr("src"));
        const team2 = $(el).closest("li");
        const name2 = clean(team2.children("b").text());
        if (name2 && logo2) teams.set(logo2, { name: name2, url: link(team2.find("ul > li > a").first().attr("href")) });
      }
    }
    for (const row of rows) {
      const old = prior.get(row.id);
      const same2 = old?.raw && old.url === row.url && old.start?.slice(0, 10) === row.start.slice(0, 10) && sides.every((side) => old.raw[side + "_short"] === row[side] && old[side + "_logo"] === row[side + "_logo"]);
      if (same2) {
        row.venue ||= old.venue;
        if (old.raw.detail_checked_at) row.raw.detail_checked_at = old.raw.detail_checked_at;
        if (row.status === "finished" && old.status === row.status && sides.every((side) => old[side + "_score"] === row[side + "_score"])) {
          const keys = Array.from({ length: row.home_score + row.away_score }, (_, n) => sides.map((side) => side + "_set" + (n + 1))).flat();
          if (keys.every((k) => Number.isInteger(old[k]) && (row[k] == null || row[k] === old[k]))) {
            for (const key2 of keys) row[key2] ??= old[key2];
          }
        }
      }
      if (row.start.length === 10 && ["live", "finished"].includes(row.status)) {
        const age = Date.now() - Date.parse(row.raw.detail_checked_at);
        if (same2 && old.start.endsWith("+09:00")) {
          row.start = old.start;
          if (old.raw.time_source === row.url + "?tab=info") {
            row.raw.time_source = old.raw.time_source;
            row.raw.time_checked_at = old.raw.time_checked_at;
          }
        } else if (last >= bangkok((/* @__PURE__ */ new Date()).toISOString()) && (row.status === "live" || !(age >= 0 && age < 24 * 36e5))) {
          row.raw.detail_checked_at = (/* @__PURE__ */ new Date()).toISOString();
          try {
            const $ = load(await get(row.url + "?tab=info"));
            const stamp3 = $("div.date").first();
            if (clean(stamp3.children("em").first().text()) !== row.start.replace(/-/g, ".")) {
              throw Error("Incorrect SV.LEAGUE detail day for " + row.id);
            }
            const heading = $(".heading").first();
            row.venue ||= clean(heading.find(".venue").first().text()) || null;
            const score3 = heading.find(".score").first();
            const wins = score3.children("strong").toArray().map((el) => clean($(el).text()));
            const sets = score3.find("ul > li").toArray().map((el) => clean($(el).text())?.match(/^(\d+)-(\d+)$/));
            if (wins.length === 2 && wins[0] === String(row.home_score) && wins[1] === String(row.away_score) && sets.length <= 5 && sets.every((set, i) => set && sides.every((side, j) => {
              const value = row[side + "_set" + (i + 1)];
              return value == null || value === Number(set[j + 1]);
            }))) {
              sets.forEach((set, i) => sides.forEach((side, j) => {
                row[side + "_set" + (i + 1)] ??= Number(set[j + 1]);
              }));
            }
            row.start = localTime(row.start, stamp3.children("em").eq(1).text() || stamp3.nextAll("b").first().text());
          } catch {
            row.raw.detail_unavailable = true;
          }
        }
      }
      if (row.start.length === 10) row.raw.time_note = "Time not published (Japan local date)";
      for (const side of sides) {
        const team2 = teams.get(row[side + "_logo"]);
        row.raw[side + "_short"] = row[side];
        row[side] = team2?.name || row[side];
        row.raw[side + "_url"] = team2?.url || null;
      }
    }
    return rows.filter((row) => bangkok(row.start) >= first && bangkok(row.start) <= last);
  };
}
async function payload(get, path) {
  const result = JSON.parse(await get(kr + path));
  if (result?.result?.status !== 200 || result.payload == null) throw Error("Missing KOVO schedule data");
  return result.payload;
}
function krGame(game, start, gender, season2) {
  const raw = { ...game };
  raw.broadcasts = Array.from(new Set((game.gtv || "").split(",").map(clean).filter(Boolean))).map((name2) => ({ name: name2, logo: null, url: null }));
  raw.referees = [game.referee, game.subreferee].filter(Boolean).join(", ") || null;
  if (!game.gstime) raw.time_note = "Time not published (Korea local date)";
  const { gnum, seasonCode, leagueCode, round, hspoint, aspoint } = game;
  if (gnum == null || leagueCode == null || !("round" in game) || !("hspoint" in game) || !("aspoint" in game)) throw Error("Invalid KOVO game columns");
  const query = new URLSearchParams({ gcode: "001", seasonCode, leagueCode, round: String(round) });
  const row = {
    id: [seasonCode, leagueCode, gnum].join("-"),
    url: krPage + "/" + gnum + "?" + query,
    country: "South Korea",
    league: "KOVO V-League " + title(gender),
    gender,
    season: season2,
    round: [game.leagueName, game.roundName || (Number(round) > 0 ? String(round) : null)].filter(Boolean).join(" · ") || null,
    start,
    venue: game.place || null,
    raw,
    home: game.hsname || game.hname,
    away: game.asname || game.aname,
    home_logo: game.homeEmblemUrl ?? null,
    away_logo: game.awayEmblemUrl ?? null
  };
  if (!row.home || !row.away) throw Error("Missing KOVO team");
  let started = Boolean(game.score || hspoint || aspoint);
  for (let i = 1; i <= 5; i++) {
    const h = game["hs" + i + "point"], a = game["as" + i + "point"];
    if (h === void 0 || a === void 0) throw Error("Invalid KOVO set columns");
    const played2 = Boolean(h || a);
    started ||= played2;
    row["home_set" + i] = played2 ? h : null;
    row["away_set" + i] = played2 ? a : null;
  }
  row.home_score = started ? hspoint : null;
  row.away_score = started ? aspoint : null;
  row.status = game.getime || hspoint === 3 || aspoint === 3 ? "finished" : started ? "live" : "scheduled";
  return row;
}
function korea(gender) {
  const division3 = gender === "F" ? "2" : "1";
  return async (get, first, last) => {
    const seasons = await payload(get, "/matches/001/seasons");
    if (!Array.isArray(seasons) || !seasons.length) throw Error("Missing KOVO seasons");
    const end = tomorrow(last);
    const rows = [];
    for (const season2 of seasons) {
      const opened = day2(season2.openedAt), closed = day2(season2.closedAt);
      if (opened > end || closed < first) continue;
      if (!season2.season) throw Error("Missing KOVO season code");
      for (let n = 0; ; n++) {
        const query = new URLSearchParams({
          gcode: "001",
          seasonCode: season2.season,
          gender: division3,
          page: String(n),
          size: "500"
        });
        const { page: page2, content } = await payload(get, "/stat/game-schedule?" + query);
        if (page2?.number !== n || !Number.isInteger(page2.totalPages) || !Array.isArray(content)) {
          throw Error("Invalid KOVO schedule page");
        }
        for (const game of content) {
          if (game.gender !== division3 || game.seasonCode !== season2.season || !("gstime" in game)) {
            throw Error("Incorrect KOVO division, season or time");
          }
          const date = day2(game.gdate);
          if (date < first || date > end) continue;
          const stamp3 = localTime(date, game.gstime);
          if (game.gstime && stamp3 === date) throw Error("Incorrect KOVO time");
          const local3 = bangkok(stamp3);
          if (first <= local3 && local3 <= last) {
            rows.push(krGame(game, stamp3, gender, opened.slice(0, 4) + "/" + closed.slice(0, 4)));
          }
        }
        if (n + 1 >= page2.totalPages) break;
      }
    }
    return rows;
  };
}
var asia = {
  jp_w: japan("F"),
  jp_m: japan("M"),
  kr_w: korea("F"),
  kr_m: korea("M")
};

// worker/europe.ts
import { load as load3 } from "./slim.mjs";

// worker/stats.ts
var norm = (s) => String(s || "").normalize("NFKC").trim().toLowerCase().replace(/\s+/g, " ");
function team(m, side) {
  if (m.source === "fivb" && m.raw?.national_team) {
    const code = m.raw[side === "home" ? "TeamACode" : "TeamBCode"];
    const age = m.league?.match(/\bu(?:nder)?[ -]?(\d{2})\b/i)?.[1];
    const category = age || (/\b(?:youth|junior|boys|girls)\b/i.test(m.league) || m.raw.Tournament?.Type === "16" ? norm(m.league) : "senior");
    return [m.gender, m.source, "national", category, norm(code || m[side])].join("|");
  }
  const id2 = m.source === "world" ? m.raw?.[side + "Competitor.id"] : m.source === "flash" ? m.raw?.[side + "_flash_id"] : null;
  return [m.gender, m.source, id2 || [m.country, norm(m[side])].join("/")].join("|");
}
var rankKey = (m, side) => [m.gender, m.league, norm(m[side]), m.raw?.competitionId || ""].join("|");
var finalScore = (m) => m.status === "finished" && [m.home_score, m.away_score].every((x) => Number.isInteger(x) && x >= 0 && x <= 3) && m.home_score !== m.away_score && Math.max(m.home_score, m.away_score) >= 2 && ![m.home, m.away].some((t) => !norm(t) || /^(?:TBD|TBA|Winner|Loser)\b/i.test(norm(t))) && team(m, "home") !== team(m, "away");
var finished = (m) => ["M", "F"].includes(m.gender) && finalScore(m);
var archived = (m) => finished(m) || m.source === "world" && !m.gender && finalScore(m);
var sides2 = ["home", "away"];
function compact(m) {
  const r = {};
  for (const k of ["key", "id", "start", "date", "time", "league", "country", "source", "home", "away", "gender", "home_score", "away_score", "url", "status", "stale"]) r[k] = m[k];
  for (const side of sides2) for (let i = 1; i <= 5; i++) if (m[side + "_set" + i] != null) r[side + "_set" + i] = m[side + "_set" + i];
  if (m.source === "flash") r.raw = { home_flash_id: m.raw?.home_flash_id, away_flash_id: m.raw?.away_flash_id };
  if (m.source === "world") r.raw = Object.fromEntries(["homeCompetitor.id", "awayCompetitor.id", "competitionId"].map((k) => [k, m.raw?.[k]]));
  if (m.source === "fivb" && m.raw?.national_team) r.raw = {
    national_team: true,
    TeamACode: m.raw.TeamACode,
    TeamBCode: m.raw.TeamBCode,
    Tournament: { Type: m.raw.Tournament?.Type }
  };
  return r;
}
function completeSets(m) {
  if (![m.home_score, m.away_score].every((n) => Number.isInteger(n) && n >= 0 && n <= 3) || m.home_score === m.away_score) return [];
  const sets = [];
  let homeWins = 0;
  for (let i = 1; i <= m.home_score + m.away_score; i++) {
    const a = m["home_set" + i], b = m["away_set" + i];
    if (!Number.isInteger(a) || !Number.isInteger(b) || a < 0 || b < 0 || a === b) return [];
    homeWins += Number(a > b);
    sets.push([a, b]);
  }
  const [lastA, lastB] = sets[sets.length - 1];
  return homeWins === m.home_score && lastA > lastB === m.home_score > m.away_score ? sets : [];
}
function indexRows(matches2, ranks) {
  const records = /* @__PURE__ */ new Map(), teams = /* @__PURE__ */ new Map(), table = /* @__PURE__ */ new Map();
  for (const m of matches2) if (finished(m)) {
    const existing = records.get(m.key);
    if (!existing || existing.stale && !m.stale || !!existing.stale === !!m.stale && (completeSets(m).length || !completeSets(existing).length)) {
      records.set(m.key, m);
    }
  }
  for (const m of [...records.values()].sort((a, b) => (b.date + (b.time || "")).localeCompare(a.date + (a.time || "")))) {
    for (const side of sides2) {
      const k = team(m, side);
      if (!teams.has(k)) teams.set(k, []);
      teams.get(k).push(m);
    }
  }
  for (const r of ranks) {
    if (!Number.isInteger(r.rank) || r.rank <= 0 || !norm(r.team)) continue;
    if ([r.played, r.wins].some((n) => n != null && (!Number.isInteger(n) || n < 0)) || r.played != null && r.wins != null && r.wins > r.played) continue;
    const k = [r.gender, r.league, norm(r.team), r.competitionId || ""].join("|");
    table.set(k, r);
  }
  function prior(m, side) {
    return (teams.get(team(m, side)) || []).filter((r) => r.key !== m.key && (r.date < m.date || r.date === m.date && r.time && m.time && r.time < m.time));
  }
  return { prior, rank: (m, side) => table.get(rankKey(m, side)) || null };
}
function score(m, side, r) {
  const isHome = team(m, side) === team(r, "home"), own = isHome ? "home" : "away", other = isHome ? "away" : "home";
  const sets = completeSets(r).map(([a, b]) => isHome ? [a, b] : [b, a]);
  return {
    id: r.key,
    date: r.date,
    opponent: r[other],
    home: isHome,
    won: r[own + "_score"] > r[other + "_score"],
    a: r[own + "_score"],
    b: r[other + "_score"],
    sets,
    league: r.league,
    url: r.url,
    stale: !!r.stale
  };
}
function summary(list2, date) {
  let wins = 0, wonSets = 0, lostSets = 0, wonPts = 0, lostPts = 0, playedSets = 0;
  const split = { home: [0, 0], away: [0, 0] }, bySet = Array.from({ length: 5 }, () => [0, 0, 0, 0]);
  for (const r of list2) {
    const side = r.home ? "home" : "away";
    split[side][1]++;
    if (r.won) {
      wins++;
      split[side][0]++;
    }
    wonSets += r.a;
    lostSets += r.b;
    for (const [i, [a, b]] of r.sets.entries()) {
      wonPts += a;
      lostPts += b;
      playedSets++;
      bySet[i][0] += Number(a > b);
      bySet[i][1]++;
      bySet[i][2] += a;
      bySet[i][3] += b;
    }
  }
  const played2 = list2.length;
  return {
    played: played2,
    wins,
    losses: played2 - wins,
    winRate: played2 ? Math.round(wins / played2 * 1e3) / 10 : null,
    form: list2.map((r) => r.won ? "W" : "L").join(""),
    wonSets,
    lostSets,
    wonPts,
    lostPts,
    playedSets,
    avgPoints: playedSets ? Math.round(wonPts / playedSets * 100) / 100 : null,
    restDays: played2 ? Math.max(0, (Date.parse(date) - Date.parse(list2[0].date)) / 864e5 - 1) : null,
    split,
    bySet
  };
}
function analysis(m, idx, limit = 20) {
  const one = (side) => {
    const list2 = idx.prior(m, side).slice(0, limit).map((r) => score(m, side, r));
    return { name: m[side], rank: idx.rank(m, side), list: list2, summary: summary(list2, m.date) };
  };
  const foe = team(m, "away");
  const h2h = idx.prior(m, "home").filter((r) => sides2.some((side) => team(r, side) === foe)).slice(0, 20).map((r) => score(m, "home", r));
  return { home: one("home"), away: one("away"), h2h, at: m.date };
}
var originalColumns = [
  ...sides2.flatMap((side) => ["current_rank", "rank_group", "rank_source", "form_5", "played_10", "win_pct_10", "sets_for_10", "sets_against_10", "points_per_set_10", "sets_with_points_10", "rest_days"].map((k) => side + "_" + k)),
  "h2h_count",
  "h2h_home_wins",
  "h2h_away_wins",
  "missing_fields"
];
var windows = [5, 10, 20];
var metrics = ["form", "played", "wins", "losses", "win_pct", "sets_for", "sets_against", "points_per_set", "sets_with_points"];
var metadata = ["referee", "assistant_referee", "broadcast", "broadcast_url"];
var lastMeeting = ["h2h_last_date", "h2h_last_home_score", "h2h_last_away_score", "h2h_last_url"];
var statColumns = [.../* @__PURE__ */ new Set([
  ...originalColumns,
  ...metadata,
  "metadata_sources",
  ...lastMeeting,
  ...sides2.flatMap((side) => windows.flatMap((n) => metrics.map((k) => side + "_" + k + "_" + n)))
])];
function label(v) {
  if (typeof v !== "string") return null;
  const s = v.trim().replace(/\s+/g, " ");
  return s && !/^(?:[-–—]+|0|TBD|TBC|TBA|N\/A|null|unknown|pending)$/i.test(s) ? s : null;
}
function link2(v) {
  if (typeof v !== "string" || !/^https?:\/\//i.test(v.trim())) return null;
  try {
    const url2 = new URL(v.trim());
    return url2.hostname && !url2.username && !url2.password ? url2.href : null;
  } catch {
    return null;
  }
}
function officialsAndTV(m) {
  const raw = m.raw || {}, sources = {};
  for (const k of metadata) m[k] = null;
  const assign = (k, value, path) => {
    if (!value || m[k]) return;
    m[k] = value;
    sources[k] = ["raw." + path];
  };
  assign("referee", label(raw.referee), "referee");
  assign("assistant_referee", label(raw.subreferee), "subreferee");
  assign("referee", label(raw.Referee1Name), "Referee1Name");
  assign("assistant_referee", label(raw.Referee2Name), "Referee2Name");
  const combined = label(raw.referees);
  if (combined && !["referee", "subreferee", "Referee1Name", "Referee2Name"].some((k) => Object.hasOwn(raw, k))) {
    const numbered = /\bReferee\s*[12]\s*:/i.test(combined);
    const refs = combined.split(/\s*\|\s*|\s+\/\s+|\s*[,;]\s*(?=Referee\s*[12]\s*:)/i);
    for (const [i, part] of refs.entries()) {
      const match3 = part.match(/^Referee\s*([12])\s*:\s*(.*)$/i);
      const slot = match3 ? Number(match3[1]) - 1 : i;
      if ((!numbered || match3) && slot < 2) assign(slot ? "assistant_referee" : "referee", label(match3 ? match3[2] : part), "referees");
    }
  }
  const names2 = /* @__PURE__ */ new Map(), paths2 = /* @__PURE__ */ new Set();
  const name2 = (value, path) => {
    const text4 = label(value);
    if (!text4 || /^(?:live|watch(?: back)?|https?:\/\/.*)$/i.test(text4) || names2.has(norm(text4))) return;
    names2.set(norm(text4), text4);
    paths2.add("raw." + path);
  };
  assign("broadcast_url", link2(raw.LiveStreamUri), "LiveStreamUri");
  assign("broadcast_url", link2(raw.watch_url), "watch_url");
  if (typeof raw.gtv === "string") for (const v of raw.gtv.split(",")) name2(v, "gtv");
  if (Array.isArray(raw.broadcasts)) for (const [i, b] of raw.broadcasts.entries()) {
    const path = "broadcasts[" + i + "]";
    name2(typeof b === "string" ? b : b?.name, path + (typeof b === "string" ? "" : ".name"));
    if (!m.broadcast_url) assign("broadcast_url", link2(b?.url), path + ".url");
  }
  if (names2.size) {
    m.broadcast = [...names2.values()].join(" / ");
    sources.broadcast = [...paths2];
  }
  m.metadata_sources = sources;
}
function enrich(row, idx) {
  const m = { ...row }, stats = analysis(m, idx, 20);
  officialsAndTV(m);
  for (const side of ["home", "away"]) {
    const { rank, list: list2, summary: all } = stats[side];
    const set = (key2, v) => m[side + "_" + key2] = v;
    set("current_rank", rank?.rank ?? null);
    set("rank_group", rank?.group ?? null);
    set("rank_source", rank?.source ?? null);
    set("rest_days", all.restDays);
    for (const n of windows) {
      const s = list2.length <= n ? all : summary(list2.slice(0, n), m.date);
      const metric = (k, value) => set(k + "_" + n, value);
      metric("form", s.form || null);
      metric("played", s.played);
      metric("wins", s.played ? s.wins : null);
      metric("losses", s.played ? s.losses : null);
      metric("win_pct", s.winRate);
      metric("sets_for", s.played ? s.wonSets : null);
      metric("sets_against", s.played ? s.lostSets : null);
      metric("points_per_set", s.avgPoints);
      metric("sets_with_points", s.playedSets);
    }
  }
  const last = stats.h2h[0];
  m.h2h_count = stats.h2h.length;
  m.h2h_home_wins = last ? stats.h2h.filter((r) => r.won).length : null;
  m.h2h_away_wins = last ? stats.h2h.length - m.h2h_home_wins : null;
  m.h2h_last_date = last?.date ?? null;
  m.h2h_last_home_score = last?.a ?? null;
  m.h2h_last_away_score = last?.b ?? null;
  m.h2h_last_url = last?.url ?? null;
  m.missing_fields = missing(m);
  return m;
}
var baseKeys = ["date", "time", "country", "league", "gender", "round", "season", "home", "away", "venue", "status", "url", "home_current_rank", "away_current_rank", "home_form_5", "away_form_5"];
function core(m) {
  const keys = [...baseKeys];
  if (["live", "finished"].includes(m.status)) keys.push("home_score", "away_score");
  if (m.status === "finished" && Number.isInteger(m.home_score) && Number.isInteger(m.away_score))
    for (let n = 1; n <= Math.min(5, m.home_score + m.away_score); n++) keys.push("home_set" + n, "away_set" + n);
  return keys;
}
var optionalKeys = [...metadata, "home_logo", "away_logo", ...sides2.flatMap((side) => [
  side + "_rank_source",
  side + "_rest_days",
  ...windows.map((n) => side + "_points_per_set_" + n)
]), ...lastMeeting];
function optional(m) {
  const raw = m.raw || {}, keys = [];
  const declared = (k) => Object.hasOwn(raw, k);
  if (m.referee || declared("referee") || declared("Referee1Name") || declared("referees")) keys.push("referee");
  if (m.assistant_referee || declared("subreferee") || declared("Referee2Name") || declared("referees")) keys.push("assistant_referee");
  if (m.broadcast || declared("gtv") || Array.isArray(raw.broadcasts) && (!raw.broadcasts.length && !declared("LiveStreamUri") || raw.broadcasts.some((b) => typeof b === "string" || b && Object.hasOwn(b, "name") && norm(b.name) !== "live"))) keys.push("broadcast");
  if (m.broadcast_url || declared("watch_url") || declared("LiveStreamUri") || Array.isArray(raw.broadcasts) && raw.broadcasts.some((b) => b?.url)) keys.push("broadcast_url");
  if (m.home_logo || m.away_logo) keys.push("home_logo", "away_logo");
  for (const side of sides2) {
    if (m[side + "_current_rank"] != null) keys.push(side + "_rank_source");
    if (m[side + "_played_20"] > 0) keys.push(side + "_rest_days");
    for (const n of windows) if (m[side + "_played_" + n] > 0) keys.push(side + "_points_per_set_" + n);
  }
  if (m.h2h_count > 0) keys.push(...lastMeeting);
  return keys;
}
function applicable(m) {
  return [...core(m), ...optional(m)];
}
function populated(k, v) {
  if (v == null || k === "status" && v === "unknown") return false;
  if (typeof v === "string") return v.trim() !== "";
  if (Array.isArray(v)) return k === "missing_fields" || v.length > 0;
  if (typeof v === "object") return Object.keys(v).length > 0;
  return true;
}
function missing(m) {
  return applicable(m).filter((k) => !populated(k, m[k]));
}
var restricted = /* @__PURE__ */ new Set([
  ...optionalKeys,
  "metadata_sources",
  "home_score",
  "away_score",
  "home_rank_group",
  "away_rank_group",
  ...sides2.flatMap((side) => [1, 2, 3, 4, 5].map((n) => side + "_set" + n))
]);
var prerequisites = /* @__PURE__ */ new Map([["h2h_home_wins", "h2h_count"], ["h2h_away_wins", "h2h_count"]]);
for (const side of sides2) for (const n of windows) for (const k of metrics) {
  if (k !== "played" && k !== "sets_with_points") prerequisites.set(side + "_" + k + "_" + n, side + "_played_" + n);
}
function overview(data) {
  const leagues = /* @__PURE__ */ new Map(), columns = /* @__PURE__ */ new Map();
  const additional = new Map(optionalKeys.map((k) => [k, [0, 0]]));
  const all = /* @__PURE__ */ new Map(), raw = /* @__PURE__ */ new Map(), fields2 = [];
  const total = data.matches.length;
  for (const k of new Set(data.columns || [])) {
    const c = { filled: 0, empty: 0, total, available: 0, unavailable: 0 };
    all.set(k, c);
    if (k.startsWith("raw.")) raw.set(k.slice(4), c);
    else fields2.push(k);
  }
  const feeds = /* @__PURE__ */ new Map();
  for (const m of data.matches) {
    const id2 = [m.source, m.country, m.league, m.gender].join("|");
    if (!leagues.has(id2)) leagues.set(id2, { id: id2, country: m.country, league: m.league, gender: m.gender, n: 0, total: 0, missing: 0, fields: {} });
    const g = leagues.get(id2);
    const keys = core(m), extra2 = optional(m);
    g.n++;
    g.total += keys.length;
    for (const k of keys) {
      if (!columns.has(k)) columns.set(k, [0, 0]);
      const v = columns.get(k);
      v[1]++;
      if (!populated(k, m[k])) {
        g.missing++;
        g.fields[k] = (g.fields[k] || 0) + 1;
      } else v[0]++;
    }
    for (const k of extra2) {
      const v = additional.get(k);
      v[1]++;
      if (populated(k, m[k])) v[0]++;
    }
    const relevant = /* @__PURE__ */ new Set([...keys, ...extra2]);
    if (extra2.some((k) => metadata.includes(k))) relevant.add("metadata_sources");
    for (const k of fields2) {
      const c = all.get(k);
      const requirement = prerequisites.get(k);
      if (populated(k, m[k])) {
        c.filled++;
        c.available++;
      } else if (requirement ? m[requirement] > 0 : !restricted.has(k) || relevant.has(k)) c.available++;
    }
    if (!feeds.has(m.source)) feeds.set(m.source, { count: 0, declared: /* @__PURE__ */ new Set() });
    const feed = feeds.get(m.source);
    feed.count++;
    for (const k of Object.keys(m.raw || {})) {
      const c = raw.get(k);
      if (!c) continue;
      feed.declared.add(c);
      if (populated("raw." + k, m.raw[k])) c.filled++;
    }
  }
  for (const feed of feeds.values()) for (const c of feed.declared) c.available += feed.count;
  for (const c of all.values()) {
    c.empty = c.available - c.filled;
    c.unavailable = total - c.available;
  }
  return {
    leagues: [...leagues.values()],
    columns: Object.fromEntries(columns),
    optional_fields: Object.fromEntries(additional),
    all_columns: Object.fromEntries(all)
  };
}

// worker/backgroundWorld.ts
var positive = (n) => typeof n === "number" && Number.isSafeInteger(n) && n > 0;
var text2 = (v, max = 128) => {
  if (typeof v !== "string" || v.length > max) return "";
  const s = v.trim().replace(/\s+/g, " ");
  return /^(?:-|–|—|tba|tbd|unknown|null|n\/a)$/i.test(s) ? "" : s;
};
var array = (v) => Array.isArray(v) ? v : [];
function instant(value) {
  if (typeof value !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)$/.test(value)) return NaN;
  const ms = Date.parse(value);
  if (!Number.isFinite(ms) || Number(value.slice(11, 13)) > 23 || new Date(value.slice(0, 10)).toISOString().slice(0, 10) !== value.slice(0, 10)) return NaN;
  return ms;
}
function validatedSets(game, m) {
  const length = m.home_score + m.away_score;
  const seen = /* @__PURE__ */ new Set();
  const match3 = { home_score: m.home_score, away_score: m.away_score };
  if (!Array.isArray(game.stages) || game.stages.length > 16) return;
  for (const stage of game.stages) {
    const h = stage?.homeCompetitorScore, a = stage?.awayCompetitorScore;
    if (stage?.shortName === "Sets") {
      if (h !== m.home_score || a !== m.away_score) return;
      continue;
    }
    const num2 = /^S(\d+)$/.exec(stage?.shortName);
    if (!num2) continue;
    const n = Number(num2[1]);
    if (n < 1 || n > 5 || seen.has(n)) return;
    seen.add(n);
    if (n > length) {
      if (stage.isEnded || ![h, a].every((v) => v == null || v === -1 || v === 0)) return;
      continue;
    }
    if (stage.isEnded === false || ![h, a].every((v) => Number.isInteger(v) && v >= 0 && v <= 200)) return;
    const target = n === 2 * Math.max(m.home_score, m.away_score) - 1 ? 15 : 25;
    if (Math.max(h, a) !== Math.max(target, Math.min(h, a) + 2)) return;
    match3["home_set" + n] = h;
    match3["away_set" + n] = a;
  }
  const verified = completeSets(match3);
  return verified.length === length ? verified : void 0;
}
function names(value) {
  const unique2 = /* @__PURE__ */ new Set();
  for (const item of (Array.isArray(value) ? value : [value]).slice(0, 12)) {
    const name2 = text2(item?.name ?? item, 80);
    if (name2) unique2.add(name2);
  }
  return [...unique2].slice(0, 6);
}
function detailGender(game, m) {
  if (m.gender || m.stale || m.raw.gender_evidence || m.raw.sportId !== 8 || !positive(game.seasonNum) || game.seasonNum !== m.raw.seasonNum) return;
  const h = game.homeCompetitor, a = game.awayCompetitor, code = h.gender;
  if (h.sportId !== 8 || a.sportId !== 8 || code !== 1 && code !== 2 || a.gender !== code) return;
  for (const value of [m.raw["homeCompetitor.gender"], m.raw["awayCompetitor.gender"]]) {
    if (value != null && value !== 0 && value !== code) return;
  }
  return {
    gender: code === 1 ? "M" : "F",
    evidence: {
      source: "365Scores",
      basis: "game_detail",
      competitionId: game.competitionId,
      seasonNum: game.seasonNum,
      homeId: h.id,
      awayId: a.id,
      genderCode: code,
      homeGame: String(game.id),
      awayGame: String(game.id)
    }
  };
}
function metadata2(game, doc, m) {
  const fields2 = {}, raw = {};
  const gender = detailGender(game, m);
  if (gender) {
    fields2.gender = gender.gender;
    raw.gender_evidence = gender.evidence;
  }
  const competitions2 = array(doc.competitions).filter((c) => c?.id === game.competitionId && c.sportId === 8);
  const seasons = competitions2.length === 1 && positive(game.seasonNum) ? array(competitions2[0]?.seasons).filter((s) => s?.num === game.seasonNum && (s.competitionId == null || s.competitionId === game.competitionId)) : [];
  const season2 = seasons.length === 1 ? seasons[0] : null;
  const stage = positive(game.stageNum) ? array(season2?.stages).find((s) => s?.num === game.stageNum) : null;
  const seasonName = [text2(game.seasonName, 64), text2(season2?.name, 64)].find((name2) => name2 && !/^default$/i.test(name2));
  const roundName = text2(game.roundName, 40);
  const round = [
    text2(game.stageName, 80) || text2(stage?.name, 80),
    text2(game.groupName, 64),
    positive(game.roundNum) ? [roundName, game.roundNum].filter(Boolean).join(" ") : /^round$/i.test(roundName) ? "" : roundName
  ].filter(Boolean).join(" · ");
  const venue = text2(game.venue?.name, 180);
  if (seasonName && !m.season) fields2.season = seasonName;
  if (round && !m.round) fields2.round = round;
  if (venue && !m.venue) fields2.venue = venue;
  const { capacity, attendance } = game.venue || {};
  if (positive(capacity) && capacity <= 1e6) raw.venue_capacity = capacity;
  if (m.status === "finished" && Number.isSafeInteger(attendance) && attendance >= 0 && attendance <= 1e6) {
    raw.attendance = attendance;
  }
  const officials = names(game.referees ?? game.referee);
  if (officials.length) raw.referees = officials.join(", ");
  const channels = names(game.tvNetworks ?? game.broadcasts);
  if (channels.length) raw.broadcasts = channels.map((name2) => ({ name: name2, url: null, logo: null }));
  for (const key2 of ["hasLineups", "hasStats", "hasPointByPoint"]) {
    if (typeof game[key2] === "boolean" && m.raw[key2] == null) raw[key2] = game[key2];
  }
  const members = array(game.members);
  if (members.length && members.length <= 100) {
    for (const side of ["home", "away"]) {
      const team2 = game[side + "Competitor"].id;
      const players = new Set(members.filter((p) => p?.competitorId === team2 && positive(p.athleteId)).map((p) => p.athleteId));
      if (players.size) raw[side + "_roster_count"] = players.size;
    }
  }
  const detail2 = { fields: fields2, raw };
  if (m.status === "finished") {
    const sets = validatedSets(game, m);
    if (sets) detail2.sets = sets;
  }
  return detail2;
}
async function fetchWorldDetail(get, m) {
  if (m?.source !== "world" || !["scheduled", "finished"].includes(m.status) || !["string", "number"].includes(typeof m.id) || !/^[1-9]\d*$/.test(String(m.id)) || !positive(Number(m.id))) return null;
  const c = m.raw?.competitionId, home = m.raw?.["homeCompetitor.id"], away = m.raw?.["awayCompetitor.id"];
  if (![c, home, away].every(positive) || home === away || m.raw.sportId != null && m.raw.sportId !== 8) return null;
  const when = instant(m.start);
  if (!Number.isFinite(when) || m.raw.startTime != null && instant(m.raw.startTime) !== when) return null;
  const bangkok3 = new Date(when + 7 * 36e5).toISOString();
  if (m.date !== bangkok3.slice(0, 10) || m.time != null && m.time !== bangkok3.slice(11, 16)) return null;
  const url2 = "https://webws.365scores.com/web/game/?gameId=" + m.id + "&langId=1&timezoneName=Asia%2FBangkok";
  const doc = JSON.parse(await get(url2));
  const game = doc?.game;
  if (game?.sportId !== 8 || game.id !== Number(m.id) || game.competitionId !== c || game.homeCompetitor?.id !== home || game.awayCompetitor?.id !== away || instant(game.startTime) !== when || /postpon|cancel|abandon|delay/i.test(game.statusText)) return null;
  if (game.seasonNum != null && m.raw.seasonNum != null && game.seasonNum !== m.raw.seasonNum) return null;
  if (m.status === "finished") {
    const h = m.home_score, a = m.away_score;
    if (game.statusGroup !== 4 || game.homeCompetitor.score !== h || game.awayCompetitor.score !== a || ![h, a].every((v) => Number.isInteger(v) && v >= 0 && v <= 3) || h === a || Math.max(h, a) < 2) return null;
  } else if (game.statusGroup !== 2) return null;
  return metadata2(game, doc, m);
}

// worker/national.ts
import { load as load2 } from "./slim.mjs";
var endpoint = "https://www.fivb.org/Vis2009/XmlRequest.asmx?Request=";
var matchFields = [
  "No NoTournament NoInTournament NoPool NoPoolRound DateLocal TimeLocal DateTimeLocal DateTimeUtc",
  "BeginDateTimeUtc EndDateTimeUtc City CountryCode CountryName Hall Format ScheduleInfo",
  "Status StatusText MatchPointsA MatchPointsB MatchResultText SetsResultsText NbSets ResultType ResultTypeText",
  "NoTeamA TeamACode TeamAName TeamAText TeamACalculatedCode TeamACalculatedName TeamAShirtColor TeamALiberoUniformColor",
  "NoTeamB TeamBCode TeamBName TeamBText TeamBCalculatedCode TeamBCalculatedName TeamBShirtColor TeamBLiberoUniformColor",
  ...Array.from({ length: 7 }, (_, index) => ["PointsTeamASet", "PointsTeamBSet", "DurationSet"].map((field2) => field2 + (index + 1)).join(" ")),
  "NoReferee1 NoReferee2 NoRefereeChallenge NoRefereeDelegate Referee1Name Referee2Name Referee1FederationCode Referee2FederationCode",
  "DurationTotal FullDuration NbSpectators NoDocumentP2 NoDocumentScoresheet WinnerRank LoserRank",
  "IsFreeEntrance BuyTicketsUrl HasLiveData LiveScoreFromScoresheet LiveStreamUri DeletedDT Version"
].join(" ");
var tournamentFields = "No Code Name ShortName Gender Type TeamType Season Status OrganizerType OrganizerCode CountryCode City StartDate EndDate WebSite";
function dateShift(date, offset) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw Error("Invalid VIS calendar day");
  return new Date(Date.parse(date) + offset * 864e5).toISOString().slice(0, 10);
}
function matchUrl(number2) {
  const fields2 = "No DateTimeLocal DateTimeUtc TeamACalculatedName TeamBCalculatedName StatusText MatchResultText SetsResultsText City Hall";
  return endpoint + encodeURIComponent('<Request Type="GetVolleyMatch" No="' + number2 + '" Fields="' + fields2 + '"/>');
}
var nassauZone = "America/Nassau";
function confirmedLocal(m) {
  if (m.ScheduleInfo !== "4" || m.CountryCode !== "BS" || m.City !== "Nassau" || !/^\d{4}-\d\d-\d\d$/.test(m.DateLocal) || !/^(?!00:00:00)(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(m.TimeLocal) || m.DateTimeLocal !== m.DateLocal + "T" + m.TimeLocal) return null;
  const local3 = Date.parse(m.DateTimeLocal + "Z");
  if (!Number.isFinite(local3) || new Date(local3).toISOString().slice(0, 19) !== m.DateTimeLocal) return null;
  const zone = new Intl.DateTimeFormat("en", { timeZone: nassauZone, timeZoneName: "longOffset" });
  const valid3 = ["-04:00", "-05:00"].filter((offset) => zone.formatToParts(Date.parse(m.DateTimeLocal + offset)).some((part) => part.type === "timeZoneName" && part.value === "GMT" + offset));
  return valid3.length === 1 ? m.DateTimeLocal + valid3[0] : null;
}
function scheduledTime(m) {
  if (!m.DateTimeUtc && m.BeginDateTimeUtc && /Z$/i.test(m.BeginDateTimeUtc) && Number.isFinite(Date.parse(m.BeginDateTimeUtc))) return new Date(m.BeginDateTimeUtc).toISOString();
  if (!m.DateTimeUtc) return confirmedLocal(m) || m.DateLocal || m.DateTimeLocal?.slice(0, 10) || null;
  const utc = Date.parse(m.DateTimeUtc);
  if (!Number.isFinite(utc)) throw Error("Invalid VIS match timestamp");
  if (!m.DateTimeLocal) return new Date(utc).toISOString();
  const delta = (Date.parse(m.DateTimeLocal + "Z") - utc) / 6e4;
  if (!Number.isInteger(delta) || Math.abs(delta) > 840) return new Date(utc).toISOString();
  const minutes = Math.abs(delta);
  const pad3 = (n) => String(n).padStart(2, "0");
  return m.DateTimeLocal + (delta < 0 ? "-" : "+") + pad3(Math.floor(minutes / 60)) + ":" + pad3(minutes % 60);
}
function isNational(t) {
  return ["1", "3"].includes(t.TeamType) && !["7", "8", "9", "14", "18"].includes(t.Type);
}
function isThailand(m) {
  return ["A", "B"].some((side) => {
    const key2 = "Team" + side;
    return ["", "Calculated"].some((prefix2) => /^THA$/i.test((m[key2 + prefix2 + "Code"] || "").trim()) || /^Thailand(?:$|\s+U[- ]?\d+\b)/i.test((m[key2 + prefix2 + "Name"] || "").trim()));
  });
}
function coveredElsewhere(t) {
  return /^(?:[MW]JPN|[MW]ITA|MCOPIT|MPOL|[MW]KOR)\d{2,4}$/i.test(t.Code) || t.Gender === "0" && /\b(?:PlusLiga|Puchar Polski)\b/i.test(t.Name);
}
function state(status3, eventStatus) {
  if (eventStatus === "5") return "cancelled";
  if (status3 >= 24 && status3 <= 27) return "finished";
  if (status3 >= 5 && status3 <= 23) return "live";
  if (status3 >= 1 && status3 <= 4) return "scheduled";
  return "unknown";
}
function points(value) {
  if (value == null || value === "") return null;
  if (!/^\d+$/.test(value)) throw Error("Invalid VIS score");
  return Number(value);
}
function toRow(m, t, pool, start) {
  const international = isNational(t);
  const status3 = state(Number(m.Status), t.Status);
  const raw = {
    ...m,
    Tournament: t,
    Pool: pool,
    national_team: international,
    thai_national: international && isThailand(m),
    referees: [m.Referee1Name, m.Referee2Name].filter(Boolean).join(", ") || null,
    ticket_url: m.BuyTicketsUrl || null,
    broadcasts: m.LiveStreamUri ? [{ name: "Live", url: m.LiveStreamUri, logo: null }] : []
  };
  if (!m.DateTimeUtc && start.length > 10) {
    raw.time_source = start.endsWith("Z") ? "BeginDateTimeUtc" : "DateTimeLocal · " + nassauZone;
  }
  if (start.length === 10) raw.time_note = "Time or UTC offset not published (venue local date)";
  const row = {
    id: m.No,
    url: matchUrl(m.No),
    start,
    country: m.CountryName || t.CountryCode || "International",
    league: t.Name,
    season: t.Season || null,
    gender: t.Gender === "1" ? "F" : "M",
    round: [pool.RoundName || pool.RoundCode, pool.Name || pool.Code].filter(Boolean).join(" · ") || null,
    venue: m.Hall || null,
    home_logo: null,
    away_logo: null,
    status: status3,
    raw
  };
  for (const [side, code] of [["home", "A"], ["away", "B"]]) {
    const key2 = "Team" + code;
    row[side] = m[key2 + "Name"] || m[key2 + "CalculatedName"] || m[key2 + "CalculatedCode"] || m[key2 + "Code"] || m[key2 + "Text"] || "TBD";
    const played2 = status3 === "finished" || status3 === "live";
    row[side + "_score"] = played2 ? points(m["MatchPoints" + code]) : null;
    for (let n = 1; n <= 5; n++) {
      row[side + "_set" + n] = played2 ? points(m["Points" + key2 + "Set" + n]) : null;
    }
  }
  if (status3 === "finished" && /^\(\d+-\d+(?:,\s*\d+-\d+){2,4}\)$/.test(m.SetsResultsText || "")) {
    const sets = m.SetsResultsText.slice(1, -1).split(",").map((set) => set.split("-").map(Number));
    const wins = (m.MatchResultText || "").match(/^([0-3])-([0-3])$/);
    const home = sets.filter(([a, b]) => a > b).length;
    const away = sets.length - home;
    const fits = (key2, n) => row[key2] == null || row[key2] === n;
    if (wins && Math.max(home, away) === 3 && home === Number(wins[1]) && away === Number(wins[2]) && fits("home_score", home) && fits("away_score", away) && sets.every(([a, b], i) => a !== b && fits("home_set" + (i + 1), a) && fits("away_set" + (i + 1), b))) {
      row.home_score ??= home;
      row.away_score ??= away;
      sets.forEach(([a, b], i) => {
        row["home_set" + (i + 1)] ??= a;
        row["away_set" + (i + 1)] ??= b;
      });
    }
  }
  return row;
}
async function visMatches(get, first, last, italy) {
  const filter = '<Filter FirstDate="' + dateShift(first, -1) + '" LastDate="' + dateShift(last, 1) + '"/>';
  const request = '<Request Type="GetVolleyMatchList" Fields="' + matchFields + '">' + filter + '<Relation Name="Tournament" Fields="' + tournamentFields + '"/><Relation Name="Pool" Fields="No Code Name Location RoundCode RoundName"/></Request>';
  const xml = await get(endpoint + encodeURIComponent(request));
  const $ = load2(xml, { xml: true });
  const list2 = $("VolleyballMatches");
  const records = list2.children("VolleyballMatch");
  if (list2.length !== 1 || Number(list2.attr("NbItems")) !== records.length) {
    throw Error("Invalid or incomplete VIS match list");
  }
  const rows = [];
  for (const el of records.toArray()) {
    const m = el.attribs;
    const t = $(el).children("Tournament").attr();
    if (!t?.Name || !/^\d+$/.test(m.No) || !m.Status) throw Error("Missing VIS match or competition metadata");
    if (m.DeletedDT || t.Type === "6" || !["0", "1"].includes(t.Gender)) continue;
    if (italy) {
      if (!/^MITA\d{4}$/.test(t.Code) || t.Gender !== "0" || t.CountryCode !== "IT" || t.TeamType !== "2" || t.Type !== "18" || !t.No || m.NoTournament !== t.No || t.Code !== "MITA" + t.Season || $(el).children("Pool").attr("Code") !== "RR") continue;
    } else if (coveredElsewhere(t)) continue;
    const stamp3 = scheduledTime(m);
    if (!stamp3) continue;
    const date = stamp3.length === 10 ? stamp3 : new Date(Date.parse(stamp3) + 7 * 36e5).toISOString().slice(0, 10);
    if (date < first || date > last) continue;
    rows.push(toRow(m, t, $(el).children("Pool").attr() || {}, stamp3));
  }
  return rows;
}
var italianVis = (get, first, last) => visMatches(get, first, last, true);
var fivb = (get, first, last) => visMatches(get, first, last, false);
var national = { fivb };

// worker/superlega.ts
var clubs = /* @__PURE__ */ new Map([
  ["Allianz Milano", 16147],
  ["Vero Volley Monza", 16126],
  ["Sir Susa Scai Perugia", 16114],
  ["Pallavolo Padova", 16142],
  ["Cisterna Volley", 16108],
  ["Cucine Lube Civitanova", 16106],
  ["Acqua Sant'Anna Cuneo", 16107],
  ["Tinet Prata di Pordenone", 54844],
  ["Itas Trentino", 22963],
  ["Rana Verona", 16105],
  ["Valsa Group Modena", 16111],
  ["Gas Sales Bluenergy Piacenza", 16115]
]);
var pair = (row) => clubs.get(row.home) + "/" + clubs.get(row.away);
var worldPair = (row) => row.raw["homeCompetitor.id"] + "/" + row.raw["awayCompetitor.id"];
var known = (r) => r.gender === "M" && r.country === "Italy" && /SuperLega/i.test(r.league) && clubs.has(r.home) && clubs.has(r.away) && r.home !== r.away;
var season = (r) => /^(\d{4})\/\d{4}$/.exec(r.season)?.[1];
var concurrent = (a, b) => a.date === b.date && Number.isFinite(Date.parse(a.start)) && Date.parse(a.start) === Date.parse(b.start);
var validScore = (r) => [r.home_score, r.away_score].every((n) => Number.isInteger(n) && n >= 0 && n <= 3);
async function officialSuperLega(get, first, last, previous) {
  const rows = await italianVis(get, first, last, []);
  if (!rows.length) throw Error("No published SuperLega VIS fixtures");
  const checked = (/* @__PURE__ */ new Date()).toISOString();
  const identity2 = (r) => JSON.stringify([r.season, r.home, r.away, Date.parse(r.start)]);
  const prior = /* @__PURE__ */ new Map();
  for (const old of previous) {
    if (old.gender !== "M" || old.country !== "Italy" || !/SuperLega/i.test(old.league) || !old.raw || !/^\d+$/.test(old.id) || old.start?.length <= 10) continue;
    const key2 = identity2(old);
    prior.set(key2, [...prior.get(key2) || [], old]);
  }
  const seen = /* @__PURE__ */ new Set();
  return rows.map((vis) => {
    const m = vis.raw;
    const year = m.Tournament.Name.match(/\b(20\d\d\/20\d\d)\b/)?.[1];
    if (!year || year.slice(0, 4) !== m.Tournament.Season || !m.TeamAName || !m.TeamBName || m.TeamAName === m.TeamBName || !m.DateTimeUtc || !Number.isFinite(Date.parse(vis.start)))
      throw Error("Incomplete SuperLega VIS identity");
    const row = { ...vis, id: "vis-" + vis.id, season: year, country: "Italy", league: "Regular Season SuperLega" };
    const key2 = identity2(row);
    if (seen.has(key2)) throw Error("Ambiguous SuperLega VIS fixture");
    seen.add(key2);
    const candidates = prior.get(key2);
    const old = candidates?.length === 1 ? candidates[0] : null;
    if (old) {
      if (old.status === "finished" && (row.status !== "finished" || old.home_score !== row.home_score || old.away_score !== row.away_score))
        throw Error("Conflicting SuperLega VIS result");
      if (old.status === "live" && row.status === "scheduled") throw Error("Regressing SuperLega VIS status");
      row.id = old.id;
      row.url = old.url;
      row.round = old.round || row.round;
      row.home_logo = old.home_logo || null;
      row.away_logo = old.away_logo || null;
      row.venue ||= old.venue;
    }
    const raw = {
      ...old?.raw,
      ...m,
      calendar_backup: "FIVB VIS",
      backup_id: vis.id,
      backup_url: vis.url,
      backup_checked_at: checked,
      official_fetched_at: old?.raw.official_fetched_at || old?.fetched_at || null
    };
    if (!m.broadcasts.length && old?.raw.broadcasts?.length) raw.broadcasts = old.raw.broadcasts;
    if (!m.referees && old?.raw.referees) raw.referees = old.raw.referees;
    delete raw.time_conflict;
    row.raw = raw;
    return row;
  });
}
function recover(old, game) {
  if (game.stale || !game.fetched_at || !game.id || game.gender !== "M" || game.raw.sportId !== 8 || game.raw.competitionId !== 5723 || !concurrent(old, game) || worldPair(game) !== pair(old)) return;
  if (season(old) && season(game) && season(old) !== season(game)) return;
  if (!["scheduled", "live", "finished"].includes(game.status) || !["scheduled", "live", "finished", "unknown"].includes(old.status)) return;
  if (old.status === "finished" && (game.status !== "finished" || old.home_score !== game.home_score || old.away_score !== game.away_score)) return;
  if (old.status === "live" && (game.status === "scheduled" || game.home_score < old.home_score || game.away_score < old.away_score)) return;
  if (game.status === "finished" && (!validScore(game) || Math.max(game.home_score, game.away_score) !== 3 || game.home_score === game.away_score)) return;
  if (game.status === "live" && (!validScore(game) || Math.max(game.home_score, game.away_score) >= 3)) return;
  const row = {
    ...old,
    stale: false,
    fetched_at: game.fetched_at,
    status: game.status,
    raw: {
      ...old.raw,
      official_fetched_at: old.raw.official_fetched_at || old.fetched_at,
      calendar_backup: "365Scores",
      backup_id: String(game.id),
      backup_url: game.url,
      backup_checked_at: game.fetched_at
    }
  };
  if (game.status !== "scheduled") {
    row.home_score = game.home_score;
    row.away_score = game.away_score;
    const sets = game.status === "finished" ? validatedSets(game.raw, game) : void 0;
    for (let i = 1; i <= 5; i++) {
      if (sets && old.status === "finished" && sets[i - 1] && (old["home_set" + i] != null && old["home_set" + i] !== sets[i - 1][0] || old["away_set" + i] != null && old["away_set" + i] !== sets[i - 1][1])) return;
      if (sets || old.status !== "finished") {
        row["home_set" + i] = sets?.[i - 1]?.[0] ?? null;
        row["away_set" + i] = sets?.[i - 1]?.[1] ?? null;
      }
    }
  }
  return row;
}
function recoverSuperLega(league3, scores2) {
  const hide = /* @__PURE__ */ new Set();
  const candidates = scores2.rows.filter((g) => g.raw.competitionId === 5723);
  const fresh = !scores2.source.error;
  let matched = 0;
  league3.rows = league3.rows.map((old) => {
    if (!old.stale || !known(old)) return old;
    const nearby = candidates.filter((g) => worldPair(g) === pair(old) && (g.date === old.date || Math.abs(Date.parse(g.start) - Date.parse(old.start)) <= 36 * 36e5));
    for (const game2 of nearby) hide.add(game2);
    if (!fresh || nearby.length !== 1 || league3.rows.filter((r) => pair(r) === pair(old) && concurrent(old, r)).length !== 1) return old;
    const game = nearby[0];
    if (old.raw.time_conflict) {
      old = { ...old, raw: { ...old.raw } };
      delete old.raw.time_conflict;
    }
    if (!game.stale && game.gender === "M" && game.raw.sportId === 8 && game.fetched_at && game.time && old.time && game.status === "scheduled" && old.status === "scheduled" && (!season(game) || !season(old) || season(game) === season(old)) && !concurrent(old, game) && Number.isFinite(Date.parse(game.start))) {
      return { ...old, raw: { ...old.raw, time_conflict: {
        primary: old.start,
        alternate: game.start,
        checked: game.fetched_at,
        url: game.url,
        provider: "365Scores"
      } } };
    }
    const row = recover(old, game);
    if (!row) return old;
    matched++;
    return row;
  });
  const ids = new Set(clubs.values());
  for (const game of candidates) {
    const sameDay = league3.rows.filter((r) => r.date === game.date);
    if (sameDay.length && (!ids.has(game.raw["homeCompetitor.id"]) || !ids.has(game.raw["awayCompetitor.id"]) || sameDay.some((r) => !known(r) || [clubs.get(r.home), clubs.get(r.away)].some((id2) => id2 === game.raw["homeCompetitor.id"] || id2 === game.raw["awayCompetitor.id"])))) hide.add(game);
  }
  league3.source.backupCount = matched;
  league3.source.staleCount = league3.rows.filter((m) => m.stale).length;
  return hide;
}

// worker/europe.ts
var womenURL = "https://www.legavolleyfemminile.it/calendario/";
var resultsURL = "https://www.legavolleyfemminile.it/risultati/";
var menURL = "https://www.legavolley.it/calendario/";
var plusURL = "https://www.plusliga.pl/games.html";
var host = "https://www.tauronliga.pl";
var cupURL = host + "/ppcup/nocookies/1.html";
var sides3 = ["home", "away"];
var pad2 = (n) => String(n).padStart(2, "0");
var bangkok2 = (ms) => new Date(ms + 7 * 36e5).toISOString().slice(0, 10);
function check(ok, message) {
  if (!ok) throw new Error(message);
}
function text3(node) {
  return node.text().replace(/\s+/g, " ").trim();
}
function clean2(value) {
  return value && value !== "-" && value !== "—" ? value : null;
}
function num(value) {
  return /^\d+$/.test(value) ? Number(value) : null;
}
function attr(node, name2) {
  const value = node.attr(name2);
  check(value, "Missing calendar attribute " + name2);
  return value;
}
function image(node, base3) {
  const path = node.find("img[src]").first().attr("src");
  return path && !path.includes("empty_logo_") ? new URL(path, base3).href : null;
}
function dayISO(day3, month, year) {
  const iso = year + "-" + pad2(month) + "-" + pad2(day3);
  check(new Date(iso).toISOString().slice(0, 10) === iso, "Invalid calendar day");
  return iso;
}
var zones = {
  Italy: new Intl.DateTimeFormat("en", { timeZone: "Europe/Rome", timeZoneName: "longOffset" }),
  Poland: new Intl.DateTimeFormat("en", { timeZone: "Europe/Warsaw", timeZoneName: "longOffset" })
};
function match(id2, day3, clock, year, country, gender) {
  check(/^\d+$/.test(id2) && Number.isInteger(year), "Invalid calendar match or season");
  const row = {
    id: id2,
    country,
    gender,
    start: day3,
    season: year + "/" + (year + 1),
    raw: { broadcasts: [] },
    status: "scheduled",
    venue: null,
    home_score: null,
    away_score: null
  };
  if (/^\d{1,2}:\d\d$/.test(clock)) {
    const local3 = day3 + "T" + clock.padStart(5, "0") + ":00";
    const parts = zones[country].formatToParts(/* @__PURE__ */ new Date(local3 + "+01:00"));
    const offset = parts.find((p) => p.type === "timeZoneName")?.value.slice(3);
    check(offset && /^\+0[12]:00$/.test(offset), "Invalid European offset");
    row.start = local3 + offset;
  } else row.raw.time_note = clock || (country === "Italy" ? "Time not provided" : "ยังไม่ระบุเวลาแข่งขัน");
  for (const side of sides3) for (let i = 1; i <= 5; i++) row[side + "_set" + i] = null;
  return row;
}
function inRange(row, first, last) {
  const day3 = row.start.length === 10 ? row.start : bangkok2(Date.parse(row.start));
  return first <= day3 && day3 <= last;
}
function italianTeams(row, teams, base3) {
  check(teams.length === 2, "Expected two Italian teams");
  sides3.forEach((side, i) => {
    const team2 = teams.eq(i);
    const link4 = team2.find("a");
    check(link4.length === 1 && text3(link4), "Italian team missing");
    row[side] = text3(link4);
    row[side + "_logo"] = image(team2, base3);
    row.raw[side + "_url"] = new URL(attr(link4, "href"), base3).href;
  });
}
function italianTV(node) {
  const links = node.find("a[href]");
  return Array.from({ length: links.length }, (_, i) => {
    const a = links.eq(i);
    const logo2 = a.children("img").attr("src") ?? null;
    const name2 = a.attr("title") || clean2(text3(a)) || logo2?.split("/").pop()?.split(".")[0] || null;
    return { name: name2, logo: logo2, url: attr(a, "href") };
  });
}
async function details(get, rows, country, previous) {
  const prior = new Map(previous.map((row) => [String(row.id), row]));
  const now2 = Date.now();
  const list2 = rows.filter((row) => {
    const old = prior.get(row.id);
    const near = country === "Poland" || row.status === "finished" || row.start.slice(0, 10) <= bangkok2(now2 + 2 * 864e5);
    if (!old || !old.raw || !["url", "home", "away", "season"].every((k) => old[k] === row[k])) return near;
    if (old.start !== row.start) {
      const age2 = now2 - Date.parse(old.raw.detail_checked_at);
      if (row.league !== "PlusLiga" || row.start.length !== 10 || !old.start?.startsWith(row.start + "T") || old.raw.time_source !== host + "/games/action/show/id/" + row.id + "/nocookies/1.html" || old.status !== row.status || !(age2 >= 0 && age2 < 6 * 36e5)) return near;
      row.start = old.start;
      row.raw.time_source = old.raw.time_source;
      delete row.raw.time_note;
    }
    row.venue ||= old.venue;
    for (const k of ["referees", "ticket_url", "city", "match_number", "spectators", "detail_url", "detail_checked_at"]) {
      if (old.raw[k] != null) row.raw[k] ??= old.raw[k];
    }
    if (row.status === "live" || row.status !== old.status) return near;
    const age = now2 - Date.parse(old.raw.detail_checked_at);
    if (row.status === "finished") {
      if (old.home_score !== row.home_score || old.away_score !== row.away_score) return near;
      const pairs2 = Array.from({ length: row.home_score + row.away_score }, (_, j) => [old["home_set" + (j + 1)], old["away_set" + (j + 1)]]);
      if (pairs2.every((pair2) => pair2.every(Number.isInteger))) applyFinal(row, pairs2, [row.home_score, row.away_score]);
      if (row.venue && row.raw.referees && row.home_set1 != null) return false;
    }
    const pendingClock = row.league === "PlusLiga" && row.start.length === 10 && row.status === "scheduled" && row.start <= bangkok2(now2 + 864e5);
    const ttl = (pendingClock ? 1 : row.status === "finished" || Date.parse(row.start) > now2 + 864e5 ? 24 : 6) * 36e5;
    return near && !(age >= 0 && age < ttl);
  }).sort((a, b) => a.start.localeCompare(b.start)).slice(0, 30);
  for (let i = 0; i < list2.length; i += 3) {
    await Promise.all(list2.slice(i, i + 3).map(async (row) => {
      try {
        row.raw.detail_checked_at = new Date(now2).toISOString();
        if (country === "Italy") {
          if (row.url !== "https://www.legavolleyfemminile.it/match-center/" + row.id + "/") return;
          const html2 = await get(row.url);
          const $2 = load3(html2);
          const board = $2(".tabellone-alto-match-center").first();
          if (text3(board.find(".casa .nome-squadra")) !== row.home || text3(board.find(".fuori .nome-squadra")) !== row.away) return;
          const officials = text3(board.find(".riga-arbitri")).split("|").map((v) => v.trim().match(/^ARBITRO [12]:\s*(.+)$/i)?.[1]?.trim()).filter((v) => v && clean2(v));
          if (officials.length) row.raw.referees = officials.join(" | ");
          const tickets = board.find("a.link-bigl-mc").attr("href");
          if (tickets?.startsWith("https://")) row.raw.ticket_url = tickets;
          const score3 = board.find(".info-sq .punto-b");
          const wins = score3.children("span").toArray().map((el) => num(text3($2(el))));
          if (wins.length !== 2 || !wins.includes(3)) return;
          const pairs2 = Array.from(
            text3(score3.clone().children("span").remove().end()).matchAll(/(\d+)\s*[-–:]\s*(\d+)/g),
            (m) => [Number(m[1]), Number(m[2])]
          );
          applyFinal(row, pairs2, wins);
          return;
        }
        const cup2 = row.url.startsWith(host + "/ppcup/gid/" + row.id + "/");
        if (!cup2 && !row.url.startsWith(host + "/games/action/show/id/" + row.id + ".") && !row.url.startsWith(host + "/games/action/show/id/" + row.id + "/")) return;
        const url2 = cup2 ? row.url : host + "/games/action/show/id/" + row.id + "/nocookies/1.html";
        const html = await get(url2);
        const main2 = html.match(/<main\b[^>]*>[\s\S]*?<\/main>/i)?.[0];
        if (!main2) return;
        const $ = load3(main2);
        if (!$(cup2 ? '[data-game-source="e"][data-game-id="' + row.id + '"]' : 'h2.subtitle[data-game-id="' + row.id + '"]').length) return;
        if (!cup2 && row.start.length === 10) {
          const heading = $('h2.subtitle[data-game-source="g"][data-game-id="' + row.id + '"]');
          const teams = heading.contents().filter((_, node) => node.type === "text").toArray().map((node) => text3($(node))).filter(Boolean);
          const cell = $(".game-result-date > .game-date");
          const when = text3(cell);
          if (heading.length === 1 && teams.length === 2 && teams[0] === row.home && teams[1] === row.away && cell.length === 1 && !cell.find("[title],.tooltip-icon").length && /^\d\d\.\d\d\.\d{4}, (?!00:00)(?:[01]\d|2[0-3]):[0-5]\d$/.test(when)) {
            const exact = polishMatch(when, row.id, row.league);
            if (exact.start.startsWith(row.start + "T")) {
              row.start = exact.start;
              row.raw.time_source = url2;
              delete row.raw.time_note;
            }
          }
        }
        const fields2 = /* @__PURE__ */ new Map();
        $(cup2 ? ".specs .row > .text-right" : "tr > th").each((_, el) => {
          const label3 = text3($(el)).toLowerCase();
          const value = clean2(text3($(el).next()));
          if (label3.endsWith(":") && value) fields2.set(label3, value);
        });
        row.venue = fields2.get(cup2 ? "hala:" : "nazwa:") || row.venue;
        const refs = ["sędzia pierwszy:", "sędzia drugi:"].map((key2) => fields2.get(key2)).filter(Boolean);
        if (refs.length) row.raw.referees = refs.join(" | ");
        if (!cup2 && fields2.has("miasto:")) row.raw.city = fields2.get("miasto:");
        if (fields2.has("numer meczu:")) row.raw.match_number = fields2.get("numer meczu:");
        if (fields2.has("liczba widzów:")) row.raw.spectators = num(fields2.get("liczba widzów:"));
        row.raw.detail_url = url2;
        for (const table of $("table").toArray()) {
          const tr = $(table).find("tr");
          if (text3(tr.eq(0)).replace(/\s/g, "") !== "SetCzasPunktyWynik") continue;
          const pairs2 = [];
          for (const el of tr.slice(1).toArray()) {
            const cells = $(el).children();
            if (num(text3(cells.first())) !== pairs2.length + 1) break;
            const pair2 = text3(cells.eq(2)).match(/^(\d+)\s*:\s*(\d+)$/);
            if (!pair2) break;
            pairs2.push([Number(pair2[1]), Number(pair2[2])]);
          }
          applyFinal(row, pairs2, [row.home_score, row.away_score]);
        }
      } catch {
        row.raw.detail_unavailable = true;
      }
    }));
  }
}
function applyFinal(row, pairs2, wins) {
  if (!wins.includes(3) || pairs2.length < 3 || pairs2.length > 5) return;
  if (!pairs2.every(([a, b], i) => Math.max(a, b) >= (i === 4 ? 15 : 25) && Math.abs(a - b) >= 2)) return;
  const home = pairs2.filter(([a, b]) => a > b).length;
  if (wins[0] !== home || wins[1] !== pairs2.length - home) return;
  if (row.status === "finished" && (row.home_score !== wins[0] || row.away_score !== wins[1])) return;
  if (pairs2.some((pair2, i) => sides3.some((side, j) => {
    const value = row[side + "_set" + (i + 1)];
    return value != null && value !== pair2[j];
  }))) return;
  row.home_score = wins[0];
  row.away_score = wins[1];
  row.status = "finished";
  pairs2.forEach(([a, b], index) => {
    row["home_set" + (index + 1)] = a;
    row["away_set" + (index + 1)] = b;
  });
}
var women = async (get, first, last, previous = []) => {
  const page2 = load3(await get(womenURL));
  const href = attr(page2('ul[aria-labelledby="filtroSerie"] a.active'), "href");
  const season2 = /[?&]stagione=(\d{4})\b/.exec(href);
  check(season2, "LVF season missing");
  const year = Number(season2[1]);
  const rows = /* @__PURE__ */ new Map();
  function parse($, results, archiveUrl) {
    const tables = $("table.risultati");
    check(tables.length || $("#filtroGiornata").length, "LVF calendar or results missing");
    tables.each((_, el) => {
      const card = $(el);
      const cells = card.find("thead > tr > th");
      check(cells.length === 7, "LVF columns changed");
      const [d, m, y] = text3(cells.eq(1)).split("/").map(Number);
      const day3 = dayISO(d, m, y);
      const url2 = new URL(attr(cells.eq(6).find('a[href*="/match-center/"]'), "href"), womenURL).href;
      const id2 = /\/match-center\/(\d+)\/?$/.exec(url2)?.[1];
      check(id2, "LVF match ID missing");
      const row = match(id2, day3, text3(cells.eq(2)), year, "Italy", "F");
      if (!inRange(row, first, last)) return;
      row.url = url2;
      row.raw.match_number = clean2(text3(cells.eq(0)));
      row.raw.broadcasts = italianTV(cells.eq(5));
      italianTeams(row, card.find("tbody > tr > td"), womenURL);
      if (results) {
        row.league = text3($("#filtroCompetizione"));
        if (archiveUrl) {
          const title3 = card.closest(".table-responsive").prevAll("h3.text-primary").first().clone();
          title3.find(".club-riposo").remove();
          row.round = text3(title3);
          row.raw.results_url = archiveUrl;
        } else row.round = text3($("#filtroGiornata")).replace(/ - [^-]+$/, "");
        const scores2 = card.find("tbody > tr > th");
        check(scores2.length === 2, "LVF results columns changed");
        const home = num(text3(scores2.eq(0))), away = num(text3(scores2.eq(1)));
        if (home !== null && away !== null) {
          row.home_score = home;
          row.away_score = away;
        }
        row.status = [row.home_score, row.away_score].includes(3) ? "finished" : "unknown";
        if (archiveUrl && (row.status !== "finished" || home == null || away == null || home === away || Math.min(home, away) < 0 || Math.max(home, away) !== 3)) return;
        row.venue = clean2(text3(cells.eq(3)));
        row.raw.note = clean2(text3(cells.eq(4)));
      } else {
        const competition = cells.eq(3);
        check(competition.children("br").length === 1, "LVF competition missing");
        row.league = text3(competition.contents().first());
        row.round = text3(competition).slice(row.league.length).trim();
        row.venue = clean2(text3(cells.eq(4)));
      }
      check(row.league && row.round, "LVF competition or round missing");
      const previousRow = rows.get(id2);
      if (previousRow && previousRow.status === "finished" && row.status !== "finished") return;
      if (previousRow && previousRow.status === "finished" && (previousRow.home !== row.home || previousRow.away !== row.away || previousRow.home_score !== row.home_score || previousRow.away_score !== row.away_score)) throw Error("LVF conflicting result");
      rows.set(id2, row);
    });
  }
  parse(page2, false);
  if (first <= bangkok2(Date.now())) {
    for (const url2 of [resultsURL, resultsURL + "?serie=2&stagione=" + year]) {
      const current = load3(await get(url2));
      if (first >= bangkok2(Date.now())) {
        parse(current, true);
        continue;
      }
      const links = current('ul[aria-labelledby="filtroGiornata"] a[href*="giornata=tutte"]');
      check(links.length === 1, "LVF history unavailable");
      const all = new URL(attr(links.first(), "href"), resultsURL);
      const division3 = url2 === resultsURL ? "1" : "2";
      const filter = all.searchParams;
      check(all.origin + all.pathname === resultsURL && !all.username && !all.password && !all.hash && filter.get("serie") === division3 && filter.get("stagione") === String(year) && /^\d+$/.test(filter.get("campionato") || "") && filter.get("giornata") === "tutte" && [...filter.keys()].length === 4, "Unexpected LVF history URL");
      const history = load3(await get(all.href));
      check(text3(history("#filtroGiornata")).toUpperCase() === "TUTTE" && text3(history("#filtroCompetizione")) === text3(current("#filtroCompetizione")) && history("table.risultati").length >= current("table.risultati").length, "LVF incomplete season");
      parse(history, true, all.href);
    }
  }
  const matches2 = Array.from(rows.values());
  await details(get, matches2, "Italy", previous);
  return matches2;
};
async function lvfResults(get, rows) {
  const items = rows.filter((m) => m.source === "it_w" && m.status === "finished" && !m.stale && m.gender === "F" && /^\d+$/.test(m.id) && m.url === "https://www.legavolleyfemminile.it/match-center/" + m.id + "/").slice(0, 24);
  await details(get, items, "Italy", []);
  return items;
}
var months = "gen feb mar apr mag giu lug ago set ott nov dic".split(" ");
function italianDates(label3, year) {
  const dates = Array.from(label3.toLowerCase().matchAll(/(\d{1,2})\s+([a-z]{3})\b/g), (m) => {
    const month = months.indexOf(m[2]) + 1;
    return dayISO(Number(m[1]), month, month < 7 ? year + 1 : year);
  });
  check(dates.length, "SuperLega dates missing");
  return dates.sort();
}
function menRow($, card, year, league3, period, url2) {
  const foot = card.find(".match-foot");
  const stamp3 = text3(foot.children("span").first());
  const dates = italianDates(stamp3, year);
  check(dates.length === 1, "Ambiguous SuperLega match date");
  const id2 = attr(card, "data-match-id");
  const row = match(id2, dates[0], stamp3.match(/\b\d{1,2}:\d\d\b/)?.[0] || stamp3, year, "Italy", "M");
  const meta = card.find(".match-meta");
  check(meta.length && meta.children("b").length, "SuperLega match information missing");
  const info = /* @__PURE__ */ Object.create(null);
  meta.children("i").each((_, element) => {
    const [key2, ...parts] = text3($(element)).split(":");
    info[key2.trim().toLowerCase()] = clean2(parts.join(":").trim());
  });
  const { impianto, arbitri, note, ...extra2 } = info;
  Object.assign(row, {
    league: league3,
    round: period,
    venue: impianto || null,
    url: "https://www.legavolley.it/dettaglio-partita/?gara=" + id2
  });
  const links = Object.fromEntries(card.find(".match-actions a[href]").toArray().map((a) => [text3($(a)), attr($(a), "href")]));
  Object.assign(row.raw, {
    round_url: url2,
    phase: clean2(text3(meta.children("b"))),
    referees: arbitri || null,
    note: note || null,
    broadcasts: italianTV(foot),
    links,
    ...extra2
  });
  const teams = card.find("div.match-team");
  italianTeams(row, teams, menURL);
  sides3.forEach((side, i) => {
    const team2 = teams.eq(i);
    const sets = team2.children("span").slice(1);
    check(sets.length === 5 && team2.children("strong").length === 1, "SuperLega score columns changed");
    row[side + "_score"] = num(text3(team2.children("strong")));
    for (let n = 1; n <= 5; n++) row[side + "_set" + n] = num(text3(sets.eq(n - 1)));
  });
  const state2 = [card.attr("class"), stamp3, note].join(" ").toLowerCase();
  if (/rinviat|posticipat/.test(state2)) row.status = "postponed";
  else if (state2.includes("annullat")) row.status = "cancelled";
  else if ([row.home_score, row.away_score].includes(3)) row.status = "finished";
  else if (state2.includes("live") || row.home_set1 !== null) row.status = "live";
  if (!["finished", "live"].includes(row.status)) row.home_score = row.away_score = null;
  return row;
}
function roundPage(html) {
  const main2 = html.match(/<main\b[^>]*>[\s\S]*?<\/main>/i)?.[0];
  return load3(main2?.includes("calendar-list") ? main2 : html);
}
var legaMen = async (get, first, last) => {
  const page2 = roundPage(await get(menURL));
  const year = Number(attr(page2('select[data-lvsa-param="stagione"] option[selected]'), "value"));
  const league3 = text3(page2('select[data-lvsa-param="campionato"] option[selected]'));
  const buttons = page2("button[data-round]");
  check(buttons.length && /SuperLega/i.test(league3) && Number.isInteger(year), "SuperLega competition or rounds missing");
  const rows = [];
  const earliest = new Date(Date.parse(first) - 864e5).toISOString().slice(0, 10);
  for (const button of buttons.toArray()) {
    const tab = page2(button);
    const dates = italianDates(text3(tab.children("small")), year);
    if (dates[dates.length - 1] < earliest || dates[0] > last) continue;
    const source2 = attr(tab, "data-lvsa-url");
    check(source2.startsWith(menURL + "?"), "Unexpected SuperLega calendar URL");
    const $ = tab.attr("aria-current") === "true" ? page2 : roundPage(await get(source2));
    const active = $('button[data-round][aria-current="true"]');
    check(active.attr("data-round") === tab.attr("data-round"), "SuperLega round mismatch");
    const period = text3(tab.contents().first());
    const cards = $("#calendar-list > article[data-match-id]");
    check(period && cards.length, "SuperLega match list missing");
    cards.each((_, card) => {
      const row = menRow($, $(card), year, league3, period, source2);
      if (inRange(row, first, last)) rows.push(row);
    });
  }
  return rows;
};
var men = async (get, first, last, previous = []) => {
  try {
    const rows = await legaMen(get, first, last, previous);
    if (!rows.length && previous.some((m) => first <= m.date && m.date <= last))
      throw Error("Previously populated SuperLega window is empty");
    return rows;
  } catch (primaryError) {
    try {
      const rows = await officialSuperLega(get, first, last, previous);
      const message = primaryError instanceof Error ? primaryError.message : "";
      const status3 = message.match(/\bHTTP ([45]\d\d)\b/)?.[1];
      const issue = status3 ? "http_" + status3 : primaryError instanceof Error && /^(TimeoutError|AbortError)$/.test(primaryError.name) || /timed? ?out/i.test(message) ? "timeout" : /SuperLega|calendar|Italian (?:team|score)|European offset/i.test(message) ? "calendar_format" : "transport";
      for (const row of rows) row.raw.primary_issue = issue;
      return rows;
    } catch {
      throw primaryError;
    }
  }
};
function polishMatch(stamp3, id2, league3) {
  const parts = /^(\d{1,2})\.(\d{1,2})\.(\d{4})(?:, (\d{1,2}:\d\d))?$/.exec(stamp3);
  check(parts, "Missing Polish calendar date");
  const month = Number(parts[2]), year = Number(parts[3]);
  const day3 = dayISO(Number(parts[1]), month, year);
  const row = match(id2, day3, /^0?0:00$/.test(parts[4] || "") ? "" : parts[4] || "", month < 7 ? year - 1 : year, "Poland", "M");
  row.league = league3;
  return row;
}
function polishTV($, imgs, label3) {
  return imgs.toArray().map((img) => ({
    name: $(img).attr(label3) ?? null,
    url: null,
    logo: new URL(attr($(img), "src"), host).href
  }));
}
function polishTiles($, source2) {
  const tiles = /* @__PURE__ */ new Map();
  $("div[data-game-id][data-game-source=" + source2 + "]").each((_, tile) => {
    tiles.set(attr($(tile), "data-game-id"), $(tile).children("div").first());
  });
  return tiles;
}
var states = new Map(Object.entries({
  planned: "scheduled",
  live: "live",
  complete: "finished",
  postponed: "postponed",
  cancelled: "cancelled"
}));
function polishScores($, row, cells, tile) {
  check(cells.length === 2, "Polish score columns changed");
  const values = /* @__PURE__ */ new Map();
  if (tile) {
    for (const status3 of (tile.attr("class") || "").split(/\s+/)) {
      if (states.has(status3)) {
        row.status = states.get(status3);
        row.raw.status = status3;
      }
    }
    tile.find("[data-synced-games-content]").each((_, el) => {
      const value = num(text3($(el)));
      if (value !== null) values.set(attr($(el), "data-synced-games-content"), value);
    });
    const links = /* @__PURE__ */ new Map();
    tile.find("a.btn[href]").each((_, link4) => {
      const name2 = text3($(link4)), href = attr($(link4), "href");
      if (name2 && !href.startsWith("#")) {
        const absolute = /^https?:/.test(href) ? href : new URL(href, host).href;
        links.set(name2, absolute.replace(/#$/, ""));
      }
    });
    row.raw.links = Object.fromEntries(links);
    if (!row.raw.broadcasts.length) row.raw.broadcasts = polishTV($, tile.find(".gamesbox-header img[src]"), "alt");
  }
  const home = values.get("setsTeamA") ?? num(text3(cells.eq(0)));
  const away = values.get("setsTeamB") ?? num(text3(cells.eq(1)));
  if ([home, away].includes(3)) row.status = "finished";
  else if ((home || away) && row.status === "scheduled") row.status = "unknown";
  if (!["scheduled", "cancelled", "postponed"].includes(row.status)) {
    row.home_score = home;
    row.away_score = away;
  }
  for (let i = 1; i <= 5; i++) {
    const a = values.get("set" + i + "pointsTeamA"), b = values.get("set" + i + "pointsTeamB");
    if (a === 0 && b === 0) continue;
    row["home_set" + i] = a ?? null;
    row["away_set" + i] = b ?? null;
  }
}
function polishTeams(row, teams, logos) {
  check(teams.length === 2 && logos.length === 2, "Missing Polish teams");
  sides3.forEach((side, i) => {
    row[side] = text3(teams.eq(i));
    row[side + "_logo"] = image(logos.eq(i), host);
  });
}
var league = async (get, first, last, previous = []) => {
  const $ = load3(await get(plusURL));
  const tiles = polishTiles($, "g");
  const cards = $("section[data-game-id]");
  check(cards.length, "PlusLiga schedule missing");
  const rows = [];
  const preceding = new Date(Date.parse(first) - 864e5).toISOString().slice(0, 10);
  cards.each((_, el) => {
    const card = $(el);
    const box = card.find("div.game-date");
    const stamp3 = text3(box.children("span").first());
    const provisional = box.find(".tooltip-icon,span[title]").length > 0;
    const row = polishMatch(
      provisional ? stamp3.replace(/, \d{1,2}:\d\d$/, "") : stamp3,
      attr(card, "data-game-id"),
      "PlusLiga"
    );
    if (row.start !== preceding && !inRange(row, first, last)) return;
    polishTeams(row, card.find("div.game-team"), card.find("div.game-logo"));
    const period = card.closest("section[data-term]");
    row.round = attr(period, "data-term");
    row.url = new URL(attr(card.find(".game-more > a"), "href"), host).href;
    Object.assign(row.raw, {
      phase: period.attr("data-phase") ?? null,
      stage: text3(box.find(".game-stage")),
      phase_round: period.attr("data-round") ?? null,
      team_ids: card.attr("data-team") ?? null,
      broadcasts: polishTV($, card.find(".game-tv img[src]"), "title")
    });
    const note = box.find("span[title]").toArray().map((s) => $(s).attr("title")).join(" ");
    if (note) row.raw.time_note = note;
    polishScores($, row, card.find("span.game-score"), tiles.get(row.id));
    rows.push(row);
  });
  await details(get, rows, "Poland", previous);
  return rows.filter((row) => inRange(row, first, last));
};
var cup = async (get, first, last, previous = []) => {
  const home = load3(await get(cupURL));
  const path = attr(home('a:contains("Terminarz i wyniki")'), "href");
  check(/^\/ppcup\/id\/\d+\/pagesId\/\d+\.html$/.test(path), "Unexpected Polish Cup schedule path");
  const source2 = host + path.replace(/\.html$/, "/nocookies/1.html");
  const $ = load3(await get(source2));
  const tiles = polishTiles($, "e");
  const games = $("table.pp_games_list tr:has(> td)");
  check(games.length, "Polish Cup schedule missing");
  const rows = [];
  games.each((_, el) => {
    const game = $(el);
    const href = attr(game.find(".pp_games_buttons > span > a"), "href");
    const id2 = /\/gid\/(\d+)\//.exec(href)?.[1];
    check(id2, "Polish Cup match ID missing");
    const row = polishMatch(text3(game.children("td").first()), id2, "TAURON Puchar Polski Mężczyzn");
    if (!inRange(row, first, last)) return;
    row.url = new URL(href, host).href;
    row.raw.match_number = text3(game.children("td.pp_games_number"));
    row.round = "Mecz nr " + row.raw.match_number;
    row.raw.calendar_url = source2;
    polishTeams(row, game.children("td.pp_games_team"), game.children("td.pp_games_logo"));
    for (const side of sides3) {
      const seed = /^(\d+)\s*dr\.\s*FZ$/i.exec(row[side]), winner = /^W(\d+)$/i.exec(row[side]);
      if (seed) row.raw[side + "_note"] = "ทีมอันดับ " + seed[1] + " ตามเกณฑ์รอบปกติ (FZ)";
      if (winner) row.raw[side + "_note"] = "ผู้ชนะการแข่งขันหมายเลข " + winner[1];
    }
    polishScores($, row, game.find("td.pp_games_results > div"), tiles.get(row.id));
    rows.push(row);
  });
  await details(get, rows, "Poland", previous);
  return rows;
};
var europe = { it_m: men, it_w: women, pl_m: league, pl_cup: cup };

// worker/seasonLabels.ts
var positive2 = (n) => typeof n === "number" && Number.isSafeInteger(n) && n > 0;
var key = (m) => m.raw.competitionId + "/" + (m.raw.seasonNum ?? "unassigned");
var valid = (s) => typeof s === "string" && s.trim().length <= 60 && /^(?:19|20)\d\d(?:[ /–-]+(?:\d\d|(?:19|20)\d\d))?$/.test(s.trim());
var friendlyLabel = "ไม่แบ่งฤดูกาล (กระชับมิตร)";
var friendlies = /* @__PURE__ */ new Map([[7384, "Club Friendly"], [8277, "Club Friendlies Women"]]);
var friendlyCompetition = (c) => c?.sportId === 8 && friendlies.has(c.id) && c.name === friendlies.get(c.id) && c.countryId === 54 && c.currentSeasonNum === -1 && c.currentStageNum === -1 && c.hasStandings === false && c.hasBrackets === false;
function friendlyRow(m) {
  const r = m.raw, c = r.competition;
  return r.sportId === 8 && r.seasonNum == null && !r.seasonName && r.stageNum == null && !r.stageName && r.hasStandings === false && r.hasBrackets === false && friendlyCompetition(c) && c.id === r.competitionId && c.isInternational === true && r["homeCompetitor.type"] === 1 && r["awayCompetitor.type"] === 1;
}
function unseasoned(c) {
  if (!friendlyCompetition(c) || c.hasHistory !== false || !Array.isArray(c.seasons) || c.seasons.length !== 1) return false;
  const s = c.seasons[0], stage = s?.stages?.[0];
  return s?.num === -1 && [0, c.id].includes(s.competitionId) && s.useName === false && s.hasStandings === false && typeof s.name === "string" && !s.name.trim() && Array.isArray(s.stages) && s.stages.length === 1 && stage?.num === -1 && stage.name === "Default" && stage.useName === false && stage.hasStandings === false;
}
var ozs = "https://api-website.odbojka.si/api/public/competitions/";
function sloveniaCup(m) {
  const r = m.raw;
  if (m.id !== "4896477" || r.id !== 4896477 || r.competitionId !== 8455 || r.competition?.id !== 8455 || r.competition.countryId !== 46 || r.competition.sportId !== 8 || r.seasonNum != null || r.seasonName || m.gender !== "F" || m.status !== "finished" || m.home_score !== 0 || m.away_score !== 3 || r["homeCompetitor.id"] !== 54768 || r["awayCompetitor.id"] !== 92222 || Date.parse(m.start) !== Date.parse("2026-11-19T17:55:00Z")) return;
  const sets = [[18, 25], [18, 25], [19, 25]];
  for (let i = 1; i <= 5; i++) {
    for (const [index, side] of ["home", "away"].entries()) {
      const n = m[side + "_set" + i];
      if (n != null && n !== sets[i - 1]?.[index]) return;
    }
  }
  m.season = "2026/2027";
  m.season_source = ozs + "games/54184";
  m.raw.season_evidence = {
    kind: "federation_result",
    provider: "OZS",
    scope: "ozs/54184",
    verifiedOn: "2026-12-28",
    gameId: 54184,
    competitionId: 425,
    competition: "Pokal ženske",
    seasonId: 27,
    season: "Sezona 2026/2027",
    homeTeamId: 45123,
    guestTeamId: 45076,
    sets,
    competitionPart: "3. krog",
    start: "2026-11-19T18:00:00Z",
    competitionUrl: ozs + "competitions/by-id/425",
    seasonsUrl: ozs + "seasons"
  };
}
async function completeSeasonLabels(rows, old, get, budget) {
  const active = [];
  for (const m of rows) {
    if (m.stale || m.season || m.raw.sportId !== 8 || !positive2(m.raw.competitionId) || m.raw.competition?.hasStandings || m.raw.hasStandings) continue;
    if (positive2(m.raw.seasonNum) || friendlyRow(m)) active.push(m);
    else if (m.raw.competitionId === 8455) sloveniaCup(m);
  }
  if (!active.length) return;
  const cache = /* @__PURE__ */ new Map(), stamp3 = Date.now();
  for (const prior of old) {
    const proof = prior.raw?.season_evidence;
    if (prior.stale || !proof || proof.scope !== key(prior) || !prior.season_source?.startsWith("https://webws.365scores.com/web/competitions/?competitions=") || !Number.isFinite(proof.at) || proof.at > stamp3 || stamp3 - proof.at >= 864e5) continue;
    if (proof.kind === "unseasoned_friendly") {
      if (!friendlyRow(prior) || prior.season !== friendlyLabel || proof.competitionId !== prior.raw.competitionId || proof.provider !== "365Scores" || proof.currentSeasonNum !== -1 || proof.currentStageNum !== -1 || proof.seasonName !== "" || proof.seasonCount !== 1 || proof.stageName !== "Default" || proof.hasHistory !== false || !new URL(prior.season_source).searchParams.get("competitions")?.split(",").includes(String(proof.competitionId))) continue;
    } else if (!positive2(prior.raw.seasonNum) || !valid(prior.season)) continue;
    cache.set(proof.scope, { proof, season: prior.season, url: prior.season_source });
  }
  const ids = [...new Set(active.filter((m) => !cache.has(key(m))).map((m) => m.raw.competitionId))].sort((a, b) => a - b);
  for (let i = 0; i < ids.length && budget > 0; i += 24, budget--) {
    const pack = ids.slice(i, i + 24);
    const url2 = "https://webws.365scores.com/web/competitions/?competitions=" + pack.join(",") + "&withSeasons=true&langId=1&timezoneName=Asia%2FBangkok";
    try {
      const doc = JSON.parse(await get(url2));
      if (!Array.isArray(doc.competitions)) continue;
      for (const id2 of pack) {
        const matched = doc.competitions.filter((c2) => c2?.id === id2);
        const c = matched[0];
        if (matched.length !== 1 || c?.sportId !== 8 || !Array.isArray(c.seasons)) continue;
        if (unseasoned(c)) {
          const scope2 = id2 + "/unassigned";
          cache.set(scope2, { proof: {
            scope: scope2,
            at: stamp3,
            kind: "unseasoned_friendly",
            provider: "365Scores",
            competitionId: id2,
            currentSeasonNum: -1,
            currentStageNum: -1,
            seasonName: c.seasons[0].name.trim(),
            seasonCount: 1,
            stageName: "Default",
            hasHistory: false
          }, season: friendlyLabel, url: url2 });
          continue;
        }
        if (!positive2(c.currentSeasonNum)) continue;
        const seasons = c.seasons.filter((s2) => s2?.num === c.currentSeasonNum);
        const s = seasons[0], scope = id2 + "/" + c.currentSeasonNum;
        if (seasons.length !== 1 || ![0, id2].includes(s.competitionId) || !valid(s.name)) continue;
        cache.set(scope, { proof: { scope, at: stamp3 }, season: s.name.trim(), url: url2 });
      }
    } catch (e) {
      if (/HTTP (?:401|403|429|503)|budget exhausted/.test(String(e))) break;
    }
  }
  for (const row of active) {
    const hit = cache.get(key(row));
    if (!hit) continue;
    row.season = hit.season;
    row.season_source = hit.url;
    row.raw.season_evidence = hit.proof;
  }
}

// worker/teamGender.ts
var id = (v) => Number.isSafeInteger(v) && v > 0;
var sides4 = ["homeCompetitor", "awayCompetitor"];
function completeTeamGender(rows) {
  const eligible = (m) => !m.stale && m.raw.sportId === 8 && id(m.raw.competitionId) && id(m.raw.seasonNum) && sides4.every((k) => id(m.raw[k + ".id"])) && m.raw["homeCompetitor.id"] !== m.raw["awayCompetitor.id"];
  const key2 = (m, k) => [m.raw.competitionId, m.raw.seasonNum, m.raw[k + ".id"]].join("/");
  const index = /* @__PURE__ */ new Map();
  for (const m of rows) {
    if (!eligible(m)) continue;
    for (const side of sides4) {
      const value = m.raw[side + ".gender"];
      if (value == null || value === 0) continue;
      const identifier = key2(m, side), seen = index.get(identifier);
      if (!seen) index.set(identifier, { gender: value, game: m.id });
      else if (seen.gender !== value) seen.gender = 0;
    }
  }
  for (const m of rows) {
    if (m.gender || !eligible(m) || !sides4.every((k) => [void 0, null, 0].includes(m.raw[k + ".gender"]))) continue;
    const a = index.get(key2(m, sides4[0])), b = index.get(key2(m, sides4[1]));
    if (!a || !b || ![1, 2].includes(a.gender) || a.gender !== b.gender || a.game === m.id || b.game === m.id) continue;
    m.gender = a.gender === 1 ? "M" : "F";
    m.raw.gender_evidence = {
      source: "365Scores",
      competitionId: m.raw.competitionId,
      seasonNum: m.raw.seasonNum,
      homeGame: a.game,
      awayGame: b.game
    };
  }
}
function divisionGender(rows) {
  const scope = (m) => m.raw.competitionId + "/" + m.raw.seasonNum;
  const valid3 = (m) => m.source === "world" && !m.stale && m.raw.sportId === 8 && id(m.raw.seasonNum) && id(m.raw.competitionId) && sides4.every((k) => id(m.raw[k + ".id"]) && m.raw[k + ".type"] === 1) && m.raw["homeCompetitor.id"] !== m.raw["awayCompetitor.id"];
  const groups2 = /* @__PURE__ */ new Map();
  for (const m of rows) {
    if (!valid3(m)) continue;
    const k = scope(m);
    if (!groups2.has(k)) groups2.set(k, { codes: /* @__PURE__ */ new Set(), games: /* @__PURE__ */ new Set() });
    const bin = groups2.get(k);
    const [h, a] = sides4.map((s) => m.raw[s + ".gender"]);
    for (const v of [h, a]) if (v != null && v !== 0) bin.codes.add(v);
    if (h === a && [1, 2].includes(h)) bin.games.add(m.id);
  }
  for (const m of rows) {
    if (m.gender || !valid3(m) || m.raw.gender_evidence) continue;
    const bin = groups2.get(scope(m));
    const side = sides4.find((s) => [1, 2].includes(m.raw[s + ".gender"]));
    if (!side || bin.codes.size !== 1 || bin.games.size < 2) continue;
    const c = m.raw[side + ".gender"];
    m.gender = c === 1 ? "M" : "F";
    m.raw.gender_evidence = {
      source: "365Scores",
      basis: "division_team",
      competitionId: m.raw.competitionId,
      seasonNum: m.raw.seasonNum,
      teamId: m.raw[side + ".id"],
      genderCode: c,
      examples: [...bin.games].slice(0, 2)
    };
  }
}
var teamProfilesUrl = (ids) => "https://webws.365scores.com/web/competitors/?competitors=" + ids.join(",") + "&langId=1&timezoneName=Asia%2FBangkok";
async function teamProfiles(get, ids) {
  if (!Array.isArray(ids) || ids.length > 100 || !ids.length || !ids.every(id)) throw Error("Invalid club IDs");
  const result = [];
  for (let i = 0; i < ids.length; i += 8) {
    const batch = ids.slice(i, i + 8), url2 = teamProfilesUrl(batch);
    try {
      const clubs2 = JSON.parse(await get(url2)).competitors;
      if (!Array.isArray(clubs2)) continue;
      for (const teamId of batch) {
        const hit = clubs2.filter((c2) => c2?.id === teamId);
        const c = hit[0];
        if (hit.length === 1 && c.sportId === 8 && [1, 2].includes(c.gender) && c.name)
          result.push({ id: c.id, name: c.name, gender: c.gender, url: url2 });
      }
    } catch (e) {
      if (/HTTP (401|403|429|503)/.test(String(e))) break;
    }
  }
  return result;
}
async function identifyClubs(rows, read) {
  divisionGender(rows);
  const needs = rows.filter((m) => m.source === "world" && !m.gender && !m.stale && !m.raw.gender_evidence && m.raw.sportId === 8 && sides4.every((k) => id(m.raw[k + ".id"]) && m.raw[k + ".type"] === 1) && m.raw["homeCompetitor.id"] !== m.raw["awayCompetitor.id"]);
  if (!needs.length) return;
  const ids = [...new Set(needs.flatMap((m) => sides4.map((k) => m.raw[k + ".id"])))].slice(0, 100);
  const data = await read(ids).catch(() => []);
  const index = new Map(data.map((c) => [c.id, c]));
  for (const m of needs) {
    const h = index.get(m.raw["homeCompetitor.id"]), a = index.get(m.raw["awayCompetitor.id"]);
    if (!h || !a || h.name !== m.home || a.name !== m.away || ![1, 2].includes(h.gender) || a.gender !== h.gender || sides4.some((k) => ![void 0, null, 0, h.gender].includes(m.raw[k + ".gender"]))) continue;
    m.gender = h.gender === 1 ? "M" : "F";
    m.raw.gender_evidence = {
      source: "365Scores",
      basis: "club_profiles",
      homeId: h.id,
      awayId: a.id,
      genderCode: h.gender,
      urls: [.../* @__PURE__ */ new Set([h.url, a.url])]
    };
  }
}

// worker/world.ts
var api = "https://webws.365scores.com/web/";
var local = "langId=1&timezoneName=Asia%2FBangkok";
var dayMs = 864e5;
var dayString = (ms) => new Date(ms).toISOString().slice(0, 10).split("-").reverse().join("%2F");
var points2 = (n) => Number.isInteger(n) && n >= 0 ? n : null;
var logo = (team2) => team2.imageVersion ? "https://imagecache.365scores.com/image/upload/f_png,w_48,h_48,c_limit,q_auto:eco,dpr_2,d_Competitors:default1.png/v" + team2.imageVersion + "/Competitors/" + team2.id : null;
var direct = {
  5729: "it_w",
  8460: "it_w",
  5723: "it_m",
  8305: "jp_m",
  8304: "jp_w",
  5772: "pl_m",
  8506: "pl_cup",
  8344: "kr_m",
  8343: "kr_w",
  8093: "fivb"
};
var thai = (t) => [13303, 25351].includes(t.id) || t.type === 2 && (t.countryId === 118 || /^Thailand(?:\s|$)/i.test(t.name));
var played = (g) => /postpon|delay/i.test(g.statusText) ? "postponed" : /cancel|abandon/i.test(g.statusText) ? "cancelled" : g.statusGroup === 4 ? "finished" : g.statusGroup === 3 ? "live" : g.statusGroup === 2 ? "scheduled" : "unknown";
function match2(g, c, region) {
  const h = g.homeCompetitor, a = g.awayCompetitor;
  const status3 = played(g);
  const gender = h.gender ?? a.gender;
  const slug = [h.nameForURL, a.nameForURL, h.id, a.id, c.id].join("-");
  const link4 = "https://www.365scores.com/volleyball/match/" + c.nameForURL + "-" + c.id + "/" + slug + "#id=" + g.id;
  const raw = { competition: c, region, national_team: h.type === 2 || a.type === 2, thai_national: thai(h) || thai(a) };
  for (const [key2, value] of Object.entries(g)) {
    if (key2 === "homeCompetitor" || key2 === "awayCompetitor") {
      for (const [k, v] of Object.entries(value)) raw[key2 + "." + k] = v;
    } else raw[key2] = value;
  }
  const row = {
    id: String(g.id),
    start: g.startTime,
    gender: gender === 1 ? "M" : gender === 2 ? "F" : null,
    country: region?.name || "International",
    league: c.name,
    season: g.seasonName || null,
    round: [g.stageName, g.groupName, g.roundNum ? [g.roundName, g.roundNum].filter(Boolean).join(" ") : null].filter(Boolean).join(" · ") || null,
    home: h.name,
    away: a.name,
    home_logo: logo(h),
    away_logo: logo(a),
    status: status3,
    url: c.nameForURL && h.nameForURL && a.nameForURL ? link4 : "https://www.365scores.com/volleyball",
    venue: g.venue?.name || null,
    raw
  };
  if (status3 === "live" || status3 === "finished") {
    row.home_score = points2(h.score);
    row.away_score = points2(a.score);
  }
  return row;
}
var stopRequests = (err) => /HTTP (?:401|403|429|503)|budget exhausted/.test(String(err));
async function page(get, from, to) {
  const url2 = api + "games/allscores?" + local + "&sports=8&startDate=" + dayString(from) + "&endDate=" + dayString(to);
  const body = JSON.parse(await get(url2));
  if (!Array.isArray(body?.games)) throw Error("Invalid volleyball feed");
  if (body.games.length >= 800 || from < to && body.games.some((g) => !g.homeCompetitor?.gender && !g.awayCompetitor?.gender))
    throw Error("Daily volleyball feed needs a smaller page");
  const comps = new Map((body.competitions || []).map((c) => [c.id, c]));
  const regions2 = new Map((body.countries || []).map((c) => [c.id, c]));
  const rows = [];
  for (const game of body.games) {
    if (game.sportId !== 8) continue;
    const c = comps.get(game.competitionId);
    if (!c || !c.name || !game.id || !/(Z|[+-]\d\d:\d\d)$/.test(game.startTime) || !Number.isFinite(Date.parse(game.startTime)) || !game.homeCompetitor?.name || !game.awayCompetitor?.name) throw Error("Invalid volleyball fixture");
    rows.push(match2(game, c, regions2.get(c.countryId)));
  }
  return rows;
}
function populate(row, detail2) {
  row.venue = detail2.venue?.name || row.venue;
  row.raw.stages = detail2.stages || [];
  row.raw.venue = detail2.venue ?? null;
  for (const stage of row.raw.stages) {
    const n = stage.shortName?.match(/^S([1-5])$/)?.[1];
    if (!n) continue;
    row["home_set" + n] = points2(stage.homeCompetitorScore);
    row["away_set" + n] = points2(stage.awayCompetitorScore);
  }
}
async function allScores(get, first, last, older, unavailable) {
  let calls = 0, retries = 0, blocked = null;
  const calendar2 = async (url2) => {
    if (blocked) throw blocked;
    calls++;
    try {
      return await get(url2);
    } catch (err) {
      if (stopRequests(err)) blocked = err;
      throw err;
    }
  };
  const chunks = [], end = Date.parse(last);
  for (let ms = Date.parse(first); ms <= end; ms += 3 * dayMs) chunks.push(ms);
  const missing2 = /* @__PURE__ */ new Map();
  async function readRange(from, to) {
    try {
      return await page(calendar2, from, to);
    } catch (err) {
      if (from < to && !blocked) {
        const results2 = [];
        for (let d = from; d <= to; d += dayMs) results2.push(...await readRange(d, d));
        return results2;
      }
      for (let d = from; d <= to; d += dayMs) missing2.set(d, err);
      return [];
    }
  }
  const unique2 = /* @__PURE__ */ new Map();
  for (let i = 0; i < chunks.length; i += 3) {
    const pages = await Promise.all(chunks.slice(i, i + 3).map((ms) => readRange(ms, Math.min(end, ms + 2 * dayMs))));
    for (const row of pages.flat()) unique2.set(row.id, row);
  }
  for (const ms of missing2.keys()) {
    if (blocked || calls >= 47 || retries >= 3) break;
    retries++;
    try {
      const recovered = await page(calendar2, ms, ms);
      for (const row of recovered) unique2.set(row.id, row);
      missing2.delete(ms);
    } catch {
    }
  }
  if (missing2.size) {
    if (!unavailable || missing2.size === 1 + (end - Date.parse(first)) / dayMs)
      throw blocked || missing2.values().next().value;
    unavailable.push(...[...missing2.keys()].sort((a, b) => a - b).map((ms) => new Date(ms).toISOString().slice(0, 10)));
  }
  const prior = new Map(older.map((m) => [m.id, m]));
  const pending = [];
  for (const m of unique2.values()) {
    const saved = prior.get(m.id);
    if (m.status === "finished" && saved?.status === "finished" && saved.raw.stages?.length && saved.raw.competitionId === m.raw.competitionId && Date.parse(saved.start) === Date.parse(m.start) && saved.raw["homeCompetitor.id"] === m.raw["homeCompetitor.id"] && saved.raw["awayCompetitor.id"] === m.raw["awayCompetitor.id"] && saved.home_score === m.home_score && saved.away_score === m.away_score) populate(m, saved.raw);
    else if (["live", "finished"].includes(m.status) && (!direct[m.raw.competitionId] || m.raw.competitionId === 5723)) pending.push(m);
  }
  pending.sort((a, b) => Number(b.status === "live") - Number(a.status === "live") || Number(b.raw.competitionId === 5723) - Number(a.raw.competitionId === 5723));
  const detailLimit = last < new Date(Date.now() + 252e5).toISOString().slice(0, 10) ? 6 : 15;
  const limit = Math.min(pending.length, detailLimit, 47 - calls);
  let throttle = !!blocked;
  for (let i = 0; i < limit && !throttle; i += 3) {
    await Promise.all(pending.slice(i, Math.min(limit, i + 3)).map(async (row) => {
      try {
        const detail2 = JSON.parse(await calendar2(api + "game/?gameId=" + row.id + "&" + local)).game;
        if (String(detail2.id) !== row.id || detail2.sportId !== 8 || detail2.competitionId !== row.raw.competitionId || detail2.homeCompetitor?.id !== row.raw["homeCompetitor.id"] || detail2.awayCompetitor?.id !== row.raw["awayCompetitor.id"] || Date.parse(detail2.startTime) !== Date.parse(row.start) || played(detail2) !== row.status || detail2.homeCompetitor?.score !== row.home_score || detail2.awayCompetitor?.score !== row.away_score || !Array.isArray(detail2.stages)) throw Error("Game mismatch");
        populate(row, detail2);
      } catch (e) {
        throttle ||= /HTTP (?:401|403|429|503)|budget exhausted/.test(String(e));
        row.raw.detail_note = "ยังไม่มีข้อมูลคะแนนรายเซตจากต้นทาง";
      }
    }));
  }
  const results = [...unique2.values()];
  completeTeamGender(results);
  if (!throttle) await completeSeasonLabels(results, older, calendar2, Math.min(4, 47 - calls));
  return results;
}
function reconcile(parts) {
  const sources = new Map(parts.map((p) => [p.source.key, p]));
  const official = sources.get("fivb")?.rows || [];
  const score3 = sources.get("world");
  if (!score3) return;
  const italian = sources.get("it_m");
  const overlaps = italian?.source.error ? recoverSuperLega(italian, score3) : null;
  const norm2 = (name2) => name2.toLowerCase().replace(/\s+\(w\)$/, "").replace(/[^a-z0-9]/g, "");
  const teams = (m) => [norm2(m.home), norm2(m.away)].sort().join("/");
  score3.rows = score3.rows.filter((m) => {
    const id2 = Number(m.raw.competitionId);
    const key2 = direct[id2];
    const calendar2 = sources.get(key2);
    if (id2 === 5723 && overlaps) return !overlaps.has(m);
    if (calendar2) {
      const covered = calendar2.rows.some((r) => {
        if ((r.stale || calendar2.source.error) && (!r.date || r.date !== m.date)) return false;
        if (id2 === 8093) return /tauron liga kobiet/i.test(r.league);
        if (key2 === "it_w") return r.league.includes(id2 === 5729 ? "A1" : "A2") && (m.status !== "finished" || r.date === m.date);
        return true;
      });
      if (covered) return false;
    }
    return !official.some((o) => o.gender === m.gender && o.date === m.date && (teams(o) === teams(m) || o.raw.thai_national && m.raw.thai_national && o.time === m.time));
  });
  score3.source.count = score3.rows.length;
}
var world = { world: allScores };

// worker/thai.ts
import { load as load4 } from "./slim.mjs";
var host2 = "https://vtl.in.th";
var clean3 = (s) => s?.trim().replace(/\s+/g, " ") || null;
var link3 = (path) => path ? new URL(path, host2).href : null;
function scores(row, home, away, sets) {
  if (![home, away].every((n) => Number.isInteger(n) && n >= 0 && n <= 3) || sets.length > 5)
    throw Error("Invalid VTL set wins");
  if (!sets.every((pair2) => Array.isArray(pair2) && pair2.length >= 2 && pair2.slice(0, 2).every((n) => Number.isInteger(n) && n >= 0))) throw Error("Invalid VTL set points");
  row.home_score = home;
  row.away_score = away;
  sets.forEach(([a, b], i) => {
    row["home_set" + (i + 1)] = a;
    row["away_set" + (i + 1)] = b;
  });
}
async function liveScores(get, base3, row) {
  const url2 = base3 + "/live.php?no=" + row.raw.match_number;
  row.raw.live_url = url2;
  row.raw.live_checked_at = (/* @__PURE__ */ new Date()).toISOString();
  try {
    const data = JSON.parse(await get(url2));
    if (!data?.found || !["finished", "live"].includes(data.status) || !Array.isArray(data.sets)) return;
    if (Date.parse(row.start) > Date.now() && data.status === "live" && !data.sets.length) return;
    if (row.status === "finished" && (data.status !== "finished" || data.sets_won.home !== row.home_score || data.sets_won.away !== row.away_score)) return;
    if (data.status === "finished" && (data.sets.length !== data.sets_won.home + data.sets_won.away || data.sets.filter(([a, b]) => a > b).length !== data.sets_won.home || data.sets.filter(([a, b]) => a < b).length !== data.sets_won.away)) return;
    scores(row, data.sets_won.home, data.sets_won.away, data.sets);
    row.raw.status = data.status;
    row.status = data.status;
  } catch {
    row.raw.live_note = "ดึงคะแนนรายเซตจากกระดานสดไม่ได้";
  }
}
var domestic = async (get, first, last, previous = []) => {
  const prior = new Map(previous.map((item) => [item.id, item]));
  let season2 = "2027";
  if (first >= "2027-07-01") {
    const path = load4(await get(host2 + "/"))('a[data-nav="schedule"]').first().attr("href");
    const selected = path?.match(/^\/vtl(\d{4})\/match-schedule$/)?.[1];
    if (!selected) throw Error("Missing active VTL season");
    season2 = selected;
  }
  const base3 = host2 + "/vtl" + season2;
  const source2 = base3 + "/match-schedule";
  const $ = load4(await get(source2));
  const fixtures = $("tr[data-schedule-row]");
  if (!fixtures.length || !$("[data-schedule-day]").length) throw Error("Missing VTL calendar");
  const rows = [];
  for (const element of fixtures.toArray()) {
    const fixture = $(element);
    if (fixture.hasClass("is-tbd")) continue;
    const date = fixture.closest("[data-schedule-day]").attr("data-date");
    if (!date || !/^\d{4}-\d\d-\d\d$/.test(date)) throw Error("Missing VTL match day");
    if (date < first || date > last) continue;
    const gender = fixture.attr("data-gender");
    const detail2 = fixture.find("a.match-link").attr("href");
    const no = clean3(fixture.find(".fx-number").text())?.match(/^#(\d+)$/)?.[1];
    if (!no || !detail2?.startsWith("/vtl" + season2 + "/match-centre/" + no + "-") || !["men", "women"].includes(gender || "")) throw Error("Invalid VTL match on " + date);
    const week = fixture.closest("[data-schedule-week]");
    const phase = fixture.closest("[data-schedule-phase]");
    const clock = clean3(fixture.find(".fx-time").text());
    const hm = clock?.match(/^([01]?\d|2[0-3])[.:]([0-5]\d)$/);
    const broadcasts = fixture.find(".fx-tv img").toArray().map((img) => ({
      name: clean3($(img).attr("alt")) || clean3($(img).attr("title")),
      logo: link3($(img).attr("src")),
      url: link3($(img).closest("a").attr("href"))
    }));
    const row = {
      id: season2 + "-" + no,
      url: link3(detail2),
      country: "Thailand",
      league: "Volleyball Thailand League",
      season: season2,
      gender: gender === "men" ? "M" : "F",
      round: clean3(week.find(".wk-no").first().text()),
      venue: clean3(week.find(".wk-venue").first().text()),
      start: hm ? date + "T" + hm[1].padStart(2, "0") + ":" + hm[2] + ":00+07:00" : date,
      status: "scheduled",
      raw: {
        calendar_url: source2,
        match_number: no,
        broadcasts,
        phase: phase.attr("data-phase") || null,
        stage: clean3(phase.children(".schedule-phase-title").text()),
        round_name: clean3(fixture.find(".fx-round").text())
      }
    };
    if (!hm) row.raw.time_note = clock || "ยังไม่ระบุเวลาแข่งขัน";
    for (const side of ["home", "away"]) {
      const team2 = fixture.find(".fx-" + side);
      const slug = fixture.attr("data-" + side);
      row[side] = clean3(team2.find(".fx-name").text());
      if (!row[side]) throw Error("Missing VTL team for " + no);
      row[side + "_logo"] = link3(team2.find("img.fx-crest").attr("src"));
      row.raw[side + "_url"] = slug ? base3 + "/clubs/" + slug : null;
      row[side + "_score"] = null;
      for (let n = 1; n <= 5; n++) row[side + "_set" + n] = null;
    }
    const final = fixture.hasClass("is-played") || fixture.find(".is-final").length > 0;
    const live = fixture.find(".is-live").length > 0;
    const cell = fixture.find(".fx-score").first();
    const wins = cell.text().match(/\d+/g)?.map(Number);
    const pairs2 = Array.from(
      (cell.attr("title") || "").matchAll(/(\d+)\s*[–—:\-]\s*(\d+)/g),
      (m) => [Number(m[1]), Number(m[2])]
    );
    row.raw.status = final ? "finished" : live ? "live" : "scheduled";
    if (final || live) {
      if (wins?.length !== 2) throw Error("Missing VTL scores for " + no);
      if (final || wins.some(Boolean) || pairs2.length || Date.parse(row.start) <= Date.now()) {
        row.status = row.raw.status;
        scores(row, wins[0], wins[1], pairs2);
      }
      if (live) await liveScores(get, base3, row);
      else if (!pairs2.length) {
        const old = prior.get(row.id);
        const same2 = old?.raw && ["url", "start", "home", "away", "home_score", "away_score", "status"].every((k) => old[k] === row[k]);
        const age = same2 ? Date.now() - Date.parse(old.raw.live_checked_at) : NaN;
        const previousSets = same2 ? Array.from({ length: row.home_score + row.away_score }, (_, i) => [old["home_set" + (i + 1)], old["away_set" + (i + 1)]]) : [];
        if (previousSets.length && previousSets.every((pair2) => pair2.every(Number.isInteger))) {
          scores(row, row.home_score, row.away_score, previousSets);
          row.raw.live_checked_at = old.raw.live_checked_at;
          row.raw.live_url = old.raw.live_url;
        } else if (age >= 0 && age < 24 * 36e5) {
          row.raw.live_checked_at = old.raw.live_checked_at;
          row.raw.live_url = old.raw.live_url;
          if (old.raw.live_note) row.raw.live_note = old.raw.live_note;
        } else await liveScores(get, base3, row);
      }
    }
    rows.push(row);
  }
  return rows;
};
var thai2 = { th_domestic: domestic };

// worker/extra.ts
import { load as load7 } from "./slim.mjs";

// worker/ruClubs.ts
import { load as load5 } from "./slim.mjs";
var energy = "Энергострой (Москва)";
var club = "https://vcenergostroy.ru/";
var post = "https://t.me/vc_textil/7456";
var calendar = "https://volley.ru/calendar/01KYPXXZ8YTHDX09SPWH3Z18DN/current";
var evidence = {};
for (const [id2, day3, time] of [
  ["01KZ3504ZR6YTS0D3ZGMWS0F51", "2027-01-08", "17:00"],
  ["01KZ350Z8JHVA50R897Y1N1TQF", "2027-01-09", "16:00"]
]) evidence[id2] = {
  home: energy,
  away: "Дагестан (Республика Дагестан)",
  city: "Раменское",
  day: day3,
  time,
  url: club,
  seen: "2026-12-28"
};
for (const [id2, day3] of [
  ["01KZ35BTV73QPH036RPQB60JX4", "2027-01-08"],
  ["01KZ35CP1EQGG51SQQPHDN1VBR", "2027-01-09"]
]) evidence[id2] = {
  home: "Текстильщик (Иваново)",
  away: "ЦСКА (Московская обл.)",
  city: "Иваново",
  day: day3,
  time: "17:00",
  url: post,
  seen: "2026-12-24"
};
function sameCity(row, city) {
  return row.raw.city ? row.raw.city === city : row.round?.endsWith(" " + city);
}
function use(row, time, url2, seen) {
  row.start += "T" + time + ":00+03:00";
  row.raw.time_source = url2;
  row.raw.club_evidence_date = seen;
  delete row.raw.time_note;
}
function energyCards(body) {
  const $ = load5(body);
  const cards = /* @__PURE__ */ new Map();
  $('a.tn-atom[href^="https://volley.ru/games/"]').each((_, el) => {
    const link4 = $(el);
    const id2 = link4.attr("href")?.match(/^https:\/\/volley\.ru\/games\/([A-Z0-9]{26})(?:\?t=glbtab-1)?$/)?.[1];
    if (!id2) return;
    const card = link4.closest(".t396__artboard");
    const stamps = card.find("div.tn-atom").toArray().map((e) => $(e).text().replace(/\s+/g, " ").trim()).filter((s) => /^\d\d\.\d\d\.\d{4}/.test(s));
    const stamp3 = stamps[0]?.match(/^(\d\d)\.(\d\d)\.(\d{4}) ((?!00:00)(?:[01]\d|2[0-3]):[0-5]\d), г\. Раменское$/);
    if (!stamp3 || cards.has(id2) || stamps.length !== 1 || card.find('a.tn-atom[href*="/games/"]').length !== 1 || !/^Смотреть трансляцию$/i.test(link4.text().replace(/\s+/g, " ").trim()) || /перенес|отмен[ае]/i.test(card.text())) cards.set(id2, null);
    else cards.set(id2, { day: stamp3[3] + "-" + stamp3[2] + "-" + stamp3[1], time: stamp3[4] });
  });
  return cards;
}
async function completeRussianClocks(get, rows, prior) {
  const now2 = Date.now(), checked = new Date(now2).toISOString();
  const near = new Date(now2 + 27 * 36e5).toISOString().slice(0, 10);
  let cards;
  for (const row of rows) {
    if (row.start.length !== 10 || row.start !== row.raw.local_day || row.country !== "Russia" || row.league !== "Vysshaya Liga A" || row.gender !== "M" || row.url !== "https://volley.ru/games/" + row.id || !/^[A-Z0-9]{26}$/.test(row.id) || !["scheduled", "live", "unknown", "finished"].includes(row.status) || row.raw.schedule_note) continue;
    const saved = evidence[row.id];
    if (saved) {
      if (saved.home !== row.home || saved.away !== row.away || saved.day !== row.start || !sameCity(row, saved.city) || row.season !== "2026-2027" || row.raw.calendar !== calendar) continue;
      if (saved.url === post) {
        use(row, saved.time, saved.url, saved.seen);
        continue;
      }
    }
    if (row.home !== energy || !sameCity(row, "Раменское")) continue;
    const candidate = prior.get(row.id);
    const old = candidate && candidate.raw?.local_day === row.start && candidate.url === row.url && candidate.raw.calendar === row.raw.calendar && candidate.home === row.home && candidate.away === row.away && candidate.season === row.season && sameCity(candidate, "Раменское") ? candidate : null;
    const age = now2 - Date.parse(old?.raw.club_checked_at);
    const reuse = age >= 0 && age < (row.start <= near ? 1 : 6) * 36e5;
    if (!reuse && !cards) {
      try {
        cards = energyCards(await get(club));
      } catch {
        cards = /* @__PURE__ */ new Map();
      }
    }
    row.raw.club_checked_at = reuse ? old?.raw.club_checked_at : checked;
    if (!reuse && cards?.has(row.id)) {
      const current = cards.get(row.id);
      if (current && current.day === row.start) use(row, current.time, club, checked.slice(0, 10));
      else row.raw.club_conflict = true;
      continue;
    }
    if (old?.raw.club_conflict) {
      row.raw.club_conflict = true;
      continue;
    }
    const priorClock = old?.raw.time_source === club && old.start?.startsWith(row.start + "T") && old.start.match(/T((?!00:00)(?:[01]\d|2[0-3]):[0-5]\d):00\+03:00$/)?.[1];
    if (priorClock && old?.raw.club_evidence_date) use(row, priorClock, club, old.raw.club_evidence_date);
    else if (saved) use(row, saved.time, saved.url, saved.seen);
  }
}

// worker/uk.ts
import { load as load6 } from "./slim.mjs";
var leagueUrl = (id2) => "https://competitions.volleyzone.co.uk/league/" + id2 + "/";
var tidy = (text4 = "") => text4.replace(/\s+/g, " ").trim();
var valid2 = (time) => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time) && time !== "00:00";
var monthNames = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
var london = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/London",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23"
});
function ukStart(day3, time) {
  if (!valid2(time)) return day3;
  const starts = ["+00:00", "+01:00"].map((offset) => day3 + "T" + time + ":00" + offset).filter((stamp3) => Number.isFinite(Date.parse(stamp3)) && london.format(Date.parse(stamp3)) === time);
  return starts.length === 1 ? starts[0] : day3;
}
function parseClocks(body) {
  const $ = load6(body);
  const clocks = [];
  for (const node of $("ul.table-body[data-time][data-date]").toArray()) {
    const card = $(node);
    const attr2 = (name2) => tidy(card.attr("data-" + name2));
    const link4 = card.children("li[data-fid]");
    const id2 = link4.attr("data-fid") || "";
    const date = attr2("date").match(/^(\d{1,2}) ([A-Z][a-z]{2}) (20\d\d)$/);
    if (link4.length !== 1 || !/^\d+$/.test(id2) || !date || !monthNames.includes(date[2])) continue;
    const time = attr2("time");
    if (tidy(card.children("li.date").text()) !== attr2("date") || tidy(card.children("li.time").text()) !== time) continue;
    const day3 = [date[3], String(monthNames.indexOf(date[2]) + 1).padStart(2, "0"), date[1].padStart(2, "0")].join("-");
    clocks.push({
      id: id2,
      day: day3,
      time,
      label: attr2("compname"),
      home: attr2("hometeam"),
      away: attr2("awayteam"),
      homeScore: attr2("homescore"),
      awayScore: attr2("awayscore"),
      comment: attr2("comment")
    });
  }
  return clocks;
}
async function ukClocks(get, items) {
  if (!Array.isArray(items) || items.length > 20 || items.some((id2) => typeof id2 !== "string" || !/^\d{1,10}$/.test(id2))) throw Error("Invalid VolleyZone batch");
  const pages = [];
  let limited = false;
  const codes2 = [...new Set(items)];
  for (let i = 0; i < codes2.length && !limited; i += 4) {
    await Promise.all(codes2.slice(i, i + 4).map(async (code) => {
      try {
        const clocks = parseClocks(await get(leagueUrl(code)));
        if (clocks.length) pages.push({ code, clocks });
      } catch (e) {
        if (/HTTP (401|403|429|503)/.test(String(e))) limited = true;
      }
    }));
  }
  return { pages, limited };
}
function consistent(row, clock) {
  return clock.id === row.id && clock.day === row.raw.uk_day && clock.label === row.raw.league_label && clock.home === row.home && clock.away === row.away && (row.status === "finished" ? clock.homeScore === String(row.home_score) && clock.awayScore === String(row.away_score) : (row.status === "scheduled" || row.status === "unknown") && !clock.homeScore && !clock.awayScore);
}
var malorySource = "https://raw.githubusercontent.com/peppemon/malory-fixtures/main/Fixtures_2026_27.csv";
var normalizeName = (value) => tidy(value).normalize("NFKC").toLowerCase();
var malory = "malory eagles uel";
function maloryDivision(row) {
  if (row.status !== "scheduled" || row.season !== "2026-2027" || row.start !== row.raw.uk_day || ![row.home, row.away].some((name2) => normalizeName(name2) === malory)) return;
  if (row.gender === "M" && row.raw.league_label === "DYNAMIK Men's Super League") return "MSL";
  if (row.gender === "F" && row.raw.league_label === "MAAREE Women's Super League") return "WSL";
}
async function maloryTimes(get, rows) {
  if (!rows.length) return;
  const csv2 = await get(malorySource).catch(() => "");
  const [header, ...lines] = csv2.trim().split(/\r?\n/);
  if (header !== "Division,Home Team,Away Team,Fixture day,Fixture date,Warm up,Match start,Venue") return;
  const matches2 = lines.map((line) => line.match(/^([MW]SL),([^",]+),([^",]+),[^",]*,(\d\d\/\d\d\/\d{4}),[^",]*,([^",]*),("[^"]*"|[^",]*)$/)).filter((m) => !!m);
  const postcode = (s) => s?.toUpperCase().match(/\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b/)?.[0].replace(/\s/g, "");
  for (const row of rows) {
    const division3 = maloryDivision(row);
    if (!division3) continue;
    const team2 = (name2) => normalizeName(name2) === malory ? malory + (division3 === "MSL" ? " men" : " women") : normalizeName(name2);
    const hits = matches2.filter((m) => m[1] === division3 && normalizeName(m[2]) === team2(row.home) && normalizeName(m[3]) === team2(row.away) && m[4].split("/").reverse().join("-") === row.raw.uk_day);
    if (hits.length !== 1) continue;
    const [, , , , , time, ground] = hits[0];
    const venue = postcode(row.venue), listed = postcode(ground);
    if (venue && listed && venue !== listed) continue;
    const start = ukStart(row.raw.uk_day, tidy(time));
    if (start.length === 10) continue;
    row.start = start;
    row.raw.time_source = malorySource;
    row.raw.time_checked_at = (/* @__PURE__ */ new Date()).toISOString();
    delete row.raw.time_note;
  }
}
async function completeUkTimes(get, rows, codes2, previous, read) {
  const now2 = Date.now(), checked = new Date(now2).toISOString();
  const pending = /* @__PURE__ */ new Map();
  const club2 = [];
  for (const row of rows) {
    const raw = row.raw;
    if (row.start.length > 10) {
      raw.time_source = row.url;
      raw.time_checked_at = checked;
      continue;
    }
    const code = codes2.get(raw.league_label);
    const old = previous.get(row.id);
    const same2 = old?.raw && old.url === row.url && old.home === row.home && old.away === row.away && old.raw.uk_day === raw.uk_day && old.raw.league_label === raw.league_label && old.season === row.season && old.gender === row.gender && (old.status === "scheduled" || old.status === row.status && old.home_score === row.home_score && old.away_score === row.away_score);
    if (same2 && row.status === "finished" && old.start?.length > 10 && ukStart(raw.uk_day, old.start.slice(11, 16)) === old.start && (old.raw.time_source === row.url || code && old.raw.time_source === leagueUrl(code) || !old.raw.time_source && old.raw.schedule_note?.startsWith(old.start.slice(11, 16)))) {
      row.start = old.start;
      raw.time_source = old.raw.time_source || row.url;
      raw.time_checked_at = old.raw.time_checked_at || old.fetched_at;
      delete raw.time_note;
      continue;
    }
    if (!code || !["finished", "scheduled", "unknown"].includes(row.status)) continue;
    if (!maloryDivision(row) && same2 && old.status === row.status && old.start === raw.uk_day && old.raw.time_checked_at) {
      raw.time_checked_at = old.raw.time_checked_at;
      const age2 = now2 - Date.parse(raw.time_checked_at);
      if (age2 >= 0 && age2 < (row.status === "finished" ? 24 : 3) * 36e5) continue;
    }
    if (!pending.has(code)) pending.set(code, []);
    pending.get(code).push(row);
  }
  const age = (code) => Math.min(...pending.get(code).map((r) => Date.parse(r.raw.time_checked_at) || 0));
  const ids = [...pending.keys()].sort((a, b) => age(a) - age(b) || pending.get(b).length - pending.get(a).length).slice(0, read ? 160 : 40);
  for (let i = 0; i < ids.length; i += 20) {
    const items = ids.slice(i, i + 20);
    const reply = await (read ? read(items, i / 20) : ukClocks(get, items)).catch(() => null);
    if (!reply) continue;
    for (const { code, clocks } of reply.pages) {
      if (!items.includes(code)) continue;
      for (const row of pending.get(code) || []) {
        row.raw.time_checked_at = checked;
        const hits = clocks.filter((c) => c.id === row.id);
        if (hits.length !== 1 || !consistent(row, hits[0])) continue;
        if (hits[0].time === "00:00" && row.raw.schedule_note?.startsWith("00:00") && maloryDivision(row)) {
          club2.push(row);
        }
        const start = ukStart(hits[0].day, hits[0].time);
        if (start.length === 10) continue;
        row.start = start;
        row.raw.time_source = leagueUrl(code);
        if (row.status === "unknown") {
          row.raw.time_note = "เวลาตามกำหนดการเดิม ยังไม่มีผลคะแนนยืนยัน";
          if (hits[0].comment && !row.raw.schedule_note) row.raw.schedule_note = hits[0].comment;
        } else delete row.raw.time_note;
      }
    }
    if (reply.limited) break;
  }
  await maloryTimes(get, club2);
}

// worker/extra.ts
var isoDay = (ms) => new Date(ms).toISOString().slice(0, 10);
var previousDay = (day3) => isoDay(Date.parse(day3) - 864e5);
var bkkDay = (start) => start.length === 10 ? start : isoDay(Date.parse(start) + 7 * 36e5);
var clean4 = (s) => s.replace(/\s+/g, " ").trim();
function points3(row, sets) {
  for (let n = 1; n <= 5; n++) {
    row["home_set" + n] = sets[n - 1]?.[0] ?? null;
    row["away_set" + n] = sets[n - 1]?.[1] ?? null;
  }
}
var ruHost = "https://volley.ru";
var ruIndex = ruHost + "/calendar/";
var ruDay = (s) => s.split(".").reverse().join("-");
function competitions(body, first, last) {
  const $ = load7(body);
  const calendars = /* @__PURE__ */ new Map();
  const entries = $("a[data-competitionid][href]");
  if (!entries.length) throw Error("Missing Russian federation calendar");
  for (const el of entries.toArray()) {
    const url2 = $(el).attr("href") || "";
    if (!/^\/calendar\/[A-Z0-9]{26}\/current$/.test(url2)) continue;
    const [dates, title3, label3, category] = $(el).children("div").toArray().map((n) => clean4($(n).contents().filter((_, t) => t.type === "text").text()));
    if (!title3 || !/^(Чемпионат России|Всероссийские соревнования) 20\d\d$/.test(title3)) continue;
    const division3 = label3.match(/^Высшая лига ["«]([АБAB])["»]$/)?.[1];
    const league3 = division3 ? "Vysshaya Liga " + (/[АA]/.test(division3) ? "A" : "B") : /Молод[её]жная лига$/i.test(label3) ? "Youth League" : null;
    const gender = category === "Женщины" ? "F" : category === "Мужчины" ? "M" : null;
    if (!league3 || !gender) continue;
    const range = dates.match(/\d\d\.\d\d\.20\d\d/g)?.map(ruDay);
    if (range?.length !== 2) throw Error("Missing dates for " + label3);
    if (range[0] > last || range[1] < first) continue;
    const season2 = range[0].slice(0, 4) + "-" + range[1].slice(0, 4);
    calendars.set(url2, { url: ruHost + url2, season: season2, league: league3, gender, label: label3, title: title3 });
  }
  if (calendars.size > 18) throw Error("Unexpected number of Russian federation calendars");
  return [...calendars.values()];
}
function ruPage(body, comp, earliest, first, last) {
  const $ = load7(body);
  const matches2 = [];
  let round = "", count2 = 0;
  for (const el of $("table.s-table--round tr").toArray()) {
    const cells = $(el).children("td");
    if (cells.length !== 8) continue;
    count2++;
    const value = (i) => clean4(cells.eq(i).text());
    const day3 = ruDay(value(0));
    round = value(2) || round;
    if (!/^\d{4}-\d\d-\d\d$/.test(day3)) throw Error("Invalid Russian match date");
    if (day3 < earliest || day3 > last) continue;
    const id2 = cells.eq(6).find("a").attr("href")?.match(/^\/games\/([A-Z0-9]{26})\/?$/)?.[1];
    const home = value(3), away = value(5);
    if (!id2 || !home || !away) throw Error("Incomplete Russian fixture on " + day3);
    const clock = value(1).match(/^((?!00:00)(?:[01]\d|2[0-3]):[0-5]\d)(?:\s*\(МСК\),.*)?$/)?.[1];
    const start = clock ? day3 + "T" + clock + ":00+03:00" : day3;
    if (clock && (bkkDay(start) < first || bkkDay(start) > last)) continue;
    const result = cells.eq(7);
    const sets = clean4(result.find(".s-table__rounds-score").text());
    const score3 = clean4(result.find(".s-table__total-score,.total--score").text()).match(/^(\d+):(\d+)$/);
    const won = score3 && (+score3[1] === 3 || +score3[2] === 3);
    const status3 = won ? "finished" : score3 ? "live" : day3 < isoDay(Date.now() + 3 * 36e5) ? "unknown" : "scheduled";
    const row = {
      id: id2,
      league: comp.league,
      country: "Russia",
      gender: comp.gender,
      home,
      away,
      start,
      status: status3,
      season: comp.season,
      round: round || null,
      url: ruHost + "/games/" + id2,
      home_score: score3 ? +score3[1] : null,
      away_score: score3 ? +score3[2] : null,
      raw: {
        calendar: comp.url,
        competition: comp.title,
        league_label: comp.label,
        local_day: day3,
        schedule_note: value(1),
        result: value(7),
        city: $(el).attr("data-ct") || null
      }
    };
    if (!clock) row.raw.time_note = "ยังไม่ระบุเวลา ใช้วันที่ตามปฏิทินรัสเซีย";
    points3(row, Array.from(sets.matchAll(/(\d+):(\d+)/g), (m) => [+m[1], +m[2]]));
    matches2.push(row);
  }
  if (!count2) throw Error("Missing Russian fixtures for " + comp.label);
  return matches2;
}
async function ruClocks(get, comp, rows, prior) {
  const pending = rows.filter((row) => row.start.length === 10);
  if (!pending.length) return;
  const source2 = comp.url.replace(/\/current$/, "/allgames");
  const now2 = Date.now();
  const near = isoDay(now2 + 7 * 36e5 + 864e5);
  if (pending.every((row) => {
    const old = prior.get(row.id);
    if (!old?.raw) return false;
    const age = now2 - Date.parse(old.raw.time_checked_at);
    const ageLimit = (row.start <= near ? 1 : 6) * 36e5;
    return old.raw.calendar === comp.url && old.raw.local_day === row.start && old.home === row.home && old.away === row.away && age >= 0 && age < ageLimit;
  })) {
    for (const row of pending) {
      const old = prior.get(row.id);
      row.raw.time_checked_at = old.raw.time_checked_at;
      row.raw.city ||= old.raw.city;
      if (old.raw.time_source === source2 && old.start.startsWith(row.start + "T")) {
        row.start = old.start;
        row.raw.time_source = source2;
        delete row.raw.time_note;
      }
    }
    return;
  }
  for (const row of pending) row.raw.time_checked_at = new Date(now2).toISOString();
  try {
    const $ = load7(await get(source2));
    const cards = /* @__PURE__ */ new Map();
    $("a.ginfo-card[href] > .ginfo[data-id]").each((_, el) => {
      const card = $(el), id2 = card.attr("data-id");
      if (id2) cards.set(id2, cards.has(id2) ? null : card);
    });
    const short = (name2) => clean4(name2.replace(/\s+\([^()]+\)$/, ""));
    for (const row of pending) {
      const card = cards.get(row.id);
      if (!card || card.parent().attr("href") !== row.url || clean4(card.find(".ginfo-team--a .ginfo-team__title").text()) !== short(row.home) || clean4(card.find(".ginfo-team--b .ginfo-team__title").text()) !== short(row.away)) continue;
      const stamp3 = clean4(card.find(".ginfo__datetime").text());
      const parts = stamp3.match(/^(\d{2}\.\d{2}\.\d{4})(?: ((?:[01]\d|2[0-3]):[0-5]\d)(?: \(МСК\),? (?:[01]\d|2[0-3]):[0-5]\d)?)?(?:,? г\. (.+))?$/);
      if (!parts || ruDay(parts[1]) !== row.start) continue;
      row.raw.city ||= parts[3] || null;
      if (!parts[2] || parts[2] === "00:00") continue;
      row.start += "T" + parts[2] + ":00+03:00";
      row.raw.time_source = source2;
      delete row.raw.time_note;
    }
  } catch {
  }
}
var ru_lower = async (get, first, last, previous = []) => {
  const earliest = previousDay(first);
  const calendars = competitions(await get(ruIndex), earliest, last);
  const prior = new Map(previous.map((row) => [String(row.id), row]));
  const rows = [];
  for (const comp of calendars) {
    const group = ruPage(await get(comp.url), comp, earliest, first, last);
    await ruClocks(get, comp, group, prior);
    rows.push(...group);
  }
  await completeRussianClocks(get, rows, prior);
  return rows.filter((row) => bkkDay(row.start) >= first && bkkDay(row.start) <= last);
};
var engIndex = "https://competitions.volleyzone.co.uk/fixture-and-results/";
var months2 = "January February March April May June July August September October November December".split(" ");
function engDay(label3) {
  const m = label3.match(/^[a-z]{3} (\d{1,2})(?:st|nd|rd|th) ([a-z]+) (20\d\d)$/i);
  if (!m || !months2.includes(m[2])) throw Error("Invalid VolleyZone date");
  return m[3] + "-" + String(months2.indexOf(m[2]) + 1).padStart(2, "0") + "-" + m[1].padStart(2, "0");
}
function engPage(body, url2, earliest, last, codes2) {
  const $ = load7(body.replace(/\s{2,}/g, " "));
  if (!$("#comp_fixture").length || !$("#select_results").length) throw Error("Missing VolleyZone calendar");
  const season2 = clean4($("#select_season_fixture option[selected]").first().text()) || null;
  for (const el of $("#select_comp option[value]").toArray()) {
    const id2 = $(el).attr("value") || "", label3 = clean4($(el).text());
    if (!label3 || !/^\d{1,10}$/.test(id2)) continue;
    codes2.set(label3, codes2.has(label3) && codes2.get(label3) !== id2 ? "" : id2);
  }
  const matches2 = [];
  for (const el of $("#comp_fixture > div[data-date], #select_results > div[data-date]").toArray()) {
    const card = $(el);
    const day3 = engDay(card.attr("data-date") || "");
    if (day3 < earliest || day3 > last) continue;
    const info = card.find(".flag-box > .sub-text > span").toArray().map((n) => clean4($(n).text()));
    const label3 = info[0] || "";
    if (/placeholder/i.test(label3)) continue;
    const gender = /\b(women|girls)\b/i.test(label3) ? "F" : /\b(men|boys)\b/i.test(label3) ? "M" : null;
    const junior = label3.match(/^(U\d+ (?:Girls|Boys))\s+(.+)$/i);
    const league3 = junior?.[1] || label3.replace(/\s*\|\s*/g, " ");
    const cells = card.find(".flag-box > ul.list-unstyled > li");
    const center = cells.eq(1);
    const home = clean4(card.attr("data-home-team") || ""), away = clean4(card.attr("data-away-team") || "");
    const homeUrl = cells.eq(0).find("a").attr("href") || "";
    const awayUrl = cells.eq(2).find("a").attr("href") || "";
    const id2 = homeUrl.match(/[?&]fixture_id=(\d+)/)?.[1];
    if (!league3 || !id2 || !home || !away || cells.length !== 3) throw Error("Incomplete VolleyZone fixture on " + day3);
    const result = card.parent().is("#select_results");
    const schedule = clean4(center.contents().filter((_, n) => n.type === "text").text());
    const clock = !result && schedule.match(/^([0-2]\d:[0-5]\d)/)?.[1];
    const start = clock ? ukStart(day3, clock) : day3;
    const pair2 = (el2) => {
      const values = el2.children("span").toArray().map((n) => clean4($(n).text()));
      return values.length === 2 && values.every((x) => /^\d+$/.test(x)) ? values.map(Number) : [];
    };
    const score3 = pair2(center);
    const status3 = result ? score3.length ? "finished" : "unknown" : "scheduled";
    const venue = info.find((s) => /^Venue:/i.test(s))?.replace(/^Venue:\s*/i, "").replace(/,\s*$/, "") || null;
    const row = {
      id: id2,
      league: league3,
      country: "England",
      gender,
      home,
      away,
      start,
      status: status3,
      season: season2,
      venue,
      url: url2,
      round: junior?.[2] || clock && schedule.slice(5).trim() || null,
      home_score: score3[0] ?? null,
      away_score: score3[1] ?? null,
      home_logo: cells.eq(0).find("img").attr("src") || null,
      away_logo: cells.eq(2).find("img").attr("src") || null,
      raw: {
        league_label: label3,
        uk_day: day3,
        schedule_note: schedule,
        home_url: homeUrl,
        away_url: awayUrl,
        referees: info.filter((s) => /^Referee/i.test(s)).join(" / "),
        watch_url: center.find("a.watch-btn").attr("href") || null
      }
    };
    if (start.length === 10) row.raw.time_note = "ไม่มีเวลาเริ่มที่ยืนยัน ใช้วันที่ตามปฏิทินอังกฤษ";
    if (/\b(winner|loser)\b/i.test(home + " " + away)) row.raw.team_note = "รอยืนยันทีมจากผลรอบก่อนหน้า";
    points3(row, card.find("ul.list-centered_bottom > li").toArray().map((n) => {
      const set = pair2($(n));
      return set[0] || set[1] ? set : [];
    }));
    matches2.push(row);
  }
  return matches2;
}
async function english(get, first, last, previous = [], read) {
  const prior = new Map(previous.map((row) => [String(row.id), row]));
  const earliest = previousDay(first);
  const rows = [];
  const codes2 = /* @__PURE__ */ new Map();
  for (const page2 of ["nvl", "super-league", "national-cup", "junior"]) {
    const url2 = engIndex + page2 + "/";
    rows.push(...engPage(await get(url2), url2, earliest, last, codes2));
  }
  await completeUkTimes(get, rows, codes2, prior, read);
  return rows.filter((row) => bkkDay(row.start) >= first && bkkDay(row.start) <= last);
}
var extra = { ru_lower, eng_nvl: english };

// worker/flash.ts
import { load as load8 } from "./slim.mjs";
var host3 = "https://m.flashscore.co.uk";
var base2 = host3 + "/volleyball/";
var dayMs2 = 864e5;
var uk = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/London",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hourCycle: "h23",
  hour: "2-digit",
  minute: "2-digit"
});
function ukTime(ms) {
  const p = Object.fromEntries(uk.formatToParts(ms).map((part) => [part.type, part.value]));
  return p.year + "-" + p.month + "-" + p.day + "T" + p.hour + ":" + p.minute;
}
var isoDay2 = (ms) => new Date(ms).toISOString().slice(0, 10);
function stamp(day3, time) {
  const wall = day3 + "T" + time;
  for (const offset of ["+00:00", "+01:00"]) {
    const value = wall + ":00" + offset;
    if (ukTime(Date.parse(value)) === wall) return value;
  }
  throw Error("Invalid UK fixture time");
}
var extraCountries = /* @__PURE__ */ new Set(["Australia", "Belarus", "India", "Iran", "Philippines", "Ukraine"]);
function included(country, league3) {
  if (extraCountries.has(country)) return true;
  if (country === "France") return /^Ligue B\b/i.test(league3);
  if (country === "Germany") return /^2\. Bundesliga\b/i.test(league3);
  if (country === "Turkey") return /^1\. Ligi\b/i.test(league3);
  return false;
}
function status2(text4, classes) {
  if (/cancel|abandon/i.test(text4)) return "cancelled";
  if (/postp|delayed/i.test(text4)) return "postponed";
  if (/\bfin\b/.test(classes)) return "finished";
  if (/\blive\b/.test(classes)) return "live";
  return /\bsched\b/.test(classes) ? "scheduled" : "unknown";
}
function parseDay(body, day3, offset) {
  const $ = load8(body);
  const label3 = ["Yesterday", "Today", "Tomorrow"][offset + 1] || day3.split("-").reverse().join(".");
  const header = $("#main.volleyball h2").first().text().trim().replace(/\s+/g, " ");
  const list2 = $("#score-data");
  if (header !== "Volleyball » " + label3 + " » All Games" || list2.length !== 1) {
    throw Error("Missing or incorrect Flashscore calendar on " + day3);
  }
  if (!list2.children("a").length && !/no (games|matches|events)/i.test(list2.text())) {
    throw Error("Missing Flashscore match rows on " + day3);
  }
  const matches2 = [];
  let heading = "", country = "", league3 = "";
  for (const el of list2.children("h4,a").toArray()) {
    const a = $(el);
    if (a.is("h4")) {
      heading = a.text().trim();
      const parts = heading.match(/^([^:]+):\s*(.+)$/);
      if (!parts) throw Error("Invalid Flashscore league");
      country = parts[1].toLowerCase().replace(/\b[a-z]/g, (ch) => ch.toUpperCase());
      league3 = parts[2].replace(/Vysshaya Liga А/u, "Vysshaya Liga A");
      continue;
    }
    if (!heading) throw Error("Missing Flashscore league");
    if (!included(country, league3)) continue;
    const id2 = a.attr("href")?.match(/^\/match\/([a-zA-Z0-9]+)\/(?:\?.*)?$/)?.[1];
    const span = a.prev("span");
    const text4 = el.prev?.type === "text" ? el.prev.data.trim() : "";
    const teams = text4.split(" - ");
    const clock = span.text().trim();
    const result = a.text().trim();
    const score3 = result.match(/^(\d+)\s*[-:]\s*(\d+)/);
    if (!id2 || !span.length || teams.length !== 2 || teams.some((t) => !t)) {
      throw Error("Invalid Flashscore fixture on " + day3);
    }
    const classes = a.attr("class") || "";
    const women2 = /\bWomen\b|\bFemale\b/i.test(league3) || teams.every((t) => t.endsWith(" W"));
    const row = {
      id: id2,
      country: country === "Turkey" ? "Turkiye" : country,
      league: league3,
      gender: women2 ? "F" : "M",
      season: null,
      venue: null,
      round: league3.split(" - ").slice(1).join(" - ") || null,
      start: /^\d\d:\d\d$/.test(clock) ? stamp(day3, clock) : day3,
      home: teams[0],
      away: teams[1],
      home_logo: null,
      away_logo: null,
      url: host3 + "/match/" + id2 + "/",
      status: status2(clock + " " + result, classes),
      home_score: score3 ? +score3[1] : null,
      away_score: score3 ? +score3[2] : null,
      raw: { league_label: heading, uk_day: day3, schedule_note: clock, result, status: classes }
    };
    for (let set = 1; set <= 5; set++) row["home_set" + set] = row["away_set" + set] = null;
    matches2.push(row);
  }
  return matches2;
}
async function detail(get, row) {
  const $ = load8(await get(row.url));
  if ($("body").attr("data-match-id") !== row.id) throw Error("Wrong Flashscore match " + row.id);
  const info = $("#main > .detail");
  const when = info.toArray().map((n) => $(n).text().trim()).find((v) => /^\d\d\.\d\d\.\d{4} \d\d:\d\d$/.test(v));
  if (when) {
    const [date, clock] = when.split(" ");
    if (date.split(".").reverse().join("-") !== row.raw.uk_day) throw Error("Wrong Flashscore match day");
    row.start = stamp(row.raw.uk_day, clock);
  }
  const score3 = info.first().find("b").text().trim().match(/^(\d+)-(\d+)$/);
  if (score3) {
    row.home_score = +score3[1];
    row.away_score = +score3[2];
    if (/finished/i.test(info.eq(1).text())) row.status = "finished";
  }
  $("#detail-tab-content h4").each((_, el) => {
    const m = $(el).text().trim().match(/^Set ([1-5]):\s*(\d+)-(\d+)$/);
    if (m) {
      row["home_set" + m[1]] = +m[2];
      row["away_set" + m[1]] = +m[3];
    }
  });
}
var collect = async (get, first, last, previous) => {
  const today = ukTime(Date.now()).slice(0, 10);
  const origin = Date.parse(today);
  const begin = (Date.parse(first) - origin) / dayMs2 - 1;
  const end = Math.min(7, (Date.parse(last) - origin) / dayMs2);
  if (!Number.isInteger(begin) || !Number.isInteger(end) || first > last || begin < -1 || begin > end) {
    throw Error("Flashscore UK supports the current week only");
  }
  const dates = Array.from({ length: end - begin + 1 }, (_, i) => begin + i);
  const map = /* @__PURE__ */ new Map();
  for (let i = 0; i < dates.length; i += 3) {
    const groups2 = await Promise.all(dates.slice(i, i + 3).map(async (offset) => {
      const url2 = base2 + (offset === 0 ? "" : "?d=" + offset);
      return parseDay(await get(url2), isoDay2(origin + offset * dayMs2), offset);
    }));
    for (const row of groups2.flat()) map.set(row.id, row);
  }
  if (ukTime(Date.now()).slice(0, 10) !== today) throw Error("Flashscore UK day changed during refresh");
  const prior = new Map(previous.map((row) => [String(row.id), row]));
  const pending = [];
  const inRange2 = (row) => {
    const date = row.start.length > 10 ? isoDay2(Date.parse(row.start) + 7 * 36e5) : row.start;
    return first <= date && date <= last;
  };
  for (const row of map.values()) {
    const old = prior.get(row.id);
    if (row.start.length === 10 && old?.start?.startsWith(row.start + "T")) row.start = old.start;
    if (row.status === "finished" && old?.status === "finished" && old.home_set1 != null && old.home_score === row.home_score && old.away_score === row.away_score) {
      for (let n = 1; n <= 5; n++) {
        row["home_set" + n] = old["home_set" + n];
        row["away_set" + n] = old["away_set" + n];
      }
    } else if (row.status === "live" || row.status === "finished" && inRange2(row)) {
      pending.push(row);
    }
  }
  const priority2 = (row) => row.start.length === 10 ? 2 : Number(row.status === "live");
  pending.sort((a, b) => priority2(b) - priority2(a));
  for (const row of pending.slice(0, 5)) {
    try {
      await detail(get, row);
    } catch {
      row.raw.detail_note = "ดึงข้อมูลคะแนนรายเซตไม่ได้";
    }
  }
  for (const row of map.values()) {
    if (row.start.length === 10) row.raw.time_note = "เวลาเริ่มไม่ปรากฏ ใช้วันที่ตามปฏิทินสหราชอาณาจักร";
  }
  return [...map.values()].filter(inRange2);
};
var flash = { flash: collect };

// worker/schema.json
var schema_default = {
  sources: [
    {
      key: "th_domestic",
      label: "วอลเลย์บอลไทยแลนด์ลีก",
      url: "https://vtl.in.th/vtl2027/match-schedule"
    },
    {
      key: "fivb",
      label: "FIVB · Volleyball Information System",
      url: "https://www.fivb.org/VisSDK/VisWebService/GetVolleyMatchList.html"
    },
    {
      key: "world",
      label: "365Scores · Volleyball",
      url: "https://www.365scores.com/volleyball"
    },
    {
      key: "flash",
      label: "Flashscore · Volleyball",
      url: "https://m.flashscore.co.uk/volleyball/"
    },
    {
      key: "jp_w",
      label: "SV.LEAGUE Women",
      url: "https://www.svleague.jp/en/match/sv/women/"
    },
    {
      key: "jp_m",
      label: "SV.LEAGUE Men",
      url: "https://www.svleague.jp/en/match/sv/men/"
    },
    {
      key: "it_w",
      label: "Lega Volley Femminile",
      url: "https://www.legavolleyfemminile.it/calendario/"
    },
    {
      key: "it_m",
      label: "Lega Pallavolo Serie A",
      url: "https://www.legavolley.it/calendario/"
    },
    {
      key: "pl_m",
      label: "PlusLiga",
      url: "https://www.plusliga.pl/games.html"
    },
    {
      key: "pl_cup",
      label: "TAURON Puchar Polski Mężczyzn",
      url: "https://www.tauronliga.pl/ppcup/nocookies/1.html"
    },
    {
      key: "kr_w",
      label: "KOVO V-League Women",
      url: "https://kovo.co.kr/games/v-leagues/schedules"
    },
    {
      key: "kr_m",
      label: "KOVO V-League Men",
      url: "https://kovo.co.kr/games/v-leagues/schedules"
    }
  ],
  columns: [
    "date",
    "time",
    "country",
    "league",
    "gender",
    "round",
    "home",
    "away",
    "status",
    "home_score",
    "away_score",
    "home_set1",
    "away_set1",
    "home_set2",
    "away_set2",
    "home_set3",
    "away_set3",
    "home_set4",
    "away_set4",
    "home_set5",
    "away_set5",
    "venue",
    "season",
    "start",
    "url",
    "home_logo",
    "away_logo",
    "source",
    "id",
    "key",
    "fetched_at",
    "stale",
    "raw.acode",
    "raw.aname",
    "raw.as1point",
    "raw.as2point",
    "raw.as3point",
    "raw.as4point",
    "raw.as5point",
    "raw.asname",
    "raw.aspoint",
    "raw.awayEmblemUrl",
    "raw.away_note",
    "raw.away_short",
    "raw.away_url",
    "raw.broadcasts",
    "raw.calendar_url",
    "raw.city",
    "raw.conference",
    "raw.gdate",
    "raw.gender",
    "raw.getime",
    "raw.gnum",
    "raw.gpart",
    "raw.gsintendence",
    "raw.gstime",
    "raw.gtv",
    "raw.hcode",
    "raw.hname",
    "raw.homeEmblemUrl",
    "raw.home_note",
    "raw.home_short",
    "raw.home_url",
    "raw.hs1point",
    "raw.hs2point",
    "raw.hs3point",
    "raw.hs4point",
    "raw.hs5point",
    "raw.hsname",
    "raw.hspoint",
    "raw.leagueCode",
    "raw.leagueName",
    "raw.links",
    "raw.live_url",
    "raw.match_number",
    "raw.note",
    "raw.phase",
    "raw.phase_round",
    "raw.place",
    "raw.rank",
    "raw.referee",
    "raw.referees",
    "raw.result",
    "raw.round",
    "raw.roundName",
    "raw.round_url",
    "raw.rsintendence",
    "raw.s1Ptime",
    "raw.s2Ptime",
    "raw.s3Ptime",
    "raw.s4Ptime",
    "raw.s5Ptime",
    "raw.schedule_note",
    "raw.score",
    "raw.seasonCode",
    "raw.seasonName",
    "raw.spectators",
    "raw.sptime",
    "raw.stage",
    "raw.status",
    "raw.subreferee",
    "raw.team_ids",
    "raw.ticket_url",
    "raw.video",
    "raw.weather",
    "raw.competition",
    "raw.region",
    "raw.national_team",
    "raw.thai_national",
    "raw.id",
    "raw.sportId",
    "raw.competitionId",
    "raw.seasonNum",
    "raw.stageNum",
    "raw.competitionDisplayName",
    "raw.startTime",
    "raw.statusGroup",
    "raw.statusText",
    "raw.shortStatusText",
    "raw.gameTimeAndStatusDisplayType",
    "raw.justEnded",
    "raw.gameTime",
    "raw.gameTimeDisplay",
    "raw.hasTVNetworks",
    "raw.homeCompetitor.id",
    "raw.homeCompetitor.countryId",
    "raw.homeCompetitor.sportId",
    "raw.homeCompetitor.name",
    "raw.homeCompetitor.symbolicName",
    "raw.homeCompetitor.score",
    "raw.homeCompetitor.isQualified",
    "raw.homeCompetitor.toQualify",
    "raw.homeCompetitor.isWinner",
    "raw.homeCompetitor.nameForURL",
    "raw.homeCompetitor.type",
    "raw.homeCompetitor.popularityRank",
    "raw.homeCompetitor.imageVersion",
    "raw.homeCompetitor.color",
    "raw.homeCompetitor.mainCompetitionId",
    "raw.homeCompetitor.hasTransfers",
    "raw.homeCompetitor.competitorNum",
    "raw.homeCompetitor.hideOnSearch",
    "raw.homeCompetitor.hideOnCatalog",
    "raw.homeCompetitor.gender",
    "raw.awayCompetitor.id",
    "raw.awayCompetitor.countryId",
    "raw.awayCompetitor.sportId",
    "raw.awayCompetitor.name",
    "raw.awayCompetitor.symbolicName",
    "raw.awayCompetitor.score",
    "raw.awayCompetitor.isQualified",
    "raw.awayCompetitor.toQualify",
    "raw.awayCompetitor.isWinner",
    "raw.awayCompetitor.nameForURL",
    "raw.awayCompetitor.type",
    "raw.awayCompetitor.popularityRank",
    "raw.awayCompetitor.imageVersion",
    "raw.awayCompetitor.color",
    "raw.awayCompetitor.mainCompetitionId",
    "raw.awayCompetitor.hasTransfers",
    "raw.awayCompetitor.competitorNum",
    "raw.awayCompetitor.hideOnSearch",
    "raw.awayCompetitor.hideOnCatalog",
    "raw.awayCompetitor.gender",
    "raw.isHomeAwayInverted",
    "raw.hasStandings",
    "raw.standingsName",
    "raw.hasBrackets",
    "raw.hasPreviousMeetings",
    "raw.hasRecentMatches",
    "raw.hasBets",
    "raw.winner",
    "raw.homeAwayTeamOrder",
    "raw.hasPointByPoint",
    "raw.hasVideo",
    "raw.stages",
    "raw.venue",
    "raw.homeCompetitor.createdAt",
    "raw.round_name",
    "raw.No",
    "raw.NoTournament",
    "raw.NoInTournament",
    "raw.NoPool",
    "raw.NoPoolRound",
    "raw.DateLocal",
    "raw.TimeLocal",
    "raw.DateTimeLocal",
    "raw.DateTimeUtc",
    "raw.BeginDateTimeUtc",
    "raw.EndDateTimeUtc",
    "raw.City",
    "raw.CountryCode",
    "raw.CountryName",
    "raw.Hall",
    "raw.Format",
    "raw.ScheduleInfo",
    "raw.Status",
    "raw.StatusText",
    "raw.MatchPointsA",
    "raw.MatchPointsB",
    "raw.MatchResultText",
    "raw.SetsResultsText",
    "raw.NbSets",
    "raw.ResultType",
    "raw.ResultTypeText",
    "raw.NoTeamA",
    "raw.TeamACode",
    "raw.TeamAName",
    "raw.TeamAText",
    "raw.TeamACalculatedCode",
    "raw.TeamACalculatedName",
    "raw.TeamAShirtColor",
    "raw.TeamALiberoUniformColor",
    "raw.NoTeamB",
    "raw.TeamBCode",
    "raw.TeamBName",
    "raw.TeamBText",
    "raw.TeamBCalculatedCode",
    "raw.TeamBCalculatedName",
    "raw.TeamBShirtColor",
    "raw.TeamBLiberoUniformColor",
    "raw.PointsTeamASet1",
    "raw.PointsTeamBSet1",
    "raw.DurationSet1",
    "raw.PointsTeamASet2",
    "raw.PointsTeamBSet2",
    "raw.DurationSet2",
    "raw.PointsTeamASet3",
    "raw.PointsTeamBSet3",
    "raw.DurationSet3",
    "raw.PointsTeamASet4",
    "raw.PointsTeamBSet4",
    "raw.DurationSet4",
    "raw.PointsTeamASet5",
    "raw.PointsTeamBSet5",
    "raw.DurationSet5",
    "raw.PointsTeamASet6",
    "raw.PointsTeamBSet6",
    "raw.DurationSet6",
    "raw.PointsTeamASet7",
    "raw.PointsTeamBSet7",
    "raw.DurationSet7",
    "raw.NoReferee1",
    "raw.NoReferee2",
    "raw.NoRefereeChallenge",
    "raw.NoRefereeDelegate",
    "raw.Referee1Name",
    "raw.Referee2Name",
    "raw.Referee1FederationCode",
    "raw.Referee2FederationCode",
    "raw.DurationTotal",
    "raw.FullDuration",
    "raw.NbSpectators",
    "raw.NoDocumentP2",
    "raw.WinnerRank",
    "raw.LoserRank",
    "raw.IsFreeEntrance",
    "raw.BuyTicketsUrl",
    "raw.HasLiveData",
    "raw.LiveScoreFromScoresheet",
    "raw.LiveStreamUri",
    "raw.Version",
    "raw.Tournament",
    "raw.Pool",
    "raw.roundNum",
    "raw.showCountdown",
    "raw.awayCompetitor.createdAt",
    "raw.stageName",
    "raw.awayCompetitor.longName",
    "raw.homeCompetitor.longName",
    "raw.league_label",
    "raw.uk_day",
    "raw.groupNum",
    "raw.homeCompetitor.shortName",
    "raw.groupName",
    "raw.homeCompetitor.seriesScore",
    "raw.awayCompetitor.shortName",
    "raw.awayCompetitor.seriesScore",
    "raw.competitionGroupByName",
    "raw.awayCompetitor.awayColor",
    "raw.winDescription",
    "raw.homeCompetitor.awayColor",
    "raw.time_note"
  ]
};

// worker/engine.ts
var adapters = { ...asia, ...europe, ...thai2, ...national, ...world, ...flash, ...extra };
var specs = schema_default.sources.map(({ key: key2, label: label3, url: url2 }) => ({ key: key2, label: label3, url: url2 }));
specs.push(
  { key: "ru_lower", label: "รัสเซีย · ลีก A, B และเยาวชน", url: "https://volley.ru/calendar/" },
  { key: "eng_nvl", label: "อังกฤษ · NVL, ซูเปอร์ลีก, ถ้วยและเยาวชน", url: "https://competitions.volleyzone.co.uk/fixture-and-results/nvl/" }
);
var allowed = /* @__PURE__ */ new Set([
  "volley.ru",
  "competitions.volleyzone.co.uk",
  "www.fivb.org",
  "vtl.in.th",
  "webws.365scores.com",
  "m.flashscore.co.uk",
  "www.flashscore.co.uk",
  "www.svleague.jp",
  "user-api.kovo.co.kr",
  "www.plusliga.pl",
  "www.tauronliga.pl",
  "www.legavolley.it",
  "www.legavolleyfemminile.it"
]);
var stamp2 = (ms = Date.now()) => new Date(ms + 7 * 36e5).toISOString().slice(0, 19) + "+07:00";
var now = () => stamp2().slice(0, 10);
var lastDay = (day3, n) => new Date(Date.parse(day3) + n * 864e5).toISOString().slice(0, 10);
var publishedColumns = [...schema_default.columns, ...[
  "calendar",
  "local_day",
  "watch_url",
  "live_checked_at",
  "detail_checked_at",
  "detail_url",
  "hasBetsTeaser",
  "hasFieldPositions",
  "lineupsStatus",
  "lineupsStatusText",
  "official_fetched_at",
  "calendar_backup",
  "backup_id",
  "backup_url",
  "backup_checked_at",
  "season_evidence",
  "time_checked_at",
  "time_conflict",
  "league_path",
  "calendar_status",
  "time_basis",
  "club_evidence_date",
  "club_checked_at",
  "club_conflict",
  "home_flash_id",
  "away_flash_id",
  "team_note",
  "results_url",
  "primary_issue",
  "time_source"
].map((k) => "raw." + k)];
var fields = schema_default.columns.filter((k) => !k.startsWith("raw."));
var states2 = /* @__PURE__ */ new Set(["live", "scheduled", "finished", "postponed", "cancelled", "unknown"]);
var headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer" };
var send = (obj, status3 = 200) => Response.json(obj, { headers, status: status3 });
var clubFeeds = /* @__PURE__ */ new Set([
  "https://raw.githubusercontent.com/peppemon/malory-fixtures/main/Fixtures_2026_27.csv",
  "https://vcenergostroy.ru/"
]);
async function requestCalendar(url2) {
  const remote = new URL(url2);
  if (remote.protocol !== "https:" || !allowed.has(remote.hostname) && !clubFeeds.has(url2)) throw Error("Unexpected calendar host");
  const response = await fetch(url2, { headers: { "User-Agent": "VolleyballDaily/1.0 (public schedule reader)" }, signal: AbortSignal.timeout(remote.hostname === "webws.365scores.com" ? 18e3 : 12e3) });
  if (!response.ok) {
    await response.body?.cancel();
    throw Error(remote.hostname + " HTTP " + response.status);
  }
  const body = await response.text();
  if (body.length > 1e7) throw Error("Unexpected response size");
  return body;
}
function normalize(row, source2, instant2) {
  if (!row.id || !row.home || !row.away || !row.league || !row.url || !states2.has(row.status)) throw Error("Incomplete record");
  const hasClock = row.start?.length > 10;
  if (hasClock && !/(Z|[+-]\d\d:\d\d)$/.test(row.start)) throw Error("Missing timezone");
  const local3 = hasClock ? stamp2(Date.parse(row.start)) : row.start;
  if (!/^\d{4}-\d{2}-\d{2}/.test(local3)) throw Error("Invalid match date");
  const normalized = Object.fromEntries(fields.map((k) => [k, row[k] ?? null]));
  return {
    ...normalized,
    ...row,
    source: source2,
    key: source2 + ":" + row.id,
    id: String(row.id),
    raw: row.raw || {},
    fetched_at: instant2,
    stale: false,
    date: local3.slice(0, 10),
    time: hasClock ? local3.slice(11, 16) : null
  };
}
async function download(code, first, end, older) {
  if (!Object.hasOwn(adapters, code)) throw Error("Invalid feed");
  let requests = 0;
  const started = Date.now();
  const queue = [];
  let active = 0;
  async function fetchOne(url2) {
    if (++requests > 47 || Date.now() - started > 15e4) throw Error("Feed request budget exhausted");
    if (active >= 5) await new Promise((resolve) => queue.push(resolve));
    active++;
    try {
      return await requestCalendar(url2);
    } finally {
      active--;
      queue.shift()?.();
    }
  }
  if (code === "world") {
    const failedDays = [];
    const rows = await world.world(fetchOne, first, end, older, failedDays);
    if (failedDays.length) return { rows, failedDays };
    return rows;
  }
  return adapters[code](fetchOne, first, end, older);
}
async function collect2(previous, days = 30, readSource = download, first = now()) {
  const end = lastDay(first, days);
  const activeSpecs = specs;
  const parts = [];
  async function fetchPart(spec) {
    const code = spec.key;
    const archive = previous;
    const older = archive.matches.filter((m) => m.source === code);
    try {
      const reply = await readSource(code, first, end, older);
      const partial = code === "world" && !Array.isArray(reply);
      const leagues = code === "flash" && !Array.isArray(reply);
      const rows = partial || leagues ? reply.rows : reply;
      const unavailable = new Set(leagues ? reply.failedCalendars : []);
      const degraded = leagues && (unavailable.size > 0 || reply.weekUnavailable);
      const failed = new Set(partial ? reply.failedDays : []);
      if (partial && (!failed.size || [...failed].some((d) => d < first || d > end))) throw Error("Invalid calendar gap");
      const seen = /* @__PURE__ */ new Map(), fetched_at = stamp2();
      for (const row of rows) {
        const m = normalize(row, code, fetched_at);
        if (m.date < first || m.date > end) continue;
        if (seen.has(m.key) && JSON.stringify(seen.get(m.key)) !== JSON.stringify(m)) throw Error("Duplicate match identifier");
        seen.set(m.key, m);
      }
      let staleCount = 0;
      if (failed.size || degraded) for (const m of older) {
        const path = m.raw?.league_path;
        const lostCalendar = degraded && (path ? unavailable.has(path) : reply.weekUnavailable);
        if ((failed.has(m.date) || lostCalendar) && m.date >= first && m.date <= end && !seen.has(m.key)) {
          seen.set(m.key, { ...m, stale: true });
          staleCount++;
        }
      }
      const verified = [...seen.values()];
      const backupCount = code === "it_m" ? verified.filter((m) => m.raw.calendar_backup === "FIVB VIS").length : 0;
      return { rows: verified, source: {
        ...spec,
        count: seen.size,
        error: failed.size || degraded ? "Partial calendar" : null,
        fetched_at,
        ...leagues ? { calendarCount: reply.calendarCount, failedCalendars: [...unavailable], weekUnavailable: reply.weekUnavailable, staleCount } : {},
        ...failed.size ? { failedDays: [...failed], staleCount } : {},
        ...backupCount ? { backupCount, backupProvider: "FIVB VIS", primaryUnavailable: true, staleCount: 0 } : {}
      } };
    } catch (e) {
      const rows = older.filter((m) => first <= m.date && m.date <= end).map((m) => ({ ...m, stale: true }));
      const old = archive.sources.find((s) => s.key === code);
      return { rows, source: { ...spec, error: String(e.message || e).slice(0, 160), count: rows.length, fetched_at: old?.fetched_at || null } };
    }
  }
  for (let i = 0; i < activeSpecs.length; i += 4) {
    parts.push(...await Promise.all(activeSpecs.slice(i, i + 4).map(fetchPart)));
  }
  reconcile(parts);
  reconcileLeagues(parts);
  const matches2 = parts.flatMap((p) => p.rows).sort((a, b) => [a.date, a.time || "99:99", a.league, a.key].join("|").localeCompare([b.date, b.time || "99:99", b.league, b.key].join("|")));
  const columns = /* @__PURE__ */ new Set([...schema_default.columns, ...previous.columns]);
  for (const m of matches2) for (const k of Object.keys(m.raw)) columns.add("raw." + k);
  return { today: first, end, days, updated: stamp2(), timezone: "Asia/Bangkok", sources: parts.map((v) => v.source), columns: [...columns], matches: matches2 };
}
function subset(data, scope, q) {
  const days = Number(q.get("days") || data.days);
  if (!(days === data.days || [7, 14, 30].includes(days)) || days > data.days) return null;
  if (days !== data.days) {
    const end = lastDay(data.today, days);
    const matches3 = data.matches.filter((m) => m.date <= end);
    data = { ...data, end, days, matches: matches3, sources: data.sources.map((s) => ({ ...s, count: matches3.filter((m) => m.source === s.key).length })) };
  }
  const category = q.get("category") || "all", gender = q.get("gender"), country = q.get("country"), league3 = q.get("league");
  if (!["all", "league_th", "national_th"].includes(category) || gender && !["F", "M"].includes(gender)) return null;
  if (scope === "all" && category === "all" && !gender && !country && !league3) return data;
  const day3 = scope === "today" ? data.today : scope;
  if (scope !== "all" && scope !== "future" && (!/^\d{4}-\d{2}-\d{2}$/.test(day3) || day3 < data.today || day3 > data.end)) return null;
  const matches2 = data.matches.filter((m) => (scope === "all" || (scope === "future" ? m.date > data.today : m.date === day3)) && (category === "all" || (category === "league_th" ? m.source === "th_domestic" : m.raw.thai_national === true)) && (!country || m.country === country) && (!gender || m.gender === gender) && (!league3 || [m.source, m.country, m.league, m.gender].join("|") === league3));
  const sources = data.sources.map((s) => ({ ...s, count: matches2.filter((m) => m.source === s.key).length }));
  return { ...data, scope, sources, matches: matches2 };
}
function csv(data) {
  const cell = (v) => {
    let s = v == null ? "" : typeof v === "object" ? JSON.stringify(v) : String(v);
    if (typeof v === "string" && /^\s*[=+\-@]/.test(s)) s = "'" + s;
    return /[",\r\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s;
  };
  const lines = data.matches.map((m) => data.columns.map((k) => cell(k.startsWith("raw.") ? m.raw[k.slice(4)] : m[k])).join(","));
  return "\uFEFF" + [data.columns.map(cell).join(","), ...lines, ""].join("\r\n");
}

// worker/thaiPublic.ts
var minute = 6e4;
var teamCode = (m) => m.gender === "M" ? "VBTM" : "VBTW";
var source = "https://vtl.in.th";
var seasonUrl = (year) => source + "/vtl" + year + "/match-schedule";
var title2 = (year) => String(Number(year) - 1) + "/" + year.slice(-2);
var vtlCodes = ["VBTM", "VBTW"];
var thaiDay = (ms) => new Date(ms + 252e5).toISOString().slice(0, 10);
function publicMatch(m, year) {
  const n = m.raw?.match_number, code = teamCode(m), date = m.start?.slice(0, 10);
  if (!/^\d{4}$/.test(year) || m.season !== year || !/^[1-9]\d{0,4}$/.test(n) || m.id !== year + "-" + n || m.country !== "Thailand" || !["M", "F"].includes(m.gender) || !m.home || !m.away || m.home === m.away || !["scheduled", "live", "finished"].includes(m.status) || !/^\d{4}-\d\d-\d\d$/.test(date) || new Date(date).toISOString().slice(0, 10) !== date || !m.url?.startsWith(source + "/vtl" + year + "/match-centre/" + n + "-") || !/^[\w-]+$/.test(m.url.split("/").pop()) || ![m.home, m.away, m.venue || "", m.round || ""].every((v) => typeof v === "string" && v.length <= 300 && !/[<>]/.test(v))) throw Error("Invalid league fixture");
  const utc = m.start.length === 10 ? null : new Date(m.start).toISOString();
  if (utc && thaiDay(Date.parse(utc)) !== date) throw Error("VTL kickoff not on match date");
  const final = m.status === "finished", live = m.status === "live";
  const wins = [m.home_score, m.away_score];
  if ((final || live) && (!wins.every((v) => Number.isInteger(v) && v >= 0 && v <= 3) || final && (Math.max(...wins) !== 3 || wins[0] === wins[1]))) throw Error("Invalid VTL score");
  const periods = final ? completeSets(m) : [];
  if (final && periods.length && periods.some(([x, y], i) => Math.max(x, y) !== Math.max(i === 4 ? 15 : 25, Math.min(x, y) + 2))) periods.length = 0;
  return {
    id: code + "/" + year + "/" + n,
    code,
    season: year,
    eventRef: code + ":" + n,
    date,
    utc,
    home: m.home,
    away: m.away,
    ft: final ? wins : null,
    live: live ? wins : null,
    ...periods.length ? { periods } : {},
    stage: m.round || null,
    stadium: m.venue || null,
    source: m.url,
    provider: "VTL"
  };
}
function publicSeason(fixtures, checkedAt, previous) {
  const year = fixtures[0]?.season;
  if (!fixtures.length || fixtures.length > 600) throw Error("Invalid public calendar size");
  const rows = fixtures.map((m) => publicMatch(m, year));
  rows.sort((a, b) => a.date.localeCompare(b.date) || (a.utc || "~").localeCompare(b.utc || "~"));
  if (rows.length !== new Set(rows.map((m) => m.eventRef.split(":")[1])).size) throw Error("Duplicate league fixture");
  for (const prior of previous?.rows || []) {
    if (prior.season !== year || !prior.ft) continue;
    const r = rows.find((m) => m.id === prior.id);
    if (!r || !r.ft || r.home !== prior.home || r.away !== prior.away) throw Error("Incomplete season calendar");
    if (!r.periods && prior.periods && r.ft.join() === prior.ft.join() && r.utc === prior.utc) r.periods = prior.periods;
  }
  const leagues = {};
  for (const code of vtlCodes) {
    const games = rows.filter((m) => m.code === code);
    if (!games.length) continue;
    const men2 = code === "VBTM";
    const teams = [...new Set(games.flatMap((m) => [m.home, m.away]))].sort();
    const season2 = {
      label: title2(year),
      first: games[0].date,
      last: games.at(-1).date,
      played: games.filter((m) => m.ft).length,
      total: games.length,
      teams,
      timed: games.filter((m) => m.utc).length,
      rosters: 0,
      stats: 0,
      ranked: 0,
      priced: 0,
      timelines: 0,
      profiles: 0
    };
    leagues[code] = {
      id: code,
      sport: "VB",
      country: "Thailand",
      continent: "Asia",
      kind: "League",
      level: "1",
      gender: men2 ? "Men" : "Women",
      name: "ไทยแลนด์ลีก " + (men2 ? "ชาย" : "หญิง"),
      seasons: { [year]: season2 },
      partial: true
    };
  }
  return { season: year, checkedAt, source: seasonUrl(year), leagues, rows };
}
var PublicThaiFeed = class {
  ctx;
  loading;
  current;
  constructor(ctx) {
    this.ctx = ctx;
  }
  async update() {
    const store = this.ctx.storage;
    if (!this.current) {
      const bytes = await store.get("vtl_public_v1");
      if (bytes) this.current = await new Response(new Response(bytes).body.pipeThrough(new DecompressionStream("gzip"))).json();
    }
    const stamp3 = Date.now();
    if (this.current && stamp3 - Date.parse(this.current.checkedAt) < 9 * minute) return this.current;
    if ((await store.get("vtl_retry") || 0) > stamp3) return this.current ? { ...this.current, stale: true } : null;
    try {
      const today = now();
      const season2 = Number(today.slice(0, 4)) + Number(today.slice(5, 7) >= "07");
      const first = season2 - 1 + "-07-01", last = season2 + "-06-30";
      const fixtures = await download("th_domestic", first, last, []);
      const data = publicSeason(fixtures, (/* @__PURE__ */ new Date()).toISOString(), this.current);
      const stream = new Response(JSON.stringify(data)).body.pipeThrough(new CompressionStream("gzip"));
      const compressed = await new Response(stream).arrayBuffer();
      if (compressed.byteLength > 12e4) throw Error("Public season too large");
      await store.put("vtl_public_v1", compressed);
      this.current = data;
    } catch {
      await store.put("vtl_retry", Date.now() + 5 * minute);
      if (this.current) this.current = { ...this.current, stale: true };
    }
    return this.current;
  }
  async read() {
    this.loading ??= this.update().finally(() => {
      this.loading = void 0;
    });
    const data = await this.loading;
    if (!data) return send({ error: "thai_calendar_unavailable" }, 503);
    const elapsed = Date.now() - Date.parse(data.checkedAt);
    const rows = elapsed < 10 * minute ? data.rows : data.rows.map((r) => r.live ? { ...r, live: null } : r);
    return send({ ...data, rows, stale: !!data.stale || elapsed > 20 * minute });
  }
};
async function publicData(env) {
  const res = await env.FEEDS.getByName("public-vtl-calendar").fetch("https://internal/public-vtl");
  if (!res.ok) {
    await res.body?.cancel();
    return null;
  }
  return res.json();
}
async function refreshPublicThai(env) {
  if (!await publicData(env)) throw Error("VTL schedule unavailable");
}
async function publicThaiApi(url2, env, base3) {
  const path = url2.pathname;
  const direct2 = path === "/api/volleyball/thailand";
  const season2 = path.match(/^\/api\/(league|details)\/(VBTM|VBTW)\/(\d{4})$/);
  const day3 = path.match(/^\/api\/(day|center-state)\/VB\/(\d{4}-\d\d-\d\d)$/);
  const catalog = path === "/api/catalog/VB";
  if (!direct2 && !season2 && !day3 && !catalog) return base3();
  const [data, res] = await Promise.all([publicData(env).catch(() => null), direct2 || season2 ? null : base3()]);
  if (!data) return res || send({ error: "thai_calendar_unavailable" }, 503);
  if (direct2) return send(data);
  if (season2) {
    const [, kind, code, year] = season2;
    if (!data.leagues[code]?.seasons[year]) return send({ error: "not_found" }, 404);
    const rows = data.rows.filter((r) => r.code === code);
    const info = { checked: data.checkedAt, stale: data.stale, source: data.source };
    if (kind === "details") return send({ ...info, books: {}, games: Object.fromEntries(rows.map((m) => [m.id, m])) });
    return send({ ...info, asOf: data.checkedAt, label: title2(year), season: year, code, rows, clubs: {} });
  }
  if (!res?.ok) return res;
  const out = await res.json();
  if (catalog) {
    for (const [code, item] of Object.entries(data.leagues)) {
      if (out.leagues[code]) continue;
      out.leagues[code] = item;
      const { seasons, ...meta } = item;
      if (Array.isArray(out.registry)) out.registry.push({ ...meta, code });
    }
    out.countryLabels = { ...out.countryLabels, Thailand: "ไทย" };
  } else if (day3) {
    const selected = data.rows.filter((m) => m.date === day3[2]);
    const leagues = Object.fromEntries([...new Set(selected.map((m) => m.code))].map((code) => [code, data.leagues[code]]));
    const dates = {};
    for (const m of data.rows) if (!m.ft) dates[m.date] = (dates[m.date] || 0) + 1;
    out.vtl = { rows: selected, leagues, dates, stale: data.stale, checkedAt: data.checkedAt, source: data.source };
    if (day3[1] === "day") {
      out.leagues = { ...out.leagues, ...leagues };
      const known3 = new Set(out.rows.map((m) => m.id));
      out.rows.push(...selected.filter((m) => !known3.has(m.id)));
      out.rows.sort((a, b) => Number(!!b.live) - Number(!!a.live) || (a.utc || "~").localeCompare(b.utc || "~"));
    }
  }
  return send(out);
}

// worker/details.ts
function signature(m) {
  const ids = ["competitionId", "homeCompetitor.id", "awayCompetitor.id"].map((k) => m.raw?.[k]);
  if (!ids.every((id2) => Number.isSafeInteger(id2) && id2 > 0)) return null;
  return [m.date, ...ids, m.home_score, m.away_score].join("/");
}
function toSaved(m) {
  if (m.source !== "world" || !finished(m)) return null;
  const sets = completeSets(m), sig = signature(m);
  if (!sig || !sets.length) return null;
  return { key: m.key, day: m.date, sig, sets };
}
function withSaved(m, saved) {
  if (m.source !== "world" || !saved.has(m.key) || !finished(m) || completeSets(m).length) return m;
  const record = saved.get(m.key);
  if (record.sig !== signature(m)) return m;
  const updated = { ...m };
  for (const [i, [h, a]] of record.sets.entries()) {
    updated["home_set" + (i + 1)] = h;
    updated["away_set" + (i + 1)] = a;
  }
  return completeSets(updated).length ? updated : m;
}
async function lookup(get, m) {
  if (m.source !== "world" || !finished(m) || completeSets(m).length || !/^\d+$/.test(m.id) || !signature(m)) return null;
  const url2 = "https://webws.365scores.com/web/game/?gameId=" + m.id + "&langId=1&timezoneName=Asia%2FBangkok";
  const game = JSON.parse(await get(url2)).game;
  if (String(game?.id) !== String(m.id) || game.statusGroup !== 4 || game.sportId !== 8 || game.competitionId !== m.raw.competitionId || game.homeCompetitor?.id !== m.raw["homeCompetitor.id"] || game.awayCompetitor?.id !== m.raw["awayCompetitor.id"] || game.homeCompetitor.score !== m.home_score || game.awayCompetitor.score !== m.away_score || Date.parse(m.start) !== Date.parse(game.startTime)) return null;
  const found = { ...m };
  for (let i = 1; i <= 5; i++) found["home_set" + i] = found["away_set" + i] = null;
  for (const s of game.stages || []) {
    const n = s.shortName?.match(/^S([1-5])$/)?.[1];
    if (!n) continue;
    found["home_set" + n] = s.homeCompetitorScore;
    found["away_set" + n] = s.awayCompetitorScore;
  }
  return toSaved(found);
}

// worker/automation.ts
var minute2 = 6e4;
var hour = 60 * minute2;
var dayMs3 = 24 * hour;
var cadence = 10 * minute2;
var batchSize = 16;
var detailCadence = 55e3;
var rawKeys = ["competitionId", "seasonNum", "homeCompetitor.id", "awayCompetitor.id", "sportId"];
var genderKeys = ["homeCompetitor.gender", "awayCompetitor.gender"];
var rawAllowed = ["venue_capacity", "attendance", "home_roster_count", "away_roster_count", "referees", "broadcasts", "hasLineups", "hasStats", "hasPointByPoint"];
var jobColumns = [
  "detail_checked_at",
  "detail_status",
  "detail_source",
  "auto_fields",
  "season_source",
  "round_source",
  ...rawAllowed.map((k) => "raw." + k),
  "raw.gender_evidence"
];
var blank = (x) => x == null || x === "" || Array.isArray(x) && !x.length;
var genderVersion = "|gender-v1";
var identity = (m) => [m.start, m.status, m.home_score, m.away_score, ...rawKeys.map((k) => m.raw?.[k])].join("|");
var signature2 = (m) => identity(m) + (blank(m.gender) || m.raw?.gender_evidence?.basis === "game_detail" ? genderVersion : "");
var matches = (m, sig) => sig === signature2(m) || !blank(m.gender) && sig === identity(m) + genderVersion;
function task(m) {
  const raw = Object.fromEntries([...rawKeys, ...genderKeys].map((k) => [k, m.raw[k]]));
  return {
    source: "world",
    id: m.id,
    key: m.key,
    date: m.date,
    start: m.start,
    time: m.time,
    status: m.status,
    gender: m.gender,
    home_score: m.home_score,
    away_score: m.away_score,
    home: m.home,
    away: m.away,
    raw
  };
}
function withDetailGender(m, patch) {
  if (m.source !== "world" || !blank(m.gender) || m.stale || m.raw?.gender_evidence) return m;
  const gender = patch?.fields?.gender, e = patch?.raw?.gender_evidence, raw = m.raw;
  const code = gender === "M" ? 1 : gender === "F" ? 2 : 0;
  if (!code || e?.basis !== "game_detail" || e.source !== "365Scores" || e.genderCode !== code || e.homeGame !== String(m.id) || e.awayGame !== String(m.id) || raw?.sportId !== 8 || ![e.competitionId, e.seasonNum, e.homeId, e.awayId].every((n) => Number.isSafeInteger(n) && n > 0) || e.competitionId !== raw.competitionId || e.seasonNum !== raw.seasonNum || e.homeId === e.awayId || e.homeId !== raw["homeCompetitor.id"] || e.awayId !== raw["awayCompetitor.id"] || genderKeys.some((k) => raw[k] != null && raw[k] !== 0 && raw[k] !== code)) return m;
  return { ...m, gender, raw: { ...raw, gender_evidence: e } };
}
async function classifyFinals(rows, older, read) {
  const old = new Map(older.filter((m) => m.source === "world" && !m.stale && m.raw?.gender_evidence?.basis === "game_detail").map((m) => [m.key, m]));
  const needs = (m) => m.source === "world" && !m.gender && !m.stale && m.status === "finished";
  const result = rows.map((m) => {
    if (!needs(m)) return m;
    const prior = old.get(m.key);
    if (!prior || identity(prior) !== identity(m) || prior.home !== m.home || prior.away !== m.away) return m;
    return withDetailGender(m, { fields: { gender: prior.gender }, raw: prior.raw });
  });
  const pending = result.map((m, i) => needs(m) ? i : -1).filter((i) => i >= 0);
  for (let i = 0; i < Math.min(96, pending.length); i += batchSize) {
    const idx = pending.slice(i, i + batchSize);
    const pack = await read(idx.map((n) => task(result[n])), i / batchSize).catch(() => null);
    if (!Array.isArray(pack?.result)) break;
    for (const n of idx) {
      const row = result[n];
      const hit = pack.result.find((v) => v.key === row.key && v.outcome === "checked");
      if (hit?.detail) result[n] = withDetailGender(row, hit.detail);
    }
    if (pack.throttle) break;
  }
  return result;
}
function priority(m, today) {
  const distance = (Date.parse(m.date) - Date.parse(today)) / dayMs3;
  return -1e4 + 2 * Math.abs(distance) + (distance > 0 ? 1 : 0) - (m.raw?.thai_national ? 500 : 0);
}
async function checkBatch(items, get = requestCalendar) {
  const result = [];
  let throttle = false;
  for (let i = 0; i < Math.min(items.length, batchSize) && !throttle; i += 2) {
    const pair2 = await Promise.all(items.slice(i, i + 2).map(async (m) => {
      try {
        const detail2 = await fetchWorldDetail(get, m);
        return { key: m.key, outcome: detail2 ? "checked" : "mismatch", detail: detail2 };
      } catch (e) {
        throttle ||= /HTTP (?:429|403|503)/.test(e?.message);
        return { key: m.key, outcome: "failed" };
      }
    }));
    result.push(...pair2);
    if (result.length >= 4 && result.every((x) => x.outcome === "failed")) throttle = true;
  }
  return { result, throttle };
}
function enrichDetail(m, detail2, seasonMap) {
  if (m.source !== "world") return m;
  const row = { ...m, raw: { ...m.raw } }, added = [];
  if (m.gender && m.raw.gender_evidence) added.push("gender");
  if (m.season && m.raw.season_evidence) added.push("season");
  const meta = seasonMap.get(m.raw.competitionId + "/" + m.raw.seasonNum);
  const stage = meta?.stages?.[m.raw.stageNum];
  if (meta?.season && !m.season) {
    row.season = meta.season;
    row.season_source = meta.url;
    added.push("season");
  }
  if (stage && !m.round) {
    row.round = stage;
    row.round_source = meta.url;
    added.push("round");
  }
  if (detail2 && matches(m, detail2.sig)) {
    const patch = detail2.patch ? JSON.parse(detail2.patch) : null;
    row.detail_status = detail2.state;
    row.detail_checked_at = detail2.checked ? new Date(detail2.checked).toISOString() : null;
    const link4 = "https://www.365scores.com/volleyball/match/#id=" + m.id;
    row.detail_source = detail2.checked ? m.url || link4 : null;
    if (patch) {
      const restored = withDetailGender(m, patch);
      if (restored !== m) {
        row.gender = restored.gender;
        row.raw.gender_evidence = restored.raw.gender_evidence;
        added.push("gender");
      }
      for (const key2 of ["season", "round", "venue"]) {
        if (blank(row[key2]) && !blank(patch.fields?.[key2])) {
          row[key2] = patch.fields[key2];
          added.push(key2);
          if (key2 !== "venue") row[key2 + "_source"] = row.detail_source;
        }
      }
      for (const key2 of rawAllowed) {
        if (blank(row.raw[key2]) && !blank(patch.raw?.[key2])) {
          row.raw[key2] = patch.raw[key2];
          added.push("raw." + key2);
        }
      }
      if (patch.sets?.length) added.push("set_scores");
    }
  }
  row.auto_fields = added;
  return row;
}
var DetailQueue = class {
  sql;
  constructor(sql) {
    this.sql = sql;
    sql.exec("CREATE TABLE IF NOT EXISTS fixture_details (id TEXT PRIMARY KEY, day TEXT, sig TEXT, body TEXT, state TEXT, checked INTEGER, attempts INTEGER, due INTEGER, patch TEXT)");
    sql.exec("CREATE INDEX IF NOT EXISTS detail_due ON fixture_details(due)");
    sql.exec("CREATE INDEX IF NOT EXISTS detail_day ON fixture_details(day)");
  }
  plan(data, today = now()) {
    const source2 = data.sources.find((s) => s.key === "world");
    if (!source2 || source2.error && !source2.failedDays?.length) return;
    const skipped = new Set(source2.failedDays || []);
    const known3 = /* @__PURE__ */ new Map();
    for (const r of this.sql.exec("SELECT id,day,sig FROM fixture_details WHERE day BETWEEN ? AND ?", data.today, data.end))
      if (!skipped.has(r.day)) known3.set(r.id, r.sig);
    for (const m of data.matches) {
      if (m.source !== "world" || m.stale || skipped.has(m.date) || !["finished", "scheduled"].includes(m.status) || !m.raw.competitionId || !m.raw["homeCompetitor.id"] || !m.raw["awayCompetitor.id"]) continue;
      const sig = signature2(m);
      if (!matches(m, known3.get(m.key))) {
        this.sql.exec(
          "INSERT OR REPLACE INTO fixture_details(id,day,sig,body,state,checked,attempts,due) VALUES(?,?,?,?,'pending',0,0,?)",
          m.key,
          m.date,
          sig,
          JSON.stringify(task(m)),
          priority(m, today)
        );
      }
      known3.delete(m.key);
    }
    for (const id2 of known3.keys()) this.sql.exec("DELETE FROM fixture_details WHERE id=?", id2);
  }
  expire(today = now()) {
    this.sql.exec("DELETE FROM fixture_details WHERE day < ? OR day > ?", lastDay(today, -90), lastDay(today, 90));
  }
  window(first, last) {
    const details2 = /* @__PURE__ */ new Map();
    for (const r of this.sql.exec("SELECT id,sig,patch,state,checked FROM fixture_details WHERE day BETWEEN ? AND ?", first, last)) details2.set(r.id, r);
    return details2;
  }
  // Filters and form lookups need the same verified category as the export.
  // Leave the cached provider snapshot and the SQL job identity untouched.
  genderView(data, details2) {
    const rows = data.matches.map((m) => {
      if (m.source !== "world" || !blank(m.gender) || m.stale) return m;
      const detail2 = details2.get(m.key);
      return detail2?.patch && matches(m, detail2.sig) ? withDetailGender(m, JSON.parse(detail2.patch)) : m;
    });
    return { ...data, matches: rows };
  }
  next() {
    return this.sql.exec("SELECT MIN(due) AS next FROM fixture_details").one().next;
  }
  batch(time = Date.now()) {
    return this.sql.exec("SELECT * FROM fixture_details WHERE due <= ? ORDER BY due ASC LIMIT ?", time, batchSize).toArray();
  }
  apply(batch, results, time = Date.now()) {
    const byKey = new Map(results.map((r) => [r.key, r]));
    const sets = [];
    let successes = 0, added = 0, failed = 0, mismatches = 0;
    for (const row of batch) {
      const x = byKey.get(row.id);
      if (!x) continue;
      const m = JSON.parse(row.body);
      let due, attempts = row.attempts + 1, patch = row.patch;
      if (x.outcome === "checked" && x.detail) {
        successes++;
        attempts = 0;
        const detail2 = x.detail;
        if (detail2.sets?.length) {
          const match3 = { ...withDetailGender(m, detail2) };
          for (const [i, [h, a]] of detail2.sets.entries()) {
            match3["home_set" + (i + 1)] = h;
            match3["away_set" + (i + 1)] = a;
          }
          const verified = toSaved(match3);
          if (verified) sets.push(verified);
          else delete detail2.sets;
        }
        patch = JSON.stringify(detail2);
        if (detail2.sets?.length || Object.keys(detail2.fields || {}).length || Object.keys(detail2.raw || {}).length) added++;
        const until = Date.parse(m.start) - time;
        due = m.status === "finished" ? time + (detail2.sets?.length ? 91 * dayMs3 : 7 * dayMs3) : time + (until < dayMs3 ? 4 * hour : until < 7 * dayMs3 ? dayMs3 : Math.min(7 * dayMs3, until - dayMs3));
      } else if (x.outcome === "mismatch") {
        mismatches++;
        patch = null;
        due = time + Math.min(24, Math.pow(2, Math.min(5, attempts))) * hour;
      } else {
        failed++;
        due = time + Math.min(12 * hour, 15 * minute2 * Math.pow(2, Math.min(6, attempts - 1)));
      }
      this.sql.exec(
        "UPDATE fixture_details SET state=?,checked=?,attempts=?,due=?,patch=? WHERE id=? AND sig=?",
        x.outcome,
        time,
        attempts,
        due,
        patch,
        row.id,
        row.sig
      );
    }
    return { sets, summary: { at: time, successes, failed, mismatches, withData: added, sets: sets.length } };
  }
  progress(from, to) {
    const counts = { pending: 0, checked: 0, failed: 0, mismatch: 0, total: 0, sets: 0 };
    for (const row of this.sql.exec(`SELECT state,COUNT(*) AS n, SUM(CASE WHEN patch LIKE '%"sets":[%' THEN 1 ELSE 0 END) AS sets FROM fixture_details WHERE day BETWEEN ? AND ? GROUP BY state`, from, to)) {
      counts[row.state] = row.n;
      counts.total += row.n;
      counts.sets += row.sets;
    }
    return counts;
  }
};

// worker/thaiStats.ts
import { load as load9 } from "./slim.mjs";
var host4 = "https://vtl.in.th";
var league2 = "Volleyball Thailand League";
var clean5 = (value) => value.trim().replace(/\s+/g, " ");
function standings(html, source2) {
  const $ = load9(html);
  const selected = $('[role="tab"][aria-selected="true"][aria-controls^="panel-st-"]').attr("aria-controls");
  const panel = $('[role="tabpanel"]').filter((_, el) => $(el).attr("id") === selected);
  if (!selected || panel.length !== 1) throw Error("Missing active VTL standings");
  const ranks = [];
  for (const gender of ["M", "F"]) {
    const kind = gender === "M" ? "men" : "women";
    const card = panel.find('section.st-card[aria-labelledby$="-' + kind + '"]');
    const names2 = /* @__PURE__ */ new Map();
    card.find(".st-simple tbody td.st-club a[href]").each((_, el) => {
      const link4 = $(el);
      names2.set(link4.attr("href"), clean5(link4.text()));
    });
    const table = card.find(".st-detailed table");
    const labels = table.find("tr.st-subs th").toArray().map((el) => clean5($(el).text()));
    const rows = table.find("tbody tr");
    if (!rows.length || names2.size !== rows.length) throw Error("Incomplete VTL standings for " + kind);
    for (const element of rows.toArray()) {
      const cells = $(element).children("td");
      const rankText = clean5(cells.filter(".st-rank").text());
      if (/^[-–—]$/.test(rankText)) continue;
      const team2 = names2.get(cells.find("a[href]").first().attr("href") || "");
      if (!team2 || !/^[1-9]\d*$/.test(rankText) || cells.length !== labels.length) {
        throw Error("Invalid VTL rank or club");
      }
      const count2 = (label3) => {
        const index = labels.indexOf(label3);
        const value = index < 0 ? "" : clean5(cells.eq(index).text());
        if (/^[-–—]$/.test(value)) return 0;
        if (!/^\d+$/.test(value)) throw Error("Invalid VTL total for " + label3);
        return Number(value);
      };
      const played2 = count2("แข่ง");
      const wins = count2("ชนะ");
      if (wins + count2("แพ้") !== played2) throw Error("Inconsistent VTL record for " + team2);
      ranks.push({ team: team2, gender, rank: Number(rankText), league: league2, source: source2, played: played2, wins, points: count2("คะแนน") });
    }
  }
  return ranks;
}
async function thaiStats(get, first) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(first) || new Date(first).toISOString().slice(0, 10) !== first) {
    throw Error("Invalid Bangkok date");
  }
  let season2 = "2027";
  let fetchPage = get;
  if (first >= "2027-07-01") {
    const root3 = await get(host4 + "/");
    const path = load9(root3)('a[data-nav="schedule"]').first().attr("href");
    const selected = path?.match(/^\/vtl(\d{4})\/match-schedule$/)?.[1];
    if (!selected) throw Error("Missing active VTL season");
    season2 = selected;
    fetchPage = async (url2) => url2 === host4 + "/" ? root3 : get(url2);
  }
  const source2 = host4 + "/vtl" + season2 + "/standings";
  const start = String(Number(season2) - 1) + "-07-01";
  const [table, calendar2] = await Promise.all([
    get(source2),
    thai2.th_domestic(fetchPage, start, first, [])
  ]);
  const ranks = standings(table, source2);
  const matches2 = calendar2.filter((row) => row.status === "finished");
  return { ranks, matches: matches2 };
}

// worker/asiaRanks.ts
import { load as load10 } from "./slim.mjs";
var jp2 = "https://www.svleague.jp";
var kr2 = "https://user-api.kovo.co.kr";
var division = (gender) => gender === "F" ? "Women" : "Men";
var clean6 = (s) => s.trim().replace(/\s+/g, " ");
function number(value) {
  if (typeof value === "string" && /^\d+$/.test(value)) value = Number(value);
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) {
    throw Error("Missing or invalid league statistic");
  }
  return value;
}
function validated(rows) {
  if (!rows.length || rows.some((r) => !r.team || r.wins > r.played || r.rank < 1 || r.rank > rows.length) || new Set(rows.map((r) => r.team)).size !== rows.length) throw Error("Incomplete league rankings");
  return rows.sort((a, b) => a.rank - b.rank);
}
async function japan2(get, year, gender) {
  const league3 = "SV.LEAGUE " + division(gender);
  const key2 = division(gender).toLowerCase();
  const source2 = jp2 + "/en/match/sv/" + key2 + "/standings/?s=" + year;
  const [standings2, roster] = await Promise.all([get(source2), get(jp2 + "/en/team/sv/" + key2 + "/")]);
  const $ = load10(standings2);
  const clubs2 = load10(roster);
  const names2 = /* @__PURE__ */ new Map();
  clubs2("li > div img[src]").each((_, el) => {
    const img = clubs2(el);
    const team2 = clean6(img.closest("li").children("b").text());
    if (team2) names2.set(new URL(img.attr("src"), jp2).href, team2);
  });
  if (!$('option[selected][value="./?s=' + year + '"]').length) throw Error("Incorrect SV.LEAGUE season");
  const overall = /* @__PURE__ */ new Map();
  const matrix = $("table.bordered");
  if (clean6(matrix.find("thead th").first().text()) !== "Rank") throw Error("Missing SV.LEAGUE results matrix");
  matrix.find("tbody tr").each((_, el) => {
    const row = $(el);
    overall.set(clean6(row.children("th").text()), number(clean6(row.children("td").first().text())));
  });
  const rows = [];
  for (const el of $("table.striped").toArray()) {
    const table = $(el);
    const labels = table.find("thead th").toArray().map((th) => clean6($(th).text()).toLowerCase());
    for (const node of table.find("tbody tr").toArray()) {
      const line = $(node);
      const cols = line.children("th,td");
      const count2 = (label3) => {
        const i = labels.indexOf(label3);
        return number(i < 0 ? null : clean6(cols.eq(i).text()));
      };
      const club2 = line.children("th");
      const logo2 = club2.find("img").attr("src");
      const team2 = logo2 && names2.get(new URL(logo2, jp2).href);
      const rank = overall.get(clean6(club2.text()));
      const played2 = count2("match"), wins = count2("win");
      if (!team2 || !rank || played2 !== wins + count2("loss")) throw Error("Inconsistent SV.LEAGUE record");
      rows.push({ team: team2, league: league3, gender, source: source2, rank, played: played2, wins, points: count2("point") });
    }
  }
  if (overall.size !== rows.length) throw Error("Incomplete SV.LEAGUE team list");
  return validated(rows);
}
async function kovoData(get, url2) {
  const data = JSON.parse(await get(url2));
  if (data?.result?.status !== 200 || !Array.isArray(data.payload)) throw Error("Missing KOVO data");
  return data.payload;
}
async function korea2(get, season2, gender) {
  const league3 = "KOVO V-League " + division(gender);
  const part = gender === "F" ? "2" : "1";
  const query = new URLSearchParams({ seasonCode: season2, gcode: "001", leagueCode: "201", gender: part });
  const source2 = kr2 + "/stat/league/team-rank?" + query;
  const rows = await kovoData(get, source2);
  return validated(rows.map((club2) => {
    if (club2.season !== season2 || club2.gpart !== "201" || club2.spart !== part || !club2.tsname) {
      throw Error("Incorrect KOVO rank division or season");
    }
    const wins = number(club2.win);
    return {
      team: club2.tsname,
      gender,
      league: league3,
      source: source2,
      rank: number(club2.rank),
      played: wins + number(club2.lost),
      wins,
      points: number(club2.winp)
    };
  }));
}
async function asiaRanks(get, first) {
  if (!/^\d{4}-\d\d-\d\d$/.test(first) || new Date(first).toISOString().slice(0, 10) !== first) {
    throw Error("Invalid Bangkok date");
  }
  const year = Number(first.slice(0, 4)) - (first.slice(5, 7) < "07" ? 1 : 0);
  const seasons = kovoData(get, kr2 + "/matches/001/seasons");
  async function koreanRanks(gender) {
    const active = (await seasons).find((s) => s.openedAt <= first && first <= s.closedAt);
    if (!active) return [];
    if (!active.season) throw Error("Missing active KOVO season");
    return korea2(get, active.season, gender);
  }
  const results = await Promise.allSettled([
    japan2(get, year, "M"),
    japan2(get, year, "F"),
    koreanRanks("M"),
    koreanRanks("F")
  ]);
  const rows = results.flatMap((result) => result.status === "fulfilled" ? result.value : []);
  if (!rows.length) {
    const failure = results.find((result) => result.status === "rejected");
    if (failure?.status === "rejected") throw failure.reason;
  }
  return rows;
}

// worker/worldStats.ts
var api2 = "https://webws.365scores.com/web/";
var local2 = "&langId=1&timezoneName=Asia%2FBangkok";
var validId2 = (n) => Number.isSafeInteger(n) && n > 0;
var score2 = (n) => Number.isSafeInteger(n) && n >= 0 ? n : null;
var genderOf = (n) => n === 1 ? "M" : n === 2 ? "F" : null;
function currentStandings(doc, id2, season2) {
  if (!Array.isArray(doc?.standings)) return [];
  const listed = Array.isArray(doc.competitions) ? doc.competitions.filter((c) => c?.id === id2) : [];
  const comp = listed[0];
  if (listed.length > 1 || comp && (comp.sportId !== 8 || comp.hasCurrentStageStandings === false || season2 && validId2(comp.currentSeasonNum) && comp.currentSeasonNum !== season2)) return [];
  return doc.standings.filter((t) => t?.competitionId === id2 && t.isCurrentStage !== false && (t.sportId == null || t.sportId === 8) && (!season2 || t.seasonNum === season2) && (!validId2(comp?.currentSeasonNum) || t.seasonNum === comp.currentSeasonNum) && (!validId2(comp?.currentStageNum) || t.stageNum === comp.currentStageNum) && Array.isArray(t.rows));
}
function validStandingLine(line) {
  if (!validId2(line?.position) || !validId2(line.competitor?.id)) return false;
  if (line.competitor.sportId != null && line.competitor.sportId !== 8) return false;
  const { gamePlayed, gamesWon } = line;
  return [gamePlayed, gamesWon].every((v) => v == null || score2(v) != null) && (gamePlayed == null || gamesWon == null || gamesWon <= gamePlayed);
}
async function worldStats(get, m) {
  const c = m.raw?.competitionId;
  const home = m.raw?.["homeCompetitor.id"], away = m.raw?.["awayCompetitor.id"];
  if (![c, home, away].every(validId2) || home === away) throw Error("Missing 365Scores competition or teams");
  const selected = /* @__PURE__ */ new Map([[home, m.home], [away, m.away]]);
  const cutoff = Date.parse(m.start);
  const entries = /* @__PURE__ */ new Map();
  const ranks = [];
  const source2 = api2 + "standings/?competitions=" + c + local2;
  const results = api2 + "games/results/?competitors=";
  const requests = [
    source2,
    results + home + local2,
    results + away + local2,
    results + home + "&competitions=" + c + local2
  ];
  const feeds = await Promise.allSettled(requests.map(async (url2) => JSON.parse(await get(url2))));
  const feed = (index) => {
    const response = feeds[index];
    return response?.status === "fulfilled" ? response.value : null;
  };
  if (!feeds.some((r) => r.status === "fulfilled")) throw Error("365Scores statistics unavailable");
  function record(game, body, meetingsOnly = false) {
    const h = game?.homeCompetitor, a = game?.awayCompetitor;
    if (game?.sportId !== 8 || !validId2(game.id) || game.statusGroup !== 4 || /postpon|delay|cancel|abandon/i.test(game.statusText) || !h?.name || !a?.name || !validId2(h.id) || !validId2(a.id) || h.id === a.id || entries.has(game.id) || String(game.id) === String(m.id) || !(Date.parse(game.startTime) < cutoff)) return;
    const count2 = Number(selected.has(h.id)) + Number(selected.has(a.id));
    if (!count2 || meetingsOnly && count2 !== 2) return;
    const gender = genderOf(h.gender ?? a.gender) || m.gender;
    if (!gender || m.gender && gender !== m.gender) return;
    if (score2(h.score) == null || score2(a.score) == null || h.score === a.score) return;
    const competition = body.competitions?.find((x) => x.id === game.competitionId);
    const region = body.countries?.find((x) => x.id === competition?.countryId);
    const league3 = competition?.name || game.competitionDisplayName;
    if (!league3) return;
    const slug = [h.nameForURL, a.nameForURL, h.id, a.id, game.competitionId].join("-");
    const url2 = competition?.nameForURL && h.nameForURL && a.nameForURL ? "https://www.365scores.com/volleyball/match/" + competition.nameForURL + "-" + competition.id + "/" + slug + "#id=" + game.id : api2 + "game/?gameId=" + game.id + local2;
    const thai3 = new Date(Date.parse(game.startTime) + 7 * 36e5).toISOString();
    const row = {
      source: "world",
      key: "world:" + game.id,
      date: thai3.slice(0, 10),
      time: thai3.slice(11, 16),
      id: String(game.id),
      start: game.startTime,
      status: "finished",
      url: url2,
      gender,
      league: league3,
      country: region?.name || (game.competitionId === c ? m.country : "International"),
      home: selected.get(h.id) || h.name,
      away: selected.get(a.id) || a.name,
      home_score: h.score,
      away_score: a.score,
      season: game.seasonName || null,
      round: game.stageName || game.roundName || null,
      venue: game.venue?.name || null,
      raw: { competitionId: game.competitionId, "homeCompetitor.id": h.id, "awayCompetitor.id": a.id }
    };
    for (let n = 1; n <= 5; n++) row["home_set" + n] = row["away_set" + n] = null;
    entries.set(game.id, row);
  }
  for (const n of [1, 2, 3]) {
    const body = feed(n);
    if (Array.isArray(body?.games)) for (const game of body.games) record(game, body, n === 3);
  }
  const tables = feed(0);
  if (Array.isArray(tables?.standings)) {
    for (const table of currentStandings(tables, c, m.raw.seasonNum)) {
      for (const line of table.rows) {
        const club2 = line?.competitor;
        if (!club2 || !selected.has(club2.id) || !validStandingLine(line)) continue;
        for (const game of line.detailedRecentForm || []) record(game, tables);
        const gender = club2.gender == null || club2.gender === 0 ? m.gender : genderOf(club2.gender);
        if (!gender || m.gender && gender !== m.gender || !validId2(line.position)) continue;
        const group = table.groups?.find((g) => g.num === line.groupNum)?.name;
        const item = { team: selected.get(club2.id), rank: line.position, gender, league: m.league, source: source2, competitionId: c };
        if (group) item.group = group;
        if (score2(line.gamePlayed) !== null) item.played = line.gamePlayed;
        if (score2(line.gamesWon) !== null) item.wins = line.gamesWon;
        if (Number.isFinite(line.points)) item.points = line.points;
        ranks.push(item);
      }
    }
  }
  const matches2 = [...entries.values()].sort((a, b) => Date.parse(b.start) - Date.parse(a.start));
  const priority2 = /* @__PURE__ */ new Set();
  for (const team2 of selected.values()) {
    const latest = matches2.find((x) => x.home === team2 || x.away === team2);
    if (latest) priority2.add(latest);
  }
  for (const match3 of matches2) {
    if (priority2.size >= 4) break;
    if (selected.has(match3.raw["homeCompetitor.id"]) && selected.has(match3.raw["awayCompetitor.id"])) priority2.add(match3);
  }
  await Promise.allSettled([...priority2].map(async (row) => {
    const game = JSON.parse(await get(api2 + "game/?gameId=" + row.id + local2)).game;
    if (String(game?.id) !== row.id || game.statusGroup !== 4 || game.homeCompetitor?.id !== row.raw["homeCompetitor.id"] || game.awayCompetitor?.id !== row.raw["awayCompetitor.id"]) return;
    for (const stage of game.stages || []) {
      const n = stage.shortName?.match(/^S([1-5])$/)?.[1];
      if (!n) continue;
      row["home_set" + n] = score2(stage.homeCompetitorScore);
      row["away_set" + n] = score2(stage.awayCompetitorScore);
    }
  }));
  return { ranks, matches: matches2 };
}

// worker/tables.ts
var timestamp = () => (/* @__PURE__ */ new Date()).toISOString();
var divisions = ["th_domestic", "jp_m", "jp_w", "kr_m", "kr_w"];
function division2(row) {
  if (row.league === "Volleyball Thailand League") return "th_domestic";
  const suffix = row.gender === "M" ? "m" : "w";
  if (row.league?.startsWith("SV.LEAGUE ")) return "jp_" + suffix;
  if (row.league?.startsWith("KOVO V-League ")) return "kr_" + suffix;
  return "";
}
async function asiaTables(day3) {
  let inactive = [];
  const get = async (url2) => {
    const text4 = await requestCalendar(url2);
    if (url2.endsWith("/matches/001/seasons")) {
      const { result, payload: payload2 } = JSON.parse(text4);
      if (result?.status === 200 && Array.isArray(payload2) && payload2.length && payload2.every((s) => s.openedAt && s.closedAt && (day3 < s.openedAt || day3 > s.closedAt))) inactive = ["kr_m", "kr_w"];
    }
    return text4;
  };
  const [th, rest] = await Promise.allSettled([thaiStats(requestCalendar, day3), asiaRanks(get, day3)]);
  if (th.status === "rejected" && rest.status === "rejected") throw Error("No published tables");
  const ranks = [...th.status === "fulfilled" ? th.value.ranks : [], ...rest.status === "fulfilled" ? rest.value : []];
  const matches2 = th.status === "fulfilled" ? th.value.matches.map((m) => normalize(m, "th_domestic", timestamp())).filter(finished).map(compact) : [];
  return { ranks, matches: matches2, asOf: timestamp(), inactive, thaiAvailable: th.status === "fulfilled" };
}
function retainedRanks(previous, keep) {
  return [...previous?.ranks || [], ...previous?.staleRanks || []].filter(keep).map((row) => ({ ...row, stale: true, asOf: row.asOf || !row.stale && previous.asOf || null }));
}
function mergeAsianTables(current, previous) {
  const ranks = (current?.ranks || []).filter((r) => !r.stale);
  const available = new Set(ranks.map(division2));
  if (current?.thaiAvailable) available.add("th_domestic");
  const missing2 = divisions.filter((k) => !available.has(k) && !current?.inactive?.includes(k));
  const staleRanks = retainedRanks(previous, (r) => missing2.includes(division2(r)));
  const matches2 = available.has("th_domestic") ? current.matches || [] : (previous?.matches || []).map((m) => ({ ...m, stale: true }));
  const asOf = available.size ? current.asOf || timestamp() : previous?.asOf || null;
  return { ranks, staleRanks, matches: matches2, asOf, missing: missing2 };
}
var api3 = "https://webws.365scores.com/web/";
var locale = "&langId=1&timezoneName=Asia%2FBangkok";
var positive3 = (n) => Number.isSafeInteger(n) && n > 0;
var list = (x) => Array.isArray(x) ? x : [];
var label2 = (s) => typeof s === "string" && s.trim().length <= 120 && !/^(default|unknown|tbd|tba|-)$/i.test(s.trim()) ? s.trim() : "";
var unique = (rows, key2, id2) => {
  const found = rows.filter((row) => row?.[key2] === id2);
  return found.length === 1 ? found[0] : void 0;
};
function competitionMeta(doc, item, url2) {
  const comp = unique(list(doc?.competitions), "id", item.id);
  if (comp?.sportId !== 8 || !positive3(comp.currentSeasonNum) || item.season != null && comp.currentSeasonNum !== item.season) return;
  const num2 = comp.currentSeasonNum;
  const season2 = unique(list(comp.seasons), "num", num2);
  if (!season2 || ![0, item.id].includes(season2.competitionId)) return;
  const stages = list(season2.stages);
  const current = positive3(comp.currentStageNum) ? unique(stages, "num", comp.currentStageNum) : null;
  const inactive = item.season === num2 && comp.hasCurrentStageStandings === false && current?.hasStandings === false && !list(doc.standings).some((t) => t?.competitionId === item.id && t.seasonNum === num2 && t.isCurrentStage !== false);
  const labels = Object.fromEntries(stages.filter((t) => positive3(t?.num) && label2(t.name) && unique(stages, "num", t.num)).map((t) => [t.num, label2(t.name)]));
  const name2 = label2(season2.name);
  return { inactive, metadata: name2 || Object.keys(labels).length ? { id: item.id, num: num2, season: name2 || null, stages: labels, url: url2 } : null };
}
async function tableBatch(items, includeCatalog = true) {
  const seasons = [], inactive = [], ranks = [];
  const candidates = [];
  let throttled = false;
  async function read(url2) {
    try {
      return JSON.parse(await requestCalendar(url2));
    } catch (e) {
      if (/HTTP (?:401|403|429|503)|budget exhausted/.test(String(e))) throttled = true;
      return null;
    }
  }
  const requested = items.filter((item) => positive3(item?.id));
  for (let start = 0; start < requested.length && !throttled; start += 25) {
    const pack = requested.slice(start, start + 25);
    const catalogURL = api3 + "competitions/?competitions=" + pack.map((item) => item.id).join(",") + "&withSeasons=true" + locale;
    const catalog = includeCatalog ? await read(catalogURL) : null;
    const remaining = [];
    for (const item of pack) {
      const info = competitionMeta(catalog, item, catalogURL);
      if (info?.metadata) seasons.push(info.metadata);
      if (item.seasonOnly) continue;
      if (info?.inactive) inactive.push(item.id);
      else remaining.push(item);
    }
    for (let i = 0; i < remaining.length && !throttled; i += 3) {
      await Promise.allSettled(remaining.slice(i, i + 3).map(async (item) => {
        const { id: id2, league: league3, season: season2 } = item;
        const source2 = api3 + "standings/?competitions=" + id2 + locale;
        const doc = await read(source2);
        const info = competitionMeta(doc, item, source2);
        if (info?.metadata && !seasons.some((s) => s.id === id2 && s.num === info.metadata?.num)) seasons.push(info.metadata);
        for (const t of currentStandings(doc, id2, season2)) {
          for (const line of t.rows) {
            const club2 = line?.competitor;
            if (!validStandingLine(line) || !label2(club2.name) || club2.sportId !== 8) continue;
            const group = list(t.groups).find((g) => g?.num === line.groupNum)?.name;
            const rank = {
              team: club2.name,
              teamId: club2.id,
              rank: line.position,
              league: league3,
              source: source2,
              group,
              played: line.gamePlayed,
              wins: line.gamesWon,
              points: line.points,
              competitionId: id2,
              seasonNum: t.seasonNum
            };
            if ([1, 2].includes(club2.gender)) ranks.push({ ...rank, gender: club2.gender === 1 ? "M" : "F" });
            else if (club2.gender == null || club2.gender === 0) candidates.push(rank);
          }
        }
      }));
    }
  }
  const ids = [...new Set(candidates.map((r) => r.teamId))].slice(0, 200);
  for (let i = 0; i < ids.length && !throttled; i += 10) {
    const batch = ids.slice(i, i + 10);
    const source2 = api3 + "competitors/?competitors=" + batch.join(",") + locale;
    const doc = await read(source2);
    for (const rank of candidates) {
      if (!batch.includes(rank.teamId)) continue;
      const club2 = unique(list(doc?.competitors), "id", rank.teamId);
      if (club2?.sportId !== 8 || club2.name !== rank.team || ![1, 2].includes(club2.gender)) continue;
      ranks.push({ ...rank, gender: club2.gender === 1 ? "M" : "F", genderSource: source2 });
    }
  }
  return { ranks, seasons, inactive, succeeded: [...new Set(ranks.map((r) => r.competitionId))] };
}
async function supplement(m) {
  if (m.source !== "world") return { matches: [], ranks: [] };
  const [extra2, played2] = await Promise.all([
    worldStats(requestCalendar, m).catch(() => ({ matches: [], ranks: [] })),
    lookup(requestCalendar, m).catch(() => null)
  ]);
  return {
    played: played2,
    matches: extra2.matches.map((row) => normalize(row, "world", timestamp())).filter(finished).map(compact),
    ranks: extra2.ranks.map((r) => ({ ...r, competitionId: m.raw.competitionId }))
  };
}

// worker/leagueCatalog.ts
var regions = /* @__PURE__ */ new Set(["asia", "europe", "africa", "world", "north-central-america", "south-america"]);
var known2 = {
  "albania": "superliga".split(" "),
  "argentina": "copa-aclav liga-women lva supercopa".split(" "),
  "australia": "avl avl-women v-league".split(" "),
  "austria": "2-bundesliga 2-bundesliga-women austria-cup austria-cup-women avl avl-women super-cup super-cup-women".split(" "),
  "belarus": "championship-women division-a".split(" "),
  "belgium": "belgian-cup belgian-cup-women super-cup super-cup-women volley-league volley-league-women".split(" "),
  "bosnia-herzegovina": "premijer-liga".split(" "),
  "brazil": "copa-brasil copa-brasil-women supercopa supercopa-women superliga superliga-women".split(" "),
  "bulgaria": "bulgaria-cup bulgaria-cup-women supercup superliga superliga-women".split(" "),
  "china": "cvl cvl-women".split(" "),
  "croatia": "prva-liga prva-liga-women superliga superliga-women".split(" "),
  "cyprus": "opap-championship".split(" "),
  "czech-republic": "1-liga 1-liga-women czech-cup czech-cup-women extraliga extraliga-women super-cup super-cup-women".split(" "),
  "denmark": "1-division-east 1-division-east-women 1-division-west 1-division-west-women landspokal-cup landspokal-cup-women volleyligaen volleyligaen-women".split(" "),
  "england": "super-league super-league-women".split(" "),
  "estonia": "emv esiliiga meistriliiga-women".split(" "),
  "finland": "mestaruusliiga mestaruusliiga-women suomen-cup suomen-cup-women".split(" "),
  "france": "coupe-de-france coupe-de-france-women ligue-a ligue-a-women ligue-b supercup supercup-women".split(" "),
  "germany": "1-bundesliga 1-bundesliga-women 2-bundesliga-north 2-bundesliga-north-women 2-bundesliga-play-offs 2-bundesliga-pro-women 2-bundesliga-south 2-bundesliga-south-women dvv-cup dvv-cup-women vbl-supercup vbl-supercup-women".split(" "),
  "greece": "greek-cup greek-cup-women league-cup super-cup super-cup-women volley-league volley-league-women".split(" "),
  "hungary": "extraliga extraliga-women hungarian-cup hungarian-cup-women".split(" "),
  "iceland": "mizunodeild mizunodeild-women".split(" "),
  "india": "prime-volleyball".split(" "),
  "indonesia": "proliga proliga-women".split(" "),
  "iran": "super-league".split(" "),
  "israel": "premier-league".split(" "),
  "italy": "coppa-italia-a1 coppa-italia-a1-women coppa-italia-a2 coppa-italia-a2-women serie-a1-women serie-a2 serie-a2-women super-cup super-cup-a2 super-cup-women superlega".split(" "),
  "japan": "sv-league sv-league-women".split(" "),
  "kazakhstan": "national-league national-league-women".split(" "),
  "latvia": "nacionala-liga nacionala-liga-women".split(" "),
  "lebanon": "1st-division".split(" "),
  "montenegro": "superliga superliga-women".split(" "),
  "netherlands": "dutch-cup dutch-cup-women eredivisie eredivisie-women super-cup".split(" "),
  "norway": "eliteserien eliteserien-women".split(" "),
  "peru": "lnsv lnsv-women".split(" "),
  "philippines": "pvl-women spikers-turf".split(" "),
  "poland": "i-liga-women polish-cup polish-cup-women super-cup super-cup-women tauron-i-liga tauron-liga tauron-liga-women".split(" "),
  "portugal": "1-divisao-women campeonato-nacional super-cup super-cup-women taca-de-portugal taca-de-portugal-women".split(" "),
  "qatar": "volleyball-league".split(" "),
  "romania": "divizia-a1 divizia-a1-women romanian-cup romanian-cup-women".split(" "),
  "russia": "cup-of-siberia-and-far-east-women russia-cup russia-cup-women super-league super-league-women vysshaya-liga".split(" "),
  "serbia": "serbia-cup serbia-cup-women super-cup super-cup-women superliga superliga-women".split(" "),
  "slovakia": "extraliga extraliga-women slovakia-cup slovakia-cup-women".split(" "),
  "slovenia": "1-dol 1-dol-women slovenia-cup slovenia-cup-women".split(" "),
  "south-korea": "kovo-cup kovo-cup-women volleyball-league volleyball-league-women".split(" "),
  "spain": "copa-de-la-reina-women copa-del-rey super-cup super-cup-women superliga superliga-women".split(" "),
  "sweden": "elitserien elitserien-women".split(" "),
  "switzerland": "nla nla-women swiss-cup swiss-cup-women".split(" "),
  "turkey": "1-ligi 1-ligi-women efeler-ligi sultanlar-ligi-women super-cup super-cup-women turkish-cup turkish-cup-women".split(" "),
  "ukraine": "superleague superleague-women ukrainian-cup ukrainian-cup-women".split(" "),
  "usa": "lovb-women mlv-women".split(" ")
};
var root = "https://www.flashscore.co.uk/volleyball/";
var safeSlug = (s) => /^[a-z][a-z-]{1,52}\/[a-z0-9-]{1,90}$/.test(s);
function additions(country, html) {
  const paths2 = /* @__PURE__ */ new Set();
  for (const link4 of html.matchAll(/href="\/volleyball\/([a-z-]+)\/([a-z0-9-]+)\/"/g)) {
    const [, region, league3] = link4, slug = region + "/" + league3;
    if (region === country && safeSlug(slug) && !regions.has(region) && !known2[region]?.includes(league3)) paths2.add(slug);
  }
  return [...paths2];
}
async function discover(get, storage, run) {
  const key2 = "volley-catalog-1";
  const state2 = await storage.get(key2) || { checked: 0, regions: Object.keys(known2), index: 0, at: 0, paths: [] };
  if (!run || Date.now() - state2.at < 9 * 6e4) return state2.paths;
  state2.at = Date.now();
  if (state2.at - state2.checked > 864e5) try {
    const html = await get(root);
    const countries = [...new Set([...html.matchAll(/\/volleyball\/([a-z-]+)\//g)].map((v) => v[1]).filter((k) => !regions.has(k) && k.length <= 52))];
    if (countries.length >= 20) {
      state2.regions = [.../* @__PURE__ */ new Set([...state2.regions, ...countries])].sort();
      state2.checked = state2.at;
    }
  } catch {
  }
  const current = state2.regions[state2.index % state2.regions.length];
  state2.index = (state2.index + 1) % state2.regions.length;
  try {
    const next = additions(current, await get(root + current + "/"));
    state2.paths = [.../* @__PURE__ */ new Set([...state2.paths, ...next])].slice(0, 128);
  } catch {
  }
  await storage.put(key2, state2);
  return state2.paths;
}

// worker/history.ts
import { load as load11 } from "./slim.mjs";
var root2 = "https://www.svleague.jp";
var sides5 = ["home", "away"];
function verifiedJst(m, html) {
  const $ = load11(html);
  if ($('meta[property="og:url"]').attr("content") !== m.url) return;
  const board = $(".heading").first(), time = board.find("div.date > em");
  if (time.eq(0).text().trim() !== m.date.replaceAll("-", ".")) return;
  const clock = time.eq(1).text().trim();
  if (!/^(?:[01]?\d|2[0-3]):[0-5]\d$/.test(clock)) return;
  const wins = board.find(".score").first().children("strong");
  if (wins.length !== 2 || !sides5.every((side, i) => {
    const team2 = board.find(".match .col." + side);
    const badge = team2.find("span img").first().attr("src");
    return team2.length === 1 && badge && new URL(badge, root2).href === m[side + "_logo"] && team2.children("b").text().trim().replace(/\s+/g, " ") === m.raw[side + "_short"] && wins.eq(i).text().trim() === String(m[side + "_score"]);
  })) return;
  const start = m.date + "T" + clock.padStart(5, "0") + ":00+09:00";
  const local3 = new Date(Date.parse(start) + 7 * 36e5).toISOString();
  if (local3.slice(0, 10) !== m.date) return;
  return { key: m.key, date: m.date, start, time: local3.slice(11, 16), url: m.url + "?tab=info" };
}
async function japanTimes(get, items) {
  const allowed2 = items.filter((m) => ["jp_m", "jp_w"].includes(m.source) && m.status === "finished" && !m.stale && !m.time && m.date === m.start && /^\d+$/.test(m.id) && m.key === m.source + ":" + m.id && m.url === root2 + "/en/match/detail/" + m.id + "/").slice(0, 24);
  const results = [];
  let limited = false;
  for (let i = 0; i < allowed2.length && !limited; i += 3) {
    await Promise.all(allowed2.slice(i, i + 3).map(async (m) => {
      try {
        const result = verifiedJst(m, await get(m.url + "?tab=info"));
        if (result) results.push(result);
      } catch (e) {
        if (/HTTP (401|403|429|503)/.test(String(e))) limited = true;
      }
    }));
  }
  return { results, limited };
}

// worker/verification.ts
var viewerDigest = "579595b93ee87c1687300e970e9bd299e891b4f5cfc994b6504424510af01e09";
var importDigest = "2b4c3c182c4b374ba49d912b593574961b889eab329d1ff72800aea713ef5e6c";

// worker/ui.ts
var ui = {
  "/": [
    "text/html",
    '<!doctype html>\n<html lang="th">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="theme-color" content="#3521aa">\n<title>VolleyDay • โปรแกรมและผลวอลเลย์บอล</title>\n<link rel="icon" href="/api/volleyday/mark.svg">\n<link rel="preload" as="font" crossorigin href="/api/volleyday/fonts/Thai.ttf">\n<link rel="stylesheet" href="/api/volleyday/style.css">\n<script defer src="/api/volleyday/app.js"><\/script>\n</head>\n<body>\n<header>\n <div class="wrap bar">\n  <a href="/api/volleyday/" class="brand"><img src="/api/volleyday/mark.svg" alt="" width="35" height="35">Volley<span>Day</span></a>\n  <nav>\n    <button class="active" id="schedule"><i data-icon="calendar"></i>ตารางแข่งขัน</button>\n    <button id="stars"><i data-icon="star"></i>รายการโปรด<span id="favnum"></span></button>\n    <button id="sources"><i data-icon="db"></i>แหล่งข้อมูล</button>\n  </nav>\n  <div class="actions">\n    <button class="sync" title="ตรวจตารางล่าสุด" aria-label="ตรวจตารางล่าสุด" id="refresh"><i data-icon="refresh"></i><span id="last">กำลังโหลด</span></button>\n    <button class="primary" id="export"><i data-icon="download"></i>ดาวน์โหลด<span>ข้อมูล</span></button>\n  </div>\n </div>\n</header>\n<main class="wrap">\n <div class="accountBar"><a class="rally-back" href="/sports.html?sport=volleyball">← กลับไปตาราง Rallybook Sports</a></div>\n <section id="hero">\n    <div class="heroText">\n      <div class="overline"><i data-icon="calendar"></i><span id="thaiDate"></span></div>\n      <h1>โปรแกรมวอลเลย์บอล</h1>\n      <div id="stats"></div>\n    </div>\n </section>\n <div id="notice" hidden role="alert"></div>\n <div class="dateTools">\n   <label><i data-icon="calendar"></i><select id="period" aria-label="เลือกช่วงการแข่งขัน">\n    <option value="-3">ย้อนหลัง 61–90 วัน</option>\n    <option value="-2">ย้อนหลัง 31–60 วัน</option>\n    <option value="-1">ย้อนหลัง 1–30 วัน</option>\n    <option value="0" selected>วันนี้และล่วงหน้า</option>\n    <option value="1">ล่วงหน้า 31–60 วัน</option>\n    <option value="2">ล่วงหน้า 61–90 วัน</option>\n   </select></label>\n   <span id="periodInfo" role="status"></span>\n   <button id="quality" disabled><i data-icon="db"></i>ตรวจข้อมูล</button>\n </div>\n <div id="collections" aria-label="ขอบเขตการแข่งขัน" hidden>\n  <div id="categories"></div>\n  <select id="country" aria-label="เลือกประเทศหรือภูมิภาค"></select>\n </div>\n <div id="rail" class="panel">\n   <button id="entire" disabled>ทุกวัน</button>\n   <button id="previous" aria-label="วันก่อนหน้า"><i data-icon="left"></i></button>\n   <div id="dates"></div>\n   <button id="next" aria-label="วันถัดไป"><i data-icon="right"></i></button>\n   <button id="choose" title="เลือกวันและช่วงเวลาล่วงหน้า" aria-label="เลือกวันและช่วงเวลาล่วงหน้า"><i data-icon="calendar"></i></button>\n </div>\n <div class="columns">\n   <aside>\n    <section class="panel sidebox">\n      <div class="sidebar-title"><i data-icon="trophy"></i>ลีกและรายการ</div>\n\n      <div class="gender-filter">\n       <b>ประเภททีม</b>\n       <div id="genders"></div>\n      </div>\n      <div id="leagues"></div>\n    </section>\n    <div class="timezone"><i data-icon="clock"></i>เวลาไทย (UTC+7)</div>\n   </aside>\n   <section id="content" aria-label="คู่แข่งขัน">\n     <div class="toolbar">\n      <div id="statuses"></div>\n      <label class="search"><i data-icon="search"></i><input type="search" placeholder="ค้นหาทีม ลีก หรือประเทศ" id="search" aria-label="ค้นหาทีมหรือลีก"></label>\n      <button id="mobFilter" aria-label="กรองรายการ"><i data-icon="sliders"></i></button>\n     </div>\n     <div id="heading"></div>\n     <div id="list" aria-live="polite"><div class="panel empty">กำลังโหลดโปรแกรมการแข่งขัน…</div></div>\n     <div class="footnote">แสดงคู่ที่แหล่งข้อมูลเผยแพร่แล้ว บางลีกอาจยังไม่ครอบคลุมหรือคะแนนล่าช้า · เครื่องหมายขีดหมายถึงยังไม่มีข้อมูล</div>\n   </section>\n </div>\n</main>\n<dialog id="modal">\n <div class="dialogHeader"><h2></h2><button id="close" aria-label="ปิด"><i data-icon="close"></i></button></div>\n <div id="dialogBody"></div>\n</dialog>\n<div id="toast" role="status" hidden></div>\n<noscript>กรุณาเปิด JavaScript เพื่อดูตารางแข่งขัน หรือ <a href="/api/volleyday/export.csv">ดาวน์โหลด CSV</a></noscript>\n</body>\n</html>\n'
  ],
  "/style.css": [
    "text/css",
    `@font-face{font-family:Inter;src:url(/api/volleyday/fonts/Inter.ttf);font-weight:100 900;font-display:swap}
@font-face{font-family:Thai;src:url(/api/volleyday/fonts/Thai.ttf);font-weight:100 900;font-display:swap}
:root{--ink:#161a32;--sub:#6c7086;--violet:#593cea;--wash:#f0edff;--line:#e4e5ee;--red:#e4334a;--points:38px;--total:53px;--gap:18px}
*{box-sizing:border-box}
body{margin:0;background:#f5f6fb;color:var(--ink);font:14px/1.55 Inter,Thai,sans-serif}
button,a,input,select{font:inherit;color:inherit}
button,a{cursor:pointer;transition:color .15s,background .15s,border-color .15s}
button{border:0;background:none;padding:0;display:flex;align-items:center;justify-content:center}
button:disabled{cursor:default}
a{color:var(--violet);text-decoration:none}
a:hover{text-decoration:underline}
[hidden]{display:none!important}
:focus-visible{outline:3px solid #9c8dfc;outline-offset:-2px}
.icon{width:19px;height:19px;flex:none;vertical-align:middle}
.wrap{margin-inline:auto;width:min(1192px,93%)}
header{background:white;border-bottom:1px solid var(--line)}
.bar,nav,.actions,.brand,.sync,.primary,.secondary{display:flex;align-items:center}
.bar{height:76px;gap:62px}
.brand{font-size:26px;letter-spacing:-1.5px;font-weight:850;font-style:italic;color:#151832}
.brand img{margin-right:9px}
.brand span{color:var(--violet)}
.brand:hover,.primary:hover,.secondary:hover{text-decoration:none}
nav{height:100%;gap:32px}
nav button{height:100%;font-size:15px;position:relative;gap:8px;color:#60647a;font-weight:550;white-space:nowrap}
nav button.active,nav button:hover,.sync:hover{color:var(--violet)}
nav button.active:after{content:'';position:absolute;inset:auto 0 -1px;height:3px;border-radius:3px;background:var(--violet)}
#favnum:not(:empty){font-size:11px;padding:1px 6px;border-radius:10px;background:var(--wash);color:var(--violet)}
.actions{margin-left:auto;gap:23px}
.sync{gap:7px;font-size:13px;font-weight:500;color:var(--sub)}
.sync .icon{width:16px}
.sync:disabled .icon{animation:turn 1s linear infinite}
@keyframes turn{to{transform:rotate(360deg)}}
.primary,.secondary{border-radius:10px;font-weight:600;justify-content:center;min-height:41px;padding:8px 17px;gap:8px}
.primary{background:var(--violet);color:white}
.primary:hover{background:#4329c6}
#export>span{margin-left:-8px}
.secondary{border:1px solid #dbd9f1;background:white;color:var(--violet)}
.secondary:hover,.secondary.active{border-color:var(--violet);background:var(--wash)}
main{padding-block:25px 50px}
#hero{border-radius:19px;overflow:hidden;background:#28195f url('/api/volleyday/court.svg') center right / cover no-repeat;color:white;display:flex;align-items:center;height:clamp(157px,14.15vw,182px)}
.heroText{padding:10px 3.2%}
.overline,#stats,#stats span{display:flex;align-items:center;gap:9px}
.overline{color:#e7e1ff;font-size:15px;font-weight:500}
.overline .icon{width:17px}
h1{font-size:clamp(30px,2.8vw,38px);line-height:1.42;margin:6px 0 11px;letter-spacing:-.8px;font-weight:750}
#stats{color:#edeaff;font-size:14px;gap:0}
#stats span{gap:6px}
#stats span+span:before{content:"";height:13px;width:1px;background:#ffffff4a;margin:0 12px 0 18px}
#stats b{color:white;font-size:16px}
#stats .icon{width:16px}
.panel{background:white;border:1px solid var(--line);border-radius:15px;box-shadow:0 2px 4px #1b164403;overflow:hidden}
#rail{margin:18px 0 23px;display:flex;align-items:center;padding:10px 12px;gap:9px}
#rail>button{width:35px;height:44px;flex:none;border-radius:9px;color:#47485d}
#rail>button:hover:enabled{background:var(--wash);color:var(--violet)}
#rail>button:disabled{color:#c4c6d2}
#rail #choose{border:1px solid var(--line);width:44px;margin-right:5px}
#dates{position:relative;min-width:0;flex:auto;display:flex;gap:5px;overflow:auto;scrollbar-width:none}
#dates button{flex:1 0 11.6%;border-radius:10px;height:62px;flex-direction:column;gap:1px;min-width:89px}
#dates button:hover{background:#f7f6ff}
#dates button small{font-size:13px;color:var(--sub);font-weight:500}
#dates button b{font-size:16px;line-height:1.4;font-weight:680}
#dates button.active{background:var(--violet);color:white}
#dates button.active small{color:#ede9ff}
#notice{border-radius:10px;background:#fff3d7;color:#815312;padding:12px 16px;margin-top:16px}
.columns{display:grid;grid-template-columns:264px minmax(0,1fr);gap:24px;align-items:start}
#rail[hidden]+.columns{margin-top:24px}
.sidebox{padding:0 11px 17px}
.sidebar-title{display:flex;align-items:center;gap:9px;font-size:17px;font-weight:670;padding:18px 9px 14px}
.sidebar-title .icon{color:var(--violet);width:21px;height:21px}
.league{width:100%;justify-content:flex-start;gap:11px;padding:0 10px;text-align:left;min-height:43px;border-radius:9px;color:#41455d;font-size:13px;font-weight:520}
.league:hover,.groupHead:hover,.match:hover{background:#fafaff}
.league:first-child{font-size:14px;font-weight:650}
.league.active{color:var(--violet);background:var(--wash);font-weight:650}
em{font-size:12px;color:#828499;font-weight:550;font-style:normal}
.league em{margin-left:auto}
.league.active em{color:inherit}
.gender-filter{margin:15px 8px 0;padding-top:15px;border-top:1px solid var(--line)}
.gender-filter b{font-size:15px;font-weight:630}
#genders,.genderMobile,.period,.exportRow{display:flex;gap:8px;margin-top:12px}
#genders button,.genderMobile button{font-weight:560;color:var(--sub);height:35px;font-size:13px;border-radius:8px;border:1px solid var(--line);flex:1}
#genders button.active,.genderMobile button.active{border-color:#c4baff;background:#f5f3ff;color:var(--violet)}
.timezone{display:flex;align-items:center;justify-content:center;gap:7px;color:var(--sub);font-size:13px;margin-top:16px}
.timezone .icon{width:16px}
.flag{box-sizing:border-box;width:21px;height:15px;display:inline-block;flex:none;border-radius:3px;box-shadow:0 0 0 1px #19183a15}
.Japan{background:radial-gradient(circle,#c60633 32%,white 35%)}
.Italy{background:linear-gradient(90deg,#0c9962 33%,white 33% 67%,#df3046 67%)}
.Poland{background:linear-gradient(white 50%,#de1843 50%)}
.Korea{background:white url('/api/volleyday/korea.svg') center/cover no-repeat}
.toolbar,#statuses,.search,.tab{display:flex;align-items:center}
.toolbar{justify-content:space-between;gap:12px;margin:0 0 15px}
#statuses{gap:5px;overflow:auto;scrollbar-width:none}
.tab{height:41px;gap:7px;border-radius:10px;padding:0 15px;color:#5f6379;font-weight:580;white-space:nowrap}
.tab em{border-radius:6px;font-size:12px;font-weight:640;padding:1px 6px;background:#eaeaf2;color:#686a83}
.tab:hover{background:#eaeaf3}
.tab.live,.tab.live em{color:var(--red)}
.tab.live em{background:#ffe4eb}
.tab.active{color:white;background:var(--ink)}
.tab.active em{background:#ffffff28;color:white}
.tab.live.active{background:var(--red)}
.search,#mobFilter{border:1px solid #dedfea;border-radius:10px;background:white;height:42px;color:#73778d}
.search{padding:0 13px;gap:9px;width:228px}
.search:focus-within{border-color:var(--violet)}
.search input{background:none;border:none;color:var(--ink);outline:none;font-size:13.5px;min-width:0;width:100%}
.search input::placeholder{color:#9395aa}
#mobFilter{display:none}
.group{margin-bottom:16px}
.groupHead{background:#fcfcff;display:flex;align-items:center;width:100%;padding:0 var(--gap) 0 21px;gap:10px;height:53px;justify-content:flex-start}
.groupHead b{font-size:15px;font-weight:680}
.groupHead small{color:#71758c;padding-left:10px;border-left:1px solid #dddfe9;line-height:1.25;font-size:13px}
.groupHead>.icon,.game>.icon{width:17px;height:17px;color:#9598ac;margin-left:8px}
.folded .match{display:none}
.folded .groupHead>.icon{transform:rotate(-90deg)}
.match,.game,.when,.team,.team-logo{display:flex;align-items:center}
.match{border-top:1px solid #ebebf3;min-height:88px}
.star{width:53px;align-self:stretch;flex:none;color:#a6a9bc}
.star .icon{width:20px;height:20px}
.star:hover,.star.active{color:#f1a208}
.star.active .icon{fill:#ffc437}
.game{align-self:stretch;flex:1;min-width:0;justify-content:space-between;text-align:left;padding:12px var(--gap) 12px 0}
.when{flex-direction:column;justify-content:center;width:100px;flex:none;line-height:1.4;gap:4px;position:relative;padding-right:14px}
.when:after{content:'';width:1px;height:42px;background:var(--line);position:absolute;right:0}
.when b{font-size:15px;font-weight:660}
.when small{font-weight:500;color:#71758b;font-size:12px}
.live .when small,.scheduled .when small{padding:1px 9px;border-radius:6px;font-weight:620}
.live .when small{display:flex;align-items:center;color:#db2343;gap:6px;background:#ffedf0}
.live .when small:before{content:'';width:6px;height:6px;background:#ed3451;border-radius:50%}
.scheduled .when small{color:var(--violet);background:var(--wash)}
.scores{display:grid;flex:1;gap:7px;min-width:0;margin:0 10px 0 21px}
.scoreline,.setHeader{display:grid;grid-template-columns:var(--total) repeat(5,var(--points));align-items:center;text-align:center}
.setHeader{margin-left:auto;color:#76798e;font-size:12.5px;font-weight:550}
.setHeader b{font-weight:620}
.scoreline{grid-template-columns:minmax(0,1fr) var(--total) repeat(5,var(--points));line-height:1.35;color:#72758c;font-size:14px;font-weight:480}
.scoreline strong{font-weight:750;color:var(--ink);font-size:17px;align-self:stretch;display:flex;align-items:center;justify-content:center}
.live .scoreline strong{color:var(--red)}
.scoreline strong.muted,.muted{color:#c2c5d3;font-weight:430}
.winner{color:#292c45;font-weight:670}
.team{gap:11px;min-width:0;font-weight:590;font-size:14px;color:#262943;text-align:left}
.team>span:last-child{overflow-wrap:anywhere}
.team-logo{position:relative;width:25px;height:25px;flex:none;justify-content:center;background:#eeebff;border-radius:50%;color:#5743bf;font-size:12px}
.team-logo img{position:absolute;background:white;width:100%;height:100%;inset:0;object-fit:contain}
.footnote{color:var(--sub);font-size:12px;text-align:center;margin-top:22px}
.empty{min-height:235px;text-align:center;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:30px;gap:16px}
.empty>.icon{width:32px;height:32px;color:var(--violet)}
dialog{width:min(560px,94vw);max-height:87vh;border:none;padding:0;background:white;box-shadow:0 18px 100px #12094539;border-radius:19px;color:var(--ink)}
body:has(dialog[open]){overflow:hidden}
dialog::backdrop{background:#13143365;backdrop-filter:blur(3px)}
.dialogHeader{position:sticky;top:0;z-index:1;background:white;padding:18px 24px 14px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between}
#dialogBody{padding:20px 24px 26px}
h2{font-size:20px;margin:0}
#close{border-radius:50%;background:#f3f3fb;width:32px;height:32px}
#close:hover{color:var(--violet)}
.detail{--points:30px;--total:38px;border-radius:12px;border:1px solid var(--line);overflow:hidden}
.detail .groupHead{padding-inline:13px;background:#f6f6fb;height:42px}
.detail .scores{margin:16px 13px;gap:12px}
.detail .team{font-size:13px}
.detail .scoreline{font-size:13px}
dl{display:grid;grid-template-columns:minmax(92px,30%) 1fr;row-gap:10px;column-gap:10px;margin:20px 0}
dt{color:var(--sub)}
dd{margin:0;font-weight:540}
dt,dd{overflow-wrap:anywhere}
dd .icon,.sourceRow .icon,.origin .icon{width:14px;height:14px}
.hint{font-size:13px;color:#686d83;line-height:1.75;margin:0 0 15px}
.origin{margin-bottom:20px;font-weight:600}
details{border-top:1px solid var(--line);padding-top:16px}
summary{font-weight:600;cursor:pointer}
.raw{font-size:12px;grid-template-columns:37% 1fr}
.raw dd{white-space:pre-wrap}
.sourceRow{display:flex;align-items:center;gap:15px;border-top:1px solid var(--line);padding:12px 0;font-weight:570}
.sourceRow small{color:var(--sub);display:block;font-weight:420;font-size:12px;margin-top:3px}
.sourceRow b{white-space:nowrap;font-weight:610;margin-left:auto}
.formLabel{display:block;font-weight:650}
.formLabel input,.formLabel select{display:block;background:white;border-radius:9px;border:1px solid #dcdeed;padding:11px 12px;margin-top:8px;width:100%;font-size:15px;font-weight:450}
.exportRow,.period{margin-block:18px}
.period button,.exportRow a{flex:auto}
.wide{margin-top:18px;width:100%}
hr{margin:22px 0 17px;border:0;border-bottom:1px solid var(--line)}
#toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);padding:13px 20px;background:var(--ink);color:white;border-radius:12px;max-width:94vw;width:max-content;box-shadow:0 6px 10px #170f3820;z-index:2}
@media(max-width:1180px){
 .bar{gap:35px}nav{gap:22px}.columns{grid-template-columns:238px minmax(0,1fr);gap:18px}
 .league{font-size:12px;padding-inline:8px;gap:8px}
 .search{width:190px}.tab{padding:0 9px;gap:5px}
 .actions{gap:15px}.when{width:86px}.star{width:46px}
 .scores{margin-left:15px}
 :root{--points:34px;--total:43px;--gap:13px}
}
@media(max-width:1050px){
 .sync span{display:none}.bar{gap:30px}
 nav button{font-size:14px}.columns{display:block}aside{display:none}
 #mobFilter{display:flex;width:42px;flex-shrink:0}
 #mobFilter.selected{color:var(--violet);border-color:var(--violet)}
 .search{margin-left:auto;width:205px}
 #dates button{flex-basis:10.5%}
 .tab{padding:0 12px}
 .toolbar{gap:10px}
 #hero{background-position:68% center}
}
@media(max-width:875px){
 .wrap{width:94%}
 .bar{height:auto;gap:0;flex-wrap:wrap;padding-top:13px}
 nav{width:100%;order:3;height:51px;margin-top:5px;gap:28px}
 .sync span{display:block}
 #stats{font-size:13px}
 .search{min-width:0}
 .tab{padding:0 9px;font-size:13px}
 #rail{padding:8px;gap:4px}
 #dates button{min-width:77px}
 #hero{background-position:77% center}
 main{padding-top:17px}
}
@media(max-width:720px){
 .brand{font-size:23px}.brand img{width:30px;height:30px;margin-right:5px}
 .actions{gap:10px}
 .sync span,#export>span{display:none}
 .sync{width:32px}
 .sync .icon{width:18px}
 #export{font-size:13px;gap:6px;padding:7px 12px;min-height:36px}
 #export .icon{width:16px}
 nav{gap:10px;justify-content:space-around}
 nav button{font-size:13px;gap:5px}
 nav button .icon{width:16px}
 #hero{height:138px;border-radius:14px;background-position:82% center}
 .overline{font-size:13px}
 #stats span:last-child{display:none}
 #stats span+span:before{margin:0 6px 0 12px}
 h1{font-size:27px;margin:3px 0 6px}
 .heroText{padding-left:20px}
 .toolbar{flex-wrap:wrap;gap:10px;margin-bottom:12px}
 #statuses{width:100%;order:3;gap:4px;justify-content:space-between}
 .tab{height:36px;font-size:13px;padding:0 9px;flex:auto;gap:4px}
 .tab em{font-size:11px;padding:0 4px}
 .tab .icon{width:16px}
 .search{flex:1}
 #rail{margin:12px 0 14px;padding:6px 7px;border-radius:12px}
 #dates button{min-width:70px;height:53px;border-radius:8px}
 #dates button b{font-size:14px}
 #dates button small{font-size:12px}
 #rail #previous,#rail #next{display:none}
 #rail #choose{width:36px;margin:0;border:none}
 .match{min-height:80px}
 .when{width:76px;padding-right:8px}
 .when b{font-size:13px}
 .when small,.live .when small,.scheduled .when small{font-size:11px;gap:3px;padding:2px 5px}
 .live .when small:before{height:4px;width:4px}
 .star{width:38px}
 .scores{margin:0 6px 0 10px}
 .team{font-size:13px;gap:7px}
 .team-logo{width:22px;height:22px}
 .groupHead{height:46px;padding-left:14px;gap:6px}
 .groupHead b{font-size:14px}
 .groupHead>.icon,.game>.icon{margin-left:2px;width:15px}
 .groupHead small{display:none}
 .scoreline{font-size:13px}
 .scoreline strong{font-size:15px}
 :root{--points:27px;--total:36px;--gap:10px}
}
@media(max-width:530px){
 #hero{height:122px;background-size:auto 100%;background-position:calc(100% + 76px) center}
 .heroText{padding-left:15px}
 #stats{font-size:12px}
 #stats b{font-size:13px}
 h1{font-size:24px}
 .overline{font-size:12px;gap:6px}
 .overline .icon{width:15px}
 #dates{gap:3px}
 #dates button{min-width:65px}
 .tab{font-size:12.5px;padding:0 6px}
 .tab .icon{display:none}
 .match{min-height:78px}
 .when{width:63px}
 .when:after,.game>.icon{display:none}
 .star{width:29px}
 .star .icon{width:16px}
 .game{padding-right:7px}
 .team{font-size:11.5px;gap:5px;font-weight:580}
 .team-logo{width:19px;height:19px}
 .groupHead{padding:0 7px 0 10px;height:44px}
 .groupHead>.icon{display:none}
 .groupHead b{font-size:12.5px;line-height:1.3;text-align:left}
 .groupHead .flag{width:17px;height:12px}
 .scoreline,.setHeader,.detail .scoreline{font-size:11px}
 .scores{margin:0;gap:9px}
 .scoreline strong{font-size:14px}
 :root,.detail{--total:26px;--points:20px}
 #dialogBody{padding:16px}
 .dialogHeader{padding:12px 16px}
 h2{font-size:18px}
 .detail .scores{margin:12px 8px}
 .detail .groupHead{padding:0 8px}
 .detail .team{font-size:12px}
 .exportRow a{padding:9px 12px}
}
@media(max-width:400px){
 #hero{background-position:calc(100% + 98px) center}
 nav{gap:2px}nav button{font-size:12px}
 .tab{padding:0 4px;font-size:12px}
 :root{--total:23px;--points:18px}
 h1{font-size:22px}
 .star{width:26px}
 .when{width:61px;padding-right:4px}
 .team{font-size:11px}
 .team-logo{width:16px;height:16px}
}
.when small{white-space:nowrap}
.when small i{display:none;font-style:normal}
@media(max-width:1180px){.live .when small{font-size:11px;padding:2px 5px;gap:4px}}
@media(max-width:720px){
 .live .when small span{display:none}
 .live .when small i{display:inline}
 .live .when small{padding-inline:8px}
 #dates{scroll-snap-type:x mandatory;gap:4px}
 #dates button{flex:0 0 calc((100% - 20px)/6);min-width:0;scroll-snap-align:center}
 .team{line-height:1.42}
}
@media(max-width:530px){
 #hero{background-image:linear-gradient(90deg,#241758e6 0%,#2b1b79b3 46%,#39249400 69%),url('/api/volleyday/court.svg');background-size:100% 100%,auto 100%;background-position:center,calc(100% + 82px) center}
 #dates button{flex-basis:calc((100% - 16px)/5)}
 .when{padding-right:4px;width:54px}
 .team{font-size:12px}
 .groupHead>.setHeader{font-size:11px}
}
@media(max-width:400px){
 #dates button{flex-basis:calc((100% - 12px)/4)}
 #hero{background-position:center,calc(100% + 98px) center}
 .team{font-size:11.5px}
 .when b{font-size:12px}
}
body{font-size:1rem}
nav button,.primary,.secondary,.league,.tab,.when small,.search input,.hint{font-size:.875rem}
.tab em,.league em,.setHeader,.sourceRow small,.footnote{font-size:.8125rem}
.league{min-height:45px}
#dates button small,.live .when small,.scheduled .when small,.sync{font-size:.875rem}
.when{padding-right:10px}
.live .when small,.scheduled .when small{padding:2px 6px}
.sourceRow,.raw{font-size:.875rem}
.formLabel select{appearance:none;background:white url('/api/volleyday/down.svg') no-repeat right 14px center;background-size:18px;padding-right:35px}
@media(max-width:1180px){.league,.sync{font-size:.8125rem}.live .when small,.scheduled .when small{font-size:.75rem}}
@media(max-width:720px){
 #dates button small,#statuses .tab{font-size:.8125rem}
 #statuses .tab em,.scoreline,.detail .scoreline,.scoreline .team,.detail .team,.when b,.when small,.setHeader,.groupHead .setHeader{font-size:.75rem}
 .team{font-size:.875rem}
 .when{padding-right:4px}
 .groupHead b{font-size:.875rem}
 nav button{font-size:.8125rem}
 .sourceRow{font-size:.875rem}
}
@media(max-width:410px){nav button{font-size:.75rem} #statuses .tab{font-size:.75rem}}

/* Country and competition navigation */
#collections,#categories,#categories button{display:flex;align-items:center}
#collections{margin-top:16px;gap:10px;justify-content:space-between}
#categories{gap:6px}
#categories button{gap:8px;border-radius:10px;color:#505573;font-weight:640;padding:10px 14px}
#categories button:hover{background:#ebe8fb}
#categories button.active{background:#e9e4ff;color:#4a2bd0}
#categories em{font-weight:620;color:inherit;background:#fff9;padding:1px 6px;border-radius:5px}
#country{appearance:none;background:white url('/api/volleyday/down.svg') no-repeat right 12px center;background-size:16px;border-radius:10px;border:1px solid #dcdeed;padding:10px 36px 10px 14px;max-width:240px;font-weight:550;color:#373b56;cursor:pointer}
#rail{margin-top:11px}
#rail #entire{width:62px;border:1px solid var(--line);font-weight:620}
#rail #entire.active{color:white;background:var(--violet);border-color:var(--violet)}
.Thailand{background:linear-gradient(#b91030 16.7%,white 16.7% 33.3%,#251f61 33.3% 66.7%,white 66.7% 83.3%,#b91030 83.3%)}
.flag.region{display:inline-flex;align-items:center;justify-content:center;box-shadow:none;font-size:19px;line-height:1;overflow:visible}
#leagues{overflow-y:auto;max-height:62vh;scrollbar-width:thin;scrollbar-color:#d3d2e6 transparent}
.league{padding-block:8px;line-height:1.35}
.league span{overflow-wrap:anywhere}
.league small{display:block;color:#6e7186;margin-top:4px;font-size:12px;font-weight:460}
.gender-filter{border-top:0;margin:0 5px 10px;padding:0 0 13px;border-bottom:1px solid var(--line)}
.sidebox .gender-filter b{display:none}
#genders{margin-top:0}
.mobileLeagues{max-height:47vh;overflow:auto;margin-bottom:16px}
.groupHead{height:auto;min-height:53px;padding-block:10px}
.groupHead b{text-align:left;overflow-wrap:anywhere;line-height:1.4}
.groupHead small,.groupHead .setHeader{flex-shrink:0}
.sex{font:550 .78rem Thai,sans-serif;color:#6246c6;background:#f0edff;display:inline-block;padding:1px 7px;border-radius:6px;vertical-align:middle}
#list h3{font-size:15px;margin:18px 0 10px}
.national{gap:10px;padding:30px 16px}
.national>.flag{width:42px;height:28px;margin-bottom:8px}
.national>b{font-size:17px}
.national .secondary{margin-top:8px}
.futureNotice{padding:18px 22px;background:#f5f3ff;border-radius:12px;margin-top:10px}
.futureNotice p{margin:6px 0;color:#525772}
.futureNotice a{font-weight:600}
.futureNotice .icon{width:15px}
@media(max-width:720px){
 #collections{flex-wrap:wrap;gap:8px;margin-top:12px}
 #categories{width:100%;justify-content:space-between;gap:3px}
 #categories button{flex:auto;padding:9px 2px;gap:5px;font-size:13px;white-space:nowrap}
 #categories button .icon{width:16px}
 #categories .flag{width:17px;height:12px}
 #categories em{font-size:11px;padding:2px 4px}
 #country{width:100%;max-width:none;font-size:13px;padding-block:8px}
 #rail #entire{width:45px;font-size:12px}
 .groupHead{min-height:45px;padding-block:7px}
 .groupHead .sex{font-size:11px;padding:1px 4px}
}
@media(max-width:420px){
 #categories button .icon{display:none}
 #categories button{font-size:12px;gap:3px}
 #dates button{flex-basis:calc((100% - 8px)/3)}
}

.dateTools,.dateTools label,.dateTools button,.analysisTop,.analysisTop>div,.streak,.auditLeague{display:flex;align-items:center}
.dateTools{gap:14px;margin-top:17px;flex-wrap:wrap}
.dateTools label,.dateTools button{background:#fff;border:1px solid var(--line);border-radius:11px;color:var(--violet);gap:8px;padding:0 14px;font-weight:650;height:42px}
.dateTools select{background:transparent;border:none;max-width:100%;font-size:14px;color:var(--ink);cursor:pointer;min-height:39px}
.dateTools button{margin-left:auto}
.dateTools button:hover,.dateTools label:focus-within{border-color:var(--violet)}
#periodInfo{color:var(--sub);font-weight:550;font-size:13px}
#analysis{margin:18px 0 12px;font-size:13px}
.analysisTop,.auditLeague{justify-content:space-between;gap:6px}
.analysisTop>div{background:#f2f3f9;padding:3px;border-radius:10px}
.analysisTop button{padding:6px 10px;font-weight:600;border-radius:8px;color:var(--sub)}
.analysisTop button.active{background:white;color:var(--violet);box-shadow:0 1px 5px #181d4014}
.duo{display:grid;grid-template-columns:1fr 1fr;gap:9px;margin:14px 0 7px}
.formCard{display:flex;flex-direction:column;min-width:0;overflow-wrap:anywhere;padding:13px;background:#f5f4fe;border-radius:13px}
.formCard strong{font-size:14px;line-height:1.45}
.formCard small{font-size:12px;margin:4px 0 auto;color:var(--sub)}
.formCard .icon,.pastGame .icon{width:12px;height:12px}
.streak{gap:3px;flex-wrap:wrap;margin:10px 0;font-size:11px;color:var(--sub)}
.streak b,.pastGame b{display:inline-flex;align-items:center;justify-content:center;min-width:21px;min-height:23px;border-radius:6px;font-size:11px;font-weight:750}
.W{background:#d2f5e7;color:#046647}
.L{background:#ffe2e5;color:#af2039}
#analysis .hint{font-size:12px;margin:8px 0}
.compare{border-collapse:collapse;width:100%;table-layout:fixed;margin:10px 0 13px;font-variant-numeric:tabular-nums}
.compare td,.compare th{text-align:center;padding:7px 2px;font-weight:650;overflow-wrap:anywhere}
.compare th{width:39%;color:var(--sub);font-weight:500}
.compare tr:nth-child(odd){background:#f6f7fb}
#analysis details,#audit details{padding:10px 0;overflow-wrap:anywhere}
#analysis summary,#audit summary{line-height:1.75}
#analysis details[open] summary,#audit details[open]>summary{color:var(--violet);margin-bottom:8px}
.pastGame{display:grid;grid-template-columns:74px minmax(0,1fr) 43px;align-items:center;gap:9px;padding:8px 0;border-top:1px solid var(--line)}
.pastGame small,.auditLeague small{display:block;font-size:12px;line-height:1.7;color:var(--sub);white-space:pre-wrap}
.pastGame b{font-size:13px}
.gapNote{padding:9px 13px;border-radius:9px;background:#fff5df;color:#774509}

#audit .hint{margin:6px 0 12px}
.auditLine{display:grid;grid-template-columns:minmax(0,1fr) 85px 62px;align-items:center;font-size:13px;overflow-wrap:anywhere;gap:3px 6px;padding:6px 0}
.auditLine progress{width:100%;grid-column:1/-1;height:5px;accent-color:var(--violet)}
.auditLine small,.auditLine b{text-align:right;font-variant-numeric:tabular-nums}
.auditLine small{color:var(--sub);font-size:12px}
.auditLine b,.auditLeague b{color:var(--violet)}
.auditGrid{margin:8px 0 16px}
.auditLeague{width:100%;text-align:left;padding:10px 2px;border-top:1px solid var(--line);overflow-wrap:anywhere}
.auditLeague:hover{background:#f7f7fb}
.auditLeague b{flex:none}
@media(max-width:650px){
 .dateTools{gap:7px;margin-top:12px}
 .dateTools label,.dateTools button{padding:0 9px;font-size:13px;gap:5px}
 .dateTools select{font-size:13px}
 #periodInfo{width:100%;order:3;font-size:12px}
 .formCard{padding:10px 9px;font-size:12px}
 .formCard strong{font-size:13px}
 .compare{font-size:12px}
 .analysisTop button{padding:6px 7px;font-size:12px}
 .streak b{min-width:19px}
}
@media(max-width:365px){.dateTools .icon{display:none}.analysisTop button{padding:6px 4px}}


.autoBox{border:1px solid #dfd9ff;background:#f6f5ff;border-radius:14px;padding:14px;margin:14px 0;font-size:13px}
.autoBox>div,.autoRange,.fieldTools{display:flex;align-items:center;justify-content:space-between;gap:8px}
.autoBox>div{flex-wrap:wrap}
.autoBox button{gap:5px;color:var(--violet);font-weight:600;font-size:12px}
.autoBox .icon{width:15px;height:15px}
.autoBox p{margin:6px 0;color:#4c5066}
.autoBox small{font-size:12px;color:#555b76}
.autoBox progress{width:100%;height:8px;accent-color:var(--violet)}
#audit .autoBox details{margin-top:9px;padding:8px 0 0}
.autoRange{font-size:12px;line-height:2}
.fieldTools{margin-top:14px}
.fieldTools input,.fieldTools select{border:1px solid #d8d9e6;border-radius:9px;padding:9px;background:#fff;font:inherit;font-size:13px;min-width:0}
.fieldTools input{flex:1}
.fieldTools select{width:125px}
.validationRow{display:grid;grid-template-columns:minmax(0,1fr) 50px 48px 54px;gap:4px;align-items:center;font-size:13px;font-variant-numeric:tabular-nums;text-align:right;padding:9px 3px;border-bottom:1px solid var(--line)}
.validationRow>:first-child{text-align:left;overflow-wrap:anywhere}
.validationRow small{display:block;color:var(--sub)}
.validationRow.label{background:#f4f2ff;color:var(--violet);margin-top:6px}
.validationRow b{font-weight:600}
#columnRows{max-height:43vh;overflow:auto;overscroll-behavior:contain}
@media(max-width:520px){.validationRow{font-size:12px;grid-template-columns:minmax(0,1fr) 40px 38px 46px}.autoBox{padding:11px}.autoBox>div{gap:5px}.fieldTools select{width:104px}}


.accountBar{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap}


@media(max-width:430px){.accountBar{font-size:12px;gap:4px}}

.rally-back{display:inline-flex;align-items:center;min-height:34px;color:#155144;font-weight:650;margin-bottom:10px}
`
  ],
  "/app.js": [
    "text/javascript",
    `"use strict";
const $ = s => document.querySelector(s);
const icons = {
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4M8 14h.2M12 14h.2M16 14h.2M8 17h.2M12 17h.2"/>',
  star:'<path d="m12 2 3.1 6.3 6.9 1-5 4.9 1.2 6.9-6.2-3.3-6.2 3.3L7 14.2 2 9.3l6.9-1z"/>',
  db:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  trophy:'<path d="M7 3h10v6a5 5 0 0 1-10 0ZM7 5H3v2q0 5 5 5M17 5h4v2q0 5-5 5M12 14v4m-4 3h8m-7-1q3-3 6 0"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  refresh:'<path d="M21 11a9 9 0 1 0-2.7 7.5M21 4v7h-7"/>',
  left:'<path d="m15 6-6 6 6 6"/>', right:'<path d="m9 6 6 6-6 6"/>',
  down:'<path d="m6 9 6 6 6-6"/>', close:'<path d="M6 6l12 12M18 6 6 18"/>',
  search:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
  sliders:'<path d="M4 7h9m4 0h3M4 17h3m4 0h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  link:'<path d="M14 3h7v7M21 3l-10 10m-1-8H5q-2 0-2 2v12q0 2 2 2h12q2 0 2-2v-5"/>',
  radio:'<circle cx="12" cy="12" r="2"/><path d="M8 8q-4 4 0 8M16 8q4 4 0 8M5 5q-7 7 0 14M19 5q7 7 0 14"/>'
};
const icon = name => \`<svg viewBox="0 0 24 24" class="icon" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">\${icons[name]}</svg>\`;
document.querySelectorAll('[data-icon]').forEach(el => el.outerHTML = icon(el.dataset.icon));
const esc = s => String(s ?? '–').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const codes = {Albania:'AL',Argentina:'AR',Austria:'AT',Australia:'AU',Bahamas:'BS',Belarus:'BY',Belgium:'BE',Brazil:'BR',Bulgaria:'BG',Chile:'CL',China:'CN',Croatia:'HR',Cyprus:'CY',Czechia:'CZ',Denmark:'DK',Egypt:'EG',Estonia:'EE',Finland:'FI',France:'FR',Germany:'DE',Greece:'GR',Hungary:'HU',Iceland:'IS',Iran:'IR',Israel:'IL',Italy:'IT',Japan:'JP',Kazakhstan:'KZ',Lebanon:'LB',Maldives:'MV',Netherlands:'NL',Norway:'NO',Poland:'PL',Portugal:'PT',Qatar:'QA',Romania:'RO',Russia:'RU',Serbia:'RS',Slovakia:'SK',Slovenia:'SI','South Korea':'KR',Spain:'ES',Sweden:'SE',Switzerland:'CH',Thailand:'TH',Turkiye:'TR',USA:'US',India:'IN',Ukraine:'UA',Philippines:'PH',Canada:'CA',Vietnam:'VN',Indonesia:'ID',Mexico:'MX',Taiwan:'TW',Malaysia:'MY',Peru:'PE'};
const countries = {International:'นานาชาติ',Europe:'ยุโรป',Asia:'เอเชีย',Africa:'แอฟริกา',World:'ทั่วโลก',England:'อังกฤษ'};
const displayNames=new Intl.DisplayNames('th',{type:'region'});
for(const [c,code] of Object.entries(codes)) countries[c]=displayNames.of(code);
const flag = (c='International') => {
  const label=esc(countries[c]||c);
  const style=({Thailand:'Thailand',Italy:'Italy',Japan:'Japan',Poland:'Poland','South Korea':'Korea'})[c];
  const glyph=style?'':codes[c]?[...codes[c]].map(l=>String.fromCodePoint(l.charCodeAt(0)+127397)).join(''):'🌐';
  return \`<span aria-label="\${label}" title="\${label}" role="img" class="flag \${style||'region'}">\${glyph}</span>\`;
};
const leagueId=m=>[m.source,m.country,m.league,m.gender].join('|');
const scopes={all:'ทั่วโลก',league_th:'ลีกไทย',national_th:'ทีมชาติไทย'};
const initialCategory=new URLSearchParams(location.search).get('category');
const requestedDay=new URLSearchParams(location.search).get('date');
let category=Object.hasOwn(scopes,initialCategory)?initialCategory:'all', country='', entire=category!=='all', limit=100;
const belongs=(m,k=category)=>k==='all'||(k==='league_th'?m.source==='th_domestic':m.raw.thai_national===true);
const leagueTitle=m=>m.source==='th_domestic'?'ไทยแลนด์ลีก':leagueName(m.league);
const labels = {all:'ทั้งหมด',live:'กำลังแข่ง',scheduled:'ยังไม่เริ่ม',finished:'จบแล้ว',postponed:'เลื่อนแข่ง',cancelled:'ยกเลิก',unknown:'รอยืนยัน'};
const link = (url, text) => /^https?:\\/\\//i.test(url) ? \`<a target="_blank" rel="noopener noreferrer" href="\${esc(url)}">\${esc(text)} \${icon('link')}</a>\` : esc(text);
function fmt(day, options) {
  return new Date(day).toLocaleDateString('th-TH', {timeZone:'Asia/Bangkok', ...options});
}
const dayLabel = date => fmt(date, {day:'numeric',month:'short'});
const fullDay = date => fmt(date,{weekday:'long',day:'numeric',month:'long',year:'numeric'});
const at = date => date ? new Date(date).toLocaleTimeString('th-TH',{timeZone:'Asia/Bangkok', hour:'2-digit',minute:'2-digit'}) : '–';
const active = yes => yes ? 'active' : '';
const nameOf = name => name.replace(/\\b[A-Z]{5,}\\b/g,s=>s[0]+s.slice(1).toLowerCase());
const leagueName = name => name.replace('Regular Season ','').replace(' Mężczyzn','');
const sex = g => g === 'M' ? 'ชาย' : g === 'F' ? 'หญิง' : '–';
let data, day=requestedDay, days, pollId, toastId, logos = {}, mode='all', league='', gender='', statusKey='all', search='';
let saved = new Set();
try { saved = new Set(JSON.parse(localStorage.getItem('volleyday-favs') || '[]')); } catch {}
const collapsed = new Set();

function tell(text) {
  $('#toast').textContent = text;
  $('#toast').hidden = false;
  clearTimeout(toastId);
  toastId = setTimeout(() => $('#toast').hidden=true, 3800);
}
function dialog(title, content) {
  const d = $('#modal');
  $('#modal h2').textContent = title;
  $('#dialogBody').innerHTML = content;
  if (!d.open) d.showModal();
  d.scrollTop = 0;
}
$('#close').onclick = () => $('#modal').close();
$('#modal').onclick = e => {
  if (e.target !== $('#modal')) return;
  const box = e.target.getBoundingClientRect();
  if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) e.target.close();
};

function mark(m, side) {
  const url = m[side+'_logo'], src = logos[url] ? '/api/volleyday'+logos[url] : url;
  const initials = m[side].split(' ').slice(0,2).map(w=>w[0]).join('').toUpperCase();
  return \`<span class="team-logo"><small>\${esc(initials)}</small>\${src && /^https:\\/\\/|^\\/api\\/volleyday\\/teams\\//.test(src) ? \`<img alt="" src="\${esc(src)}" loading="lazy">\` : ''}</span>\`;
}
document.addEventListener('error', e => { if(e.target.closest?.('.team-logo')) e.target.remove(); }, true);

function dateRail() {
  const ix = days.indexOf(day);
  $('#dates').innerHTML = days.map((d,i)=>\`<button class="\${active(!entire&&d===day)}" data-day="\${d}" aria-pressed="\${!entire&&d===day}"><small>\${!data.period && i === 0 ? 'วันนี้' : !data.period && i===1 ? 'พรุ่งนี้' : fmt(d,{weekday:'long'}).replace(/^วัน/,'')}</small><b>\${dayLabel(d)}</b></button>\`).join('');
  $('#entire').disabled=false;
  $('#entire').classList.toggle('active',entire);
  $('#entire').setAttribute('aria-pressed',String(entire));
  $('#previous').disabled = ix <= 0;
  $('#next').disabled = ix === days.length-1;
  const rail = $('#dates'), selected = $('#dates .active');
  if(selected) rail.scrollLeft = selected.offsetLeft - (rail.offsetWidth-selected.offsetWidth)/2;
}
function changeDay(d) {
  if (!days.includes(d)) return;
  day=d; entire=false;syncAddress();
  mode='all';
  statusKey='all'; collapsed.clear();
  render();
}
function clearFilters() {
  league=gender=country=search=$('#search').value='';
  statusKey='all';
  collapsed.clear();
}
function setCategory(k) {
  category=k; mode='all'; day=data.today; entire=!!data.period||k!=='all';
  syncAddress();
  clearFilters();render();
}
function collectionBar() {
  const bar=$('#collections');
  bar.hidden=mode==='stars';
  $('#categories').innerHTML=Object.entries(scopes).map(([k,v])=>{
    const n=data.matches.filter(m=>belongs(m,k)).length;
    return \`<button data-category="\${k}" class="\${active(k===category)}" aria-pressed="\${k===category}" title="รวมทุกวัน \${n} คู่">\${k==='league_th'?flag('Thailand'):k==='national_th'?icon('trophy'):icon('grid')}\${v}<em>\${n}</em></button>\`
  }).join('');
  const places=[...new Set(data.matches.map(m=>m.country))].sort((a,b)=>(countries[a]||a).localeCompare(countries[b]||b,'th'));
  const picker=$('#country');
  picker.hidden=category!=='all';
  if(!places.includes(country)) country='';
  picker.innerHTML='<option value="">ทุกประเทศและภูมิภาค</option>'+places.map(c=>\`<option value="\${esc(c)}" \${country===c?'selected':''}>\${esc(countries[c]||c)}</option>\`).join('');
}
function byDate() {
  return data.matches.filter(m => mode==='stars'?saved.has(m.key):
    belongs(m) && (!country||m.country===country) && (entire||m.date===day));
}
function matching(m) {
  return (!gender || gender === m.gender) && (!league || league === leagueId(m))
    && (!search || [m.home,m.away,m.league,leagueTitle(m),m.country,countries[m.country],m.raw.thai_national?'ทีมชาติไทย':'',m.raw.hname,m.raw.aname,m.raw.home_short,m.raw.away_short].join(' ').toLowerCase().includes(search));
}
function leagueButtons(rows) {
  const filtered = rows.filter(m=> !gender || m.gender === gender);
  const groups=new Map(),counts=new Map();
  for(const m of filtered){
    const id=leagueId(m);
    groups.set(id,m);counts.set(id,(counts.get(id)||0)+1);
  }
  if(league&&!groups.has(league)){
    const saved=data.matches.find(m=>leagueId(m)===league);
    if(saved)groups.set(league,saved);else league='';
  }
  const ids=[...groups.keys()].sort((a,b)=>{
    const left=groups.get(a),right=groups.get(b);
    return Number(right.country==='Thailand')-Number(left.country==='Thailand')||left.country.localeCompare(right.country)||left.league.localeCompare(right.league);
  });
  return ['',...ids].map(l=>{
    const first=groups.get(l);
    return \`<button data-league="\${esc(l)}" class="league \${active(league===l)}" aria-pressed="\${league===l}">\${l?flag(first.country):icon('grid')}<span>\${l?esc(leagueTitle(first))+'<small>'+esc(countries[first.country]||first.country)+' · '+sex(first.gender)+'</small>':'ทุกลีก'}</span><em>\${l?counts.get(l)||0:filtered.length}</em></button>\`;
  }).join('');
}
function genderButtons(){
  return ['','M','F'].map(g=>\`<button data-gender="\${g}" class="\${active(g===gender)}" aria-pressed="\${g===gender}">\${g ? sex(g) : 'ทั้งหมด'}</button>\`).join('');
}
function scoreRow(m,side) {
  const other = side === 'home' ? 'away' : 'home';
  const total = m[side+'_score'];
  const result = [1,2,3,4,5].map(i=>{
    const pts = m[side+'_set'+i], vs = m[other+'_set'+i];
    return \`<span class="\${pts==null ? 'muted' : pts>vs && vs!=null ? 'winner' : ''}">\${pts??'–'}</span>\`;
  }).join('');
  const title = m.raw[side+'_note'] || nameOf(m[side]);
  return \`<span class="scoreline"><span class="team">\${mark(m,side)}<span>\${esc(title)}</span></span><strong class="\${total==null?'muted':''}">\${total??'–'}</strong>\${result}</span>\`;
}
function match(m) {
  const fav = saved.has(m.key);
  const tip = fav ? 'นำออกจากรายการโปรด' : 'เพิ่มในรายการโปรด';
  return \`<div class="match \${m.status}">
    <button class="star \${active(fav)}" data-save="\${esc(m.key)}" aria-label="\${tip} \${esc(m.home)}" title="\${tip}" aria-pressed="\${fav}">\${icon('star')}</button>
    <button class="game" data-game="\${esc(m.key)}">
      <span class="when"><b>\${esc(m.time || 'รอเวลา')}</b><small>\${m.raw.time_conflict ? 'รอยืนยันเวลา' : m.stale ? 'ข้อมูลเดิม' : m.raw.time_basis==='provider_schedule' ? 'ตามตาราง' : m.status==='live' ? '<span>กำลังแข่ง</span><i>สด</i>' : labels[m.status]}</small></span>
      <span class="scores">\${scoreRow(m,'home')}\${scoreRow(m,'away')}</span>\${icon('right')}
    </button>
  </div>\`;
}
const setHeader = '<span class="setHeader"><b>เซต</b><span>1</span><span>2</span><span>3</span><span>4</span><span>5</span></span>';
function group(list) {
  const m = list[0], id = m.date+'_'+leagueId(m);
  return \`<section class="panel group \${collapsed.has(id)?'folded':''}">
    <button class="groupHead" data-collapse="\${esc(id)}" aria-expanded="\${!collapsed.has(id)}">
      \${flag(m.country)}<b>\${esc(leagueTitle(m))} <span class="sex">\${sex(m.gender)}</span></b><small>\${esc(countries[m.country]||m.country)}</small>\${setHeader}\${icon('down')}
    </button>
    \${list.map(match).join('')}
  </section>\`;
}
function results(more=false) {
  if(!more) limit=100;
  const rows = byDate().filter(matching);
  $('#statuses').innerHTML = Object.keys(labels).filter((k,i)=>i<4 || rows.some(m=>m.status===k) || statusKey===k).map(k=>{
    const count = k==='all' ? rows.length : rows.filter(m=>m.status===k).length;
    return \`<button class="tab \${k} \${active(k===statusKey)}" data-status="\${k}" aria-pressed="\${k===statusKey}">\${k==='live'?icon('radio'):''}\${labels[k]} <em>\${count}</em></button>\`;
  }).join('');
  const available = rows.filter(m => statusKey==='all' || m.status===statusKey);
  const matches=available.slice(0,limit);
  let body = '';
  for (const date of new Set(matches.map(m=>m.date))) {
    if (mode==='stars'||entire) body += \`<h3>\${fullDay(date)}</h3>\`;
    const groups = new Map();
    for (const m of matches.filter(m=>m.date===date)) {
      if (!groups.has(leagueId(m))) groups.set(leagueId(m), []);
      groups.get(leagueId(m)).push(m);
    }
    for (const list of groups.values()) body+=group(list);
  }
  if(matches.length<available.length)body+=\`<button id="more" class="secondary wide">ดูเพิ่มอีก \${Math.min(100,available.length-matches.length)} คู่ จากทั้งหมด \${available.length} คู่</button>\`;
  if (!body && category==='national_th' && mode!=='stars' && !byDate().length) {
    const windowText=entire?dayLabel(data.today)+' – '+dayLabel(data.end):fullDay(day);
    const missing=['fivb','world'].some(k=>!data.sources.some(s=>s.key===k&&!s.error));
    const news='https://www.volleyballworld.com/volleyball/competitions/volleyball-nations-league/news/vnl-2027-host-countries-revealed-and-the-must-see-matchups-set';
    body=\`<div class="panel empty national">\${flag('Thailand')}<b>ทีมชาติไทย\${gender?sex(gender):'ชายและหญิง'} · \${windowText}</b>
      <span>\${missing?'ตรวจสอบตารางได้ไม่ครบ กรุณาดูสถานะแหล่งข้อมูล':'ยังไม่พบคู่แข่งขันที่ยืนยันในช่วงนี้จาก FIVB และ 365Scores'}</span>
      \${gender!=='M'&&data.end<'2027-06-02'?\`<div class="futureNotice"><b>ทีมชาติหญิง · เนชันส์ ลีก 2027</b><p>ช่วงแข่งขันที่ประกาศนอกตารางนี้</p><p>2–6 มิ.ย. ที่จีน · 16–20 มิ.ย. ที่มาเก๊า · 7–11 ก.ค. ที่บราซิล</p>\${link(news,'ดูประกาศจาก Volleyball World')}</div>\`:''}
      <button class="secondary" data-category="all">กลับไปดูทุกลีก</button></div>\`;
  }
  if (!body) {
    const hasFilters = country || search || league || gender || statusKey!=='all';
    const empty = hasFilters ? 'ไม่พบคู่แข่งขันตามตัวกรอง' : mode==='stars' ? 'กดดาวข้างคู่แข่งขันเพื่อเก็บไว้ดูที่นี่' : data.sources.some(s=>s.error) ? 'ข้อมูลช่วงนี้ยังไม่ครบ' : 'ไม่พบคู่แข่งขันในตารางที่เชื่อมต่อสำหรับช่วงนี้';
    body = \`<div class="panel empty">\${icon(mode==='stars'?'star':'calendar')}<b>\${empty}</b><button class="secondary" id="reset">\${hasFilters?'ล้างตัวกรอง':'ดูตารางวันนี้'}</button></div>\`;
  }
  $('#list').innerHTML = body;
  $('#mobFilter').classList.toggle('selected',!!(gender||league));
}
function render() {
  periodInfo();
  $('.rally-back').href='/sports.html?sport=volleyball&date='+encodeURIComponent(day);
  collectionBar();
  const fav = mode==='stars', rows = byDate();
  $('h1').textContent = fav ? 'รายการโปรด' : category==='all'?'โปรแกรมวอลเลย์บอล':category==='league_th'?'วอลเลย์บอลไทยแลนด์ลีก':'วอลเลย์บอลทีมชาติไทย';
  $('#schedule').classList.toggle('active',!fav);
  $('#stars').classList.toggle('active',fav);
  $('#favnum').textContent = data.matches.some(m=>saved.has(m.key)) ? data.matches.filter(m=>saved.has(m.key)).length : '';
  $('#thaiDate').textContent = fav || entire ? dayLabel(data.today)+' – '+dayLabel(data.end) : fullDay(day);
  $('#rail').hidden = fav;
  if(!fav) dateRail();
  $('#stats').innerHTML = \`<span><b>\${rows.length}</b> คู่แข่งขัน</span><span><b>\${new Set(rows.map(leagueId)).size}</b> รายการ</span><span>\${icon('clock')} เวลาไทย (UTC+7)</span>\`;
  $('#leagues').innerHTML = leagueButtons(rows);
  $('#genders').innerHTML = genderButtons();
  results();
}
$('#previous').onclick=()=>changeDay(days[days.indexOf(day)-1]);
$('#next').onclick=()=>changeDay(days[days.indexOf(day)+1]);
$('#schedule').onclick=()=>{if(period||data?.period){category='all';goPeriod(0)}else setCategory('all')};
$('#entire').onclick=()=>{entire=true;syncAddress();statusKey='all';render();};
$('#country').onchange=e=>{country=e.target.value;league='';entire=!!country;statusKey='all';render();};
$('#stars').onclick=()=>{mode='stars'; clearFilters(); render();};
$('#search').oninput=e=>{search=e.target.value.toLowerCase().trim(); results();};
$('#mobFilter').onclick=()=>dialog('กรองการแข่งขัน',\`<div class="gender-filter"><b>ประเภททีม</b><div class="genderMobile">\${genderButtons()}</div></div><div class="mobileLeagues">\${leagueButtons(byDate())}</div><button id="apply" class="primary wide">แสดงผล</button>\`);
window.addEventListener('resize',()=>{if(data && mode!=='stars') dateRail();});

function evidenceUrl(value) {
  if(typeof value!=='string'||!/^https:\\/\\/[^\\s]+$/i.test(value))return false;
  try {
    const u=new URL(value);
    return !!u.hostname&&!u.username&&!u.password;
  }catch{return false}
}
function evidenceInfo(m){
  const info=[], {time_source:time,season_evidence:proof}=m.raw;
  if(proof?.kind==='league_calendar'&&evidenceUrl(time)&&time===m.season_source){
    info.push(['ที่มาเวลาและฤดูกาล','ปฏิทินรายลีกของ Flashscore']);
    if(m.raw.time_note)info.push(['หมายเหตุเวลา',m.raw.time_note]);
    return info;
  }
  if(time==='BeginDateTimeUtc')info.push(['ที่มาเวลา','FIVB VIS · แปลงจากเวลาสากล (UTC) เป็นเวลาไทย']);
  else if(typeof time==='string'&&time.startsWith('DateTimeLocal · ')){
    info.push(['ที่มาเวลา','FIVB VIS · แปลงเวลาท้องถิ่น '+time.slice('DateTimeLocal · '.length)+' เป็นเวลาไทย']);
  }else if(evidenceUrl(time)){
    const source=time.startsWith('https://raw.githubusercontent.com/peppemon/malory-fixtures/')?'ตารางแข่งขันของสโมสร Malory Eagles':
      time.startsWith('https://vcenergostroy.ru/')?'ตารางแข่งขันของสโมสร Энергострой':
      time.startsWith('https://t.me/vc_textil/')?'ประกาศของสโมสร Текстильщик':
      ({flash:'ปฏิทินรายลีกของ Flashscore',eng_nvl:'ตารางแข่งขันของ Volleyball England',
      ru_lower:'ปฏิทินสหพันธ์วอลเลย์บอลรัสเซีย',jp_m:'หน้าการแข่งขันของ SV.LEAGUE',jp_w:'หน้าการแข่งขันของ SV.LEAGUE'})[m.source];
    info.push(['ที่มาเวลา',source||'หน้าการแข่งขันของลีก']);
  }
  if(m.time&&m.raw.time_note)info.push(['หมายเหตุเวลา',m.raw.time_note]);
  if(proof?.kind==='unseasoned_friendly')info.push(['ที่มาฤดูกาล','365Scores จัดนัดกระชับมิตรนี้ในรายการที่ไม่แบ่งฤดูกาล']);
  else if(proof?.kind==='federation_result'&&proof.provider==='OZS'){
    info.push(['ที่มาฤดูกาล','สหพันธ์วอลเลย์บอลสโลวีเนีย (OZS) · รหัสการแข่งขัน '+proof.gameId]);
  }else if(proof?.kind==='league_calendar')info.push(['ที่มาฤดูกาล','ปฏิทินรายลีกของ Flashscore']);
  else if(proof&&!proof.kind&&m.source==='world')info.push(['ที่มาฤดูกาล','ตรวจรหัสรายการและฤดูกาลจาก 365Scores']);
  return info;
}
function originLinks(m){
  const {time_conflict:conflict,time_source:time,backup_url:backup}=m.raw;
  const shared=evidenceUrl(time)&&time===m.url;
  const links=[link(m.url,shared?'ดูการแข่งขันและเวลาต้นทาง':'ดูหน้าการแข่งขันต้นทาง')];
  if(evidenceUrl(conflict?.url))links.push(link(conflict.url,'เทียบเวลา 365Scores'));
  if(!shared&&evidenceUrl(time))links.push(link(time,time===m.season_source?'ที่มาเวลาและฤดูกาล':'แหล่งยืนยันเวลา'));
  if(evidenceUrl(m.season_source)&&time!==m.season_source)links.push(link(m.season_source,'แหล่งยืนยันฤดูกาล'));
  if(evidenceUrl(backup))links.push(link(backup,'ตรวจผลกับ '+m.raw.calendar_backup));
  return links.join(' · ');
}
function detail(m,n=10,stats=null) {
  const info = [
    ['วันแข่งขัน',fullDay(m.date)], ['เวลาไทย',m.time ? m.time+' น.' : 'ไม่ระบุเวลา · ใช้วันที่ต้นทาง'],
    ['ประเทศ / ภูมิภาค',countries[m.country]||m.country], ['รายการ',m.league+' · '+sex(m.gender)], ['ฤดูกาล',m.season], ['รอบ',m.round],
    ['สนาม',m.venue], ['ผู้ตัดสิน',[m.referee,m.assistant_referee].filter(Boolean).join(' · ')||m.raw.referees], ['อัปเดตล่าสุด',at(m.fetched_at)+' น.'],
  ];
  const broadcasts = (m.raw.broadcasts || []).map(b=>link(b.url,b.name||'ช่องถ่ายทอดสด'));
  if(m.broadcast_url&&!broadcasts.some(v=>v.includes(esc(m.broadcast_url))))broadcasts.push(link(m.broadcast_url,m.broadcast||'ดูถ่ายทอดสด'));
  if(!broadcasts.length&&m.broadcast)broadcasts.push(esc(m.broadcast));
  if(m.raw.city)info.push(['เมืองแข่งขัน',m.raw.city]);
  info.push(...evidenceInfo(m));
  if(m.raw.time_conflict){
    info.push(['เวลาไม่ตรงกัน','แสดงเวลาเดิมของลีกไว้ก่อน · 365Scores ระบุ '+stampText(m.raw.time_conflict.alternate)+' ตามเวลาไทย']);
    info.push(['ตรวจเวลาอีกแหล่งล่าสุด',stampText(m.raw.time_conflict.checked)]);
  }
  if(m.raw.gender_evidence)info.push(['ที่มาประเภททีม',m.raw.gender_evidence.basis==='club_profiles'?'ตรวจชื่อและรหัสของทั้งสองสโมสรจาก 365Scores':m.raw.gender_evidence.basis==='division_team'?'ตรวจประเภททีมที่ระบุและเทียบกับคู่อื่นในรายการเดียวกันของฤดูกาลนี้':m.raw.gender_evidence.basis==='game_detail'?'ตรวจประเภททีมทั้งสองจากหน้าการแข่งขันของ 365Scores':'ตรวจรหัสทั้งสองทีมจากนัดอื่นในลีกและฤดูกาลเดียวกันกับ 365Scores']);
  if(m.raw.calendar_backup){
    info.push(['ตรวจเวลาและสถานะกับ',m.raw.calendar_backup+' · '+stampText(m.raw.backup_checked_at)]);
    if(m.raw.official_fetched_at)info.push(['ข้อมูลจากลีกล่าสุด',stampText(m.raw.official_fetched_at)]);
  }
  if(m.detail_status)info.push(['ตรวจข้อมูลเพิ่ม',taskText[m.detail_status]+(m.detail_checked_at?' · '+stampText(m.detail_checked_at):'')]);
  if(m.auto_fields?.length)info.push(['เติมอัตโนมัติ',m.auto_fields.map(fieldLabel).join(', ')]);
  const list = Object.entries({...m,raw:undefined,...Object.fromEntries(Object.entries(m.raw).map(([k,v])=>['raw.'+k,v]))}).filter(([,v])=>v!==undefined);
  dialog('รายละเอียดการแข่งขัน',\`<div class="detail \${m.status}" data-key="\${esc(m.key)}">
    <div class="groupHead">\${flag(m.country)} <b>\${labels[m.status]}\${m.stale?' · ข้อมูลเดิม':''}</b>\${setHeader}</div>
    <div class="scores">\${scoreRow(m,'home')}\${scoreRow(m,'away')}</div>
    </div>
    <section id="analysis"></section>
    \${m.missing_fields?.length?\`<p class="hint gapNote">ข้อมูลที่ขาดในตาราง · \${m.missing_fields.map(k=>esc(fieldLabel(k))).join(', ')}</p>\`:''}
    <dl>\${info.map(([k,v])=>\`<dt>\${k}</dt><dd>\${esc(v || '–')}</dd>\`).join('')}
    <dt>ถ่ายทอดสด</dt><dd>\${broadcasts.join(' · ') || '–'}</dd></dl>
    <p class="hint">\${m.source.startsWith('kr')?'คะแนนรายเซตของ KOVO อาจอัปเดตช้ากว่ายอดเซตที่ชนะ ':''}ขีดแสดงช่องที่ยังไม่มีข้อมูล</p>
    <div class="origin">\${originLinks(m)}</div>
    <details><summary>ดูข้อมูลทุกคอลัมน์ (\${list.length})</summary><dl class="raw">\${list.map(([k,v])=>\`<dt>\${esc(k)}</dt><dd>\${typeof v==='object' && v!==null ? esc(JSON.stringify(v,null,2)) : esc(v)}</dd>\`).join('')}</dl></details>\`);
  if(typeof fetch==='function')showStats(m,n,stats);
}
function backupText(s) {
  if(s.key==='flash'){
    return (Number.isInteger(s.calendarCount)?' · ดึงปฏิทินรายลีกได้ '+s.calendarCount+' รายการ':'')+
      (s.failedCalendars?.length?' · รอตรวจซ้ำ '+s.failedCalendars.length+' รายการ':'')+
      (s.weekUnavailable?' · ดึงตารางรายสัปดาห์บนมือถือไม่ได้':'')+
      (s.staleCount?' · แสดงข้อมูลเดิม '+s.staleCount+' คู่':'');
  }
  if(s.failedDays?.length){
    const list=s.failedDays.slice(0,3).map(dayLabel).join(', ');
    return ' · รอตรวจซ้ำ '+s.failedDays.length+' วัน ('+list+(s.failedDays.length>3?' …':'')+')'+
      (s.staleCount?' · แสดงข้อมูลเดิม '+s.staleCount+' คู่':'');
  }
  return s.backupCount==null||!s.count ? '' :
    ' · ยืนยันจาก '+(s.backupProvider==='FIVB VIS'?'FIVB VIS':'365Scores')+' '+s.backupCount+' คู่'+(s.staleCount?' · รอยืนยัน '+s.staleCount+' คู่':'');
}
function sourceRow(s){
  const missed=s.key==='flash'&&Array.isArray(s.failedCalendars)?s.failedCalendars:[];
  const status=s.failedDays?.length?'ข้อมูลบางวันยังไม่ครบ · ':missed.length||s.weekUnavailable?'ข้อมูลบางส่วนยังไม่ครบ · ':
    s.error?'แหล่งหลักไม่ตอบกลับ · ':s.primaryUnavailable?'ใช้ข้อมูลจากสหพันธ์ · ':'';
  const date=s.fetched_at?'ดึงล่าสุด '+dayLabel(s.fetched_at)+' '+at(s.fetched_at)+' น.':'ยังไม่มีข้อมูล';
  const region=({jp:'Japan',kr:'South Korea',pl:'Poland',it:'Italy',th:'Thailand',ru:'Russia',en:'England'})[s.key.slice(0,2)];
  return \`<div class="sourceRow">\${flag(region)}<div>\${link(s.url,s.label)}<small>\${esc(status+date+backupText(s))}</small>
    \${missed.length?\`<details><summary>ปฏิทินที่รอตรวจซ้ำ</summary><small>\${missed.map(v=>esc(v).replaceAll('/','/<wbr>')).join('<br>')}</small></details>\`:''}
    </div><b>\${esc(s.count)} คู่</b></div>\`;
}
function sourceDialog() {
  dialog('แหล่งข้อมูล',\`<p class="hint">ตารางจากลีก สหพันธ์ และผู้ให้บริการข้อมูลกีฬา \${dayLabel(data.today)} – \${dayLabel(data.end)} ตามเวลาไทย ระบบตรวจช่วงปัจจุบันทุก 10 นาทีแม้ปิดหน้าเว็บ และตรวจช่วงย้อนหลังกับล่วงหน้าไกลตามรอบที่แสดงในหน้าตรวจข้อมูล</p>
    \${data.sources.map(sourceRow).join('')}
    <p class="hint">ระบบตรวจปฏิทินรายลีกของ Flashscore ทั้ง 6 ช่วง และตรวจตารางรายสัปดาห์บนมือถือเพิ่มสำหรับช่วงปัจจุบัน</p>
    <p class="hint">แสดงเฉพาะคู่ที่ต้นทางเผยแพร่ จึงอาจยังไม่ครบทุกลีกทั่วโลก คะแนนสดอาจล่าช้า หากยังไม่ประกาศเวลา ใช้วันที่ตามปฏิทินของลีกนั้น</p>\`);
}
$('#sources').onclick=sourceDialog;
$('#choose').onclick=()=>{
  dialog('เลือกวันแข่งขัน',\`<label class="formLabel">วันแข่งขัน<input id="picker" type="date" value="\${day}" min="\${data.today}" max="\${data.end}"></label>
    <button class="primary wide" id="goDate">ดูตารางแข่งขัน</button>
    <div \${data.period?'hidden':''}><hr><b>ช่วงที่แสดงล่วงหน้า</b>
    <p class="hint">รวมวันนี้เพิ่มอีก 1 วัน บันทึกช่วงที่เลือกไว้ในเบราว์เซอร์นี้</p>
    <div class="period">\${[7,14,30].map(n=>\`<button data-span="\${n}" class="secondary \${active(n===data.days)}">\${n} วัน</button>\`).join('')}</div></div>\`);
  $('#goDate').onclick=()=>{
    if(!days.includes($('#picker').value)) return tell('เลือกวันที่ในช่วงที่ดึงแล้ว');
    changeDay($('#picker').value); $('#modal').close();
  };
};
$('#export').onclick=()=>{
  const selected=mode==='stars'?'all':category;
  const filter=new URLSearchParams({category:selected,days:String(data.days)});
  if(country)filter.set('country',country);
  if(gender)filter.set('gender',gender);
  if(league)filter.set('league',league);
  if(data.period)filter.set('period',data.period);
  const filtered=data.matches.filter(m=>belongs(m,selected)&&(!country||m.country===country)&&(!gender||m.gender===gender)&&(!league||leagueId(m)===league));
  const desc=[scopes[selected],countries[country]||country,gender?sex(gender):'',league?league.split('|')[2]:''].filter(Boolean).join(' · ');
  dialog('ดาวน์โหลดข้อมูล',\`<b>\${esc(desc)} · \${data.columns.length} คอลัมน์</b>
    <p class="hint">รวมทุกสถานะตามประเทศ ลีก และประเภททีมที่เลือก โดยไม่จำกัดคำค้นและรายการโปรด</p>
    <label class="formLabel">ช่วงการแข่งขัน<select id="scope">
      <option value="all">\${data.period?dayLabel(data.today)+" – "+dayLabel(data.end):"วันนี้และล่วงหน้า "+data.days+" วัน"} (\${filtered.length} คู่)</option>
      \${data.period?"":\`<option value="today">วันนี้ (\${filtered.filter(m=>m.date===data.today).length} คู่)</option>
      <option value="future">เฉพาะวันล่วงหน้า (\${filtered.filter(m=>m.date>data.today).length} คู่)</option>\`}
      \${days.slice(data.period?0:1).map(d=>\`<option value="\${d}" \${mode!=='stars'&&!entire&&d===day?'selected':''}>\${fullDay(d)} (\${filtered.filter(m=>m.date===d).length} คู่)</option>\`).join('')}
    </select></label>
    <div class="exportRow"><a class="primary" download id="csv">\${icon('download')} CSV สำหรับ Excel</a><a class="secondary" download id="json">\${icon('download')} JSON</a></div>
    <p class="hint">CSV ใช้รหัส UTF-8 และรวมคอลัมน์ของทุกแหล่ง ข้อมูลต้นทางที่มีหลายค่าในช่องเดียวเก็บเป็น JSON</p>
    <hr><b>ไฟล์ Excel ชุดเดิมจาก 8 ตาราง</b>
    <p class="hint">ข้อมูล 78 คู่ วันที่ 26 ธ.ค. 2569 ถึง 2 ม.ค. 2570 บันทึกเมื่อ 26 ธ.ค. เวลา 13:10 น. ดาวน์โหลด CSV ด้านบนเพื่อรับข้อมูลล่าสุดพร้อมลีกไทย</p>
    <a class="secondary" href="/api/volleyday/volleyday-2026-12-26.xlsx" download>ดาวน์โหลด Excel พร้อมตารางสรุป</a>\`);
  const sync = () => ['csv','json'].forEach(type=>$('#'+type).href='/api/volleyday/export.'+type+'?'+filter+'&scope='+$('#scope').value);
  $('#scope').onchange=sync; sync();
};
document.addEventListener('click',e=>{
  const btn=e.target.closest('button');
  if(!btn || !data || !btn.isConnected)return;
  const d=btn.dataset;
  if(d.sample){
    const m=data.matches.find(m=>m.key===$('.detail')?.dataset.key);
    if(m)showStats(m,+d.sample);
  }
  if(d.audit){
    $('#modal').close();setCategory('all');entire=true;league=d.audit;render();
  }
  if(d.day) changeDay(d.day);
  if(d.category) setCategory(d.category);
  if(btn.id==='more'){limit+=100;results(true);}
  if(d.save) {
    saved.has(d.save) ? saved.delete(d.save) : saved.add(d.save);
    try {localStorage.setItem('volleyday-favs',JSON.stringify([...saved]));}catch{tell('บันทึกไว้ชั่วคราวในหน้านี้');}
    render();
  }
  if(d.status) {statusKey=d.status;collapsed.clear();results();}
  if('league' in d || 'gender' in d) {
    if('league' in d) league=d.league;
    if('gender' in d){gender=d.gender;league='';}
    collapsed.clear();render();
    if($('#modal').open) {
      $('.mobileLeagues').innerHTML=leagueButtons(byDate());
      $('.genderMobile').innerHTML=genderButtons();
    }
  }
  if(btn.id==='apply') $('#modal').close();
  if(btn.id==='reset'){
    if(!country&&!gender&&!league&&!search&&statusKey==='all') $('#schedule').onclick();
    else {clearFilters();render();}
  }
  if(d.game) detail(data.matches.find(m=>m.key===d.game));
  if(d.collapse) {
    const id=d.collapse;
    collapsed.has(id) ? collapsed.delete(id) : collapsed.add(id);
    btn.closest('section').classList.toggle('folded',collapsed.has(id));
    btn.setAttribute('aria-expanded',String(!collapsed.has(id)));
  }
  if(d.span) {
    $('#modal').close();
    if(+d.span!==data.days){
      windowDays=Number(d.span);
      try {localStorage.setItem('volleyday-days',d.span);} catch {}
      load();
    }
  }
});
function busy(active) {
  $('#refresh').disabled=active;
  $('#last').textContent = active ? 'กำลังอัปเดต' : data ? 'อัปเดต '+at(data.updated)+' น.' : 'ลองอีกครั้ง';
}

let wasBusy=false, windowDays=30, requestId=0;
try{
  const days=Number(localStorage.getItem('volleyday-days'));
  if([7,14,30].includes(days)) windowDays=days;
}catch{}

const periodNames={'-3':'ย้อนหลัง 61–90 วัน','-2':'ย้อนหลัง 31–60 วัน','-1':'ย้อนหลัง 1–30 วัน','0':'วันนี้และล่วงหน้า','1':'ล่วงหน้า 31–60 วัน','2':'ล่วงหน้า 61–90 วัน'};
const initialPeriod=Number(new URLSearchParams(location.search).get('period'));
let period=Object.hasOwn(periodNames,initialPeriod)?initialPeriod:0;
if(!period&&day){
  const localDay=new Date(Date.now()+7*3600000).toISOString().slice(0,10);
  const diff=(Date.parse(day)-Date.parse(localDay))/86400000;
  if(Number.isInteger(diff)&&Math.abs(diff)<=90){
    period=diff<0?Math.floor(diff/30):Math.max(0,Math.ceil(diff/30)-1);
    if(!period&&diff>windowDays)windowDays=30;
  }
}
$('#period').value=String(period);
function syncAddress(){
  const query=new URLSearchParams();
  if(category!=='all')query.set('category',category);
  if(period)query.set('period',String(period));
  if(day&&!entire&&day!==data?.today)query.set('date',day);
  history.replaceState(null,'','/api/volleyday/'+(query.size?'?'+query:''));
}
function goPeriod(n){
  if(!Object.hasOwn(periodNames,n))return;
  period=n;
  $('#period').value=String(n);
  $('#periodInfo').textContent='กำลังโหลดช่วงที่เลือก…';
  mode='all';clearFilters();entire=!!n||category!=='all';day=undefined;
  syncAddress();
  load();
}
$('#period').onchange=e=>goPeriod(+e.target.value);
function periodInfo(){
  const dateText=d=>fmt(d,{day:'numeric',month:'short',year:'2-digit'});
  $('#periodInfo').textContent=dateText(data.today)+' – '+dateText(data.end)+' · '+data.matches.length.toLocaleString('th-TH')+(data.period<0?' คู่ที่จบแล้ว':' คู่');
  $('#quality').disabled=false;
}
const fieldTitles={referee:'ผู้ตัดสินหลัก',assistant_referee:'ผู้ตัดสินที่สอง',broadcast:'ช่องถ่ายทอดสด',broadcast_url:'ลิงก์ถ่ายทอดสด',auto_fields:'ข้อมูลที่เติม',detail_status:'สถานะการตรวจ',detail_checked_at:'ตรวจรายละเอียดเมื่อ',detail_source:'แหล่งข้อมูลเพิ่มเติม',season_source:'ที่มาฤดูกาล',round_source:'ที่มารอบ',h2h_last_date:'พบกันล่าสุด',h2h_count:'จำนวนครั้งที่พบกัน',set_scores:'คะแนนรายเซต',date:'วันที่',time:'เวลา',country:'ประเทศ / ภูมิภาค',league:'รายการ',gender:'ประเภททีม',round:'รอบ',season:'ฤดูกาล',home:'ทีมแรก',away:'ทีมที่สอง',venue:'สนาม',status:'สถานะ',url:'ลิงก์ต้นทาง'};
for(const side of ['home','away']){
  const suffix=' · '+(side==='home'?'ทีมแรก':'ทีมที่สอง');
  for(const [key,title] of Object.entries({score:'ผลเซต',current_rank:'อันดับปัจจุบัน',form_5:'ฟอร์มล่าสุด'}))fieldTitles[side+'_'+key]=title+suffix;
  for(const size of [5,10,20])for(const [k,t] of Object.entries({wins:'ชนะ',losses:'แพ้',played:'ลงเล่น',form:'ฟอร์ม',win_pct:'เปอร์เซ็นต์ชนะ',sets_for:'เซตได้',sets_against:'เซตเสีย',points_per_set:'เฉลี่ยต่อเซต',sets_with_points:'เซตที่มีข้อมูล'})){
    fieldTitles[side+'_'+k+'_'+size]=t+' '+size+' นัด'+suffix;
  }
  for(let n=1;n<=5;n++)fieldTitles[side+'_set'+n]='คะแนนเซต '+n+suffix;
}
const fieldLabel=k=>fieldTitles[k]||k;
const pct=(a,b)=>b?Math.round(1000*a/b)/10+'%':'–';
function barRow(label,n,total){
  return \`<div class="auditLine"><span>\${esc(label)}</span><small>\${n} / \${total}</small><b>\${pct(n,total)}</b><progress value="\${n}" max="\${total||1}"></progress></div>\`;
}
function allFields(snapshot){
  const result={};
  for(const m of snapshot.matches){
    const name=m.source;
    result[name]??={n:0,columns:new Map()};
    const row=result[name];row.n++;
    for(const [k,v] of Object.entries(m.raw)){
      const has=v!=null&&v!==''&&(!Array.isArray(v)||v.length);
      row.columns.set(k,(row.columns.get(k)||0)+(has?1:0));
    }
  }
  return snapshot.sources.filter(s=>result[s.key]).map(s=>{
    const {n,columns}=result[s.key];
    return \`<details><summary>\${esc(s.label)} · \${columns.size} ช่อง</summary>\${[...columns].sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>barRow(k,v,n)).join('')}</details>\`;
  }).join('');
}
const taskText={pending:'รอคิวตรวจเพิ่ม',checked:'ตรวจรายละเอียดแล้ว',failed:'ติดต่อแหล่งข้อมูลไม่ได้ · รอลองใหม่',mismatch:'ข้อมูลไม่ตรงกัน · รอยืนยันอีกครั้ง'};
const stampText=ms=>ms?dayLabel(ms)+' '+at(ms)+' น.':'รอรอบแรก';
function autoPanel(job){
  if(!job)return '';
  const p=job.progress,t=job.tables;
  const unavailable=Object.keys(job.problems||{}).length;
  return \`<section class="autoBox">
    <div><b>ตรวจอัตโนมัติทุก \${job.intervalMinutes} นาที</b><button id="again">\${icon('refresh')} อัปเดตสถานะ</button></div>
    <p>ตารางวันนี้และ 30 วันถัดไป · \${stampText(job.lastCalendar)}<br>อันดับและฤดูกาลรอบที่ครบล่าสุด · \${stampText(job.lastTables)}</p>
    \${t?\`<p>ได้รับตาราง \${t.responded} จาก \${t.competitions} รายการที่ติดตามอันดับ\${t.responded<t.competitions?' · รอตรวจซ้ำบางรายการ':''}</p>\`:''}
    \${t?.inactive?\`<p>ไม่มีตารางอันดับในรอบปัจจุบัน \${t.inactive} รายการ ตามข้อมูลผู้จัด</p>\`:''}
    \${t?.reused?\`<p>ตรวจอันดับเพิ่ม \${t.requested} รายการ · ใช้อันดับที่ตรวจแล้วในรอบ 6 ชั่วโมงนี้ \${t.reused} รายการ</p>\`:''}
    \${t?.seasonOnly?\`<p>ตรวจชื่อฤดูกาลและรอบเพิ่มเติม \${t.seasonOnly} รายการ</p>\`:''}
    \${job.tablesRetryAt?\`<p>ตารางอันดับ\${t?.status==='partial'?'ยังไม่ครบ':'รอตรวจซ้ำ'} · ลองอีกครั้งหลัง \${stampText(job.tablesRetryAt)}\${t?.missingAsia?.length?' · ขาด '+t.missingAsia.length+' รายการในเอเชีย':''}</p>\`:''}
    \${unavailable?\`<p>มี \${unavailable} งานที่ดึงไม่สำเร็จ ระบบจะลองใหม่</p>\`:''}
    \${p?.total?\`<div><b>ตรวจรายละเอียด 365Scores</b><b>\${p.checked.toLocaleString('th-TH')} / \${p.total.toLocaleString('th-TH')}</b></div>
    <progress max="\${p.total}" value="\${p.checked}"></progress>
    <p>รอคิว \${p.pending} · รอลองใหม่ \${p.failed} · รอยืนยัน \${p.mismatch}</p>
    <small>เฉพาะช่วงที่เลือก · นับคู่ที่ตรวจแล้วแม้ต้นทางยังไม่ได้ลงรายละเอียดเพิ่ม</small>\`:'<small>ยังไม่มีคู่ในคิวตรวจรายละเอียดเพิ่มสำหรับช่วงนี้</small>'}
    <details><summary>รอบอัปเดตและผลล่าสุด</summary>
    <p>เวลาไทย · ทำงานแม้ปิดหน้าเว็บ<br>\${job.cronScheduledAt?'กำหนดรอบจาก Cloudflare · '+stampText(job.cronScheduledAt)+'<br>':''}รับงานตามเวลาจาก Cloudflare · \${stampText(job.cronAt)}<br>ตรวจรายละเอียดล่าสุด · \${stampText(job.lastBatch?.at)}</p>
    <p>ตารางอันดับทุก 6 ชั่วโมง · ผลย้อนหลัง 30 วันทุก 6 ชั่วโมง · ช่วงอื่นทุกวัน</p>
    \${Object.values(job.windows||{}).filter(w=>w.start&&w.end).sort((x,y)=>x.start.localeCompare(y.start)).map(w=>\`<div class="autoRange"><span>\${dayLabel(w.start)} – \${dayLabel(w.end)}\${w.errors?' · ขาด '+w.errors+' แหล่ง':''}</span><span>\${stampText(w.checked)}</span></div>\`).join('')}
    </details>
  </section>\`;
}
function columnList(counts){
  const terms=$('#columnWord').value.toLowerCase().trim();
  const choice=$('#columnScope').value;
  const matches=Object.entries(counts).filter(([k,c])=>(k+' '+fieldLabel(k)).toLowerCase().includes(terms)
    &&(choice==='all'||(choice==='missing'?c.empty>0:choice==='raw'?k.startsWith('raw.'):c.available===0)));
  $('#columnTotal').textContent='แสดง '+matches.length+' จาก '+Object.keys(counts).length+' คอลัมน์';
  $('#columnRows').innerHTML=matches.map(([k,v])=>\`<div class="validationRow">
    <span>\${esc(k)}\${fieldTitles[k]?\`<small>\${esc(fieldLabel(k))}</small>\`:''}</span>
    <b>\${v.filled}</b><span>\${v.empty}</span><span>\${v.unavailable}</span></div>\`).join('');
}
function checkColumns(cols){
  return \`<details class="allChecks"><summary>ตรวจทุกคอลัมน์ (\${Object.keys(cols).length})</summary>
    <div class="fieldTools"><input id="columnWord" type="search" aria-label="ค้นหาคอลัมน์" placeholder="ค้นหาชื่อคอลัมน์"><select id="columnScope" aria-label="กรองคอลัมน์">
    <option value="all">ทั้งหมด</option><option value="missing">มีช่องว่าง</option><option value="raw">ข้อมูลต้นฉบับ</option><option value="na">ไม่เกี่ยวข้อง</option></select></div>
    <p class="hint">ช่องว่างคือรายการที่ยังไม่มีค่า ส่วนช่องไม่เกี่ยวข้องรวมเซตที่ไม่ได้เล่น เงื่อนไขที่ยังไม่ครบ และช่องที่แหล่งนั้นไม่ได้ส่งมาในช่วงนี้</p>
    <small id="columnTotal"></small>
    <div class="validationRow label"><b>คอลัมน์</b><b>มีค่า</b><b>ว่าง</b><b>ไม่เกี่ยว</b></div>
    <div id="columnRows"></div>
  </details>\`;
}
let showAudit=new URLSearchParams(location.search).get('audit')==='1';


function outstanding(matches){
  const groups=new Map();
  for(const m of matches){
    if(m.time && (m.season||m.raw?.season_evidence?.kind==='unseasoned_friendly'))continue;
    const key=leagueId(m);
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(m);
  }
  if(!groups.size)return '';
  return \`<details><summary>ดูคู่ที่ยังรอเวลาและฤดูกาล แยกตามรายการ</summary>
    <p class="hint">ระบบจะตรวจซ้ำอัตโนมัติ กดชื่อคู่เพื่อดูที่มาและวันแข่งขัน</p>
    \${[...groups.values()].map(rows=>{
      const first=rows[0];
      return \`<details><summary>\${esc(countries[first.country]||first.country)} · \${esc(first.league)} · \${sex(first.gender)} (\${rows.length} คู่)</summary>
        \${rows.map(m=>\`<button class="auditLeague" data-game="\${esc(m.key)}"><span>\${esc(m.home)} – \${esc(m.away)}<small>\${dayLabel(m.date)} · \${!m.time&&!m.season?'รอเวลาและฤดูกาล':!m.time?'รอเวลา':'รอฤดูกาล'}</small></span></button>\`).join('')}</details>\`;
    }).join('')}</details>\`;
}
function windowSummary(matches){
  const groups={M:new Set(),F:new Set(),unknown:new Set()};
  let times=0,seasons=0,friendlies=0;
  for(const m of matches){
    const group=m.gender==='M'||m.gender==='F'?m.gender:'unknown';
    groups[group].add(leagueId(m));
    if(!String(m.time??'').trim())times++;
    if(m.raw?.season_evidence?.kind==='unseasoned_friendly')friendlies++;
    else if(!String(m.season??'').trim())seasons++;
  }
  const other=groups.unknown.size?' · ยังไม่ระบุประเภท '+groups.unknown.size+' รายการ':'';
  const extra=friendlies?' · กระชับมิตรไม่แบ่งฤดูกาล '+friendlies+' คู่':'';
  return \`<p class="hint">ทีมชาย \${groups.M.size} รายการ · ทีมหญิง \${groups.F.size} รายการ\${other}<br>ขาดเวลา \${times} คู่ · ขาดฤดูกาล \${seasons} คู่\${extra}</p>\`;
}
async function audit(){
  const snapshot=data;
  dialog('ตรวจความครบถ้วน', '<div id="audit" role="status">กำลังตรวจข้อมูล…</div>');
  const el=$('#audit');
  try{
    const res=await fetch('/api/volleyday/api/quality?period='+(snapshot.period||0)+'&days='+snapshot.days);
    if(!res.ok)throw Error();
    const report=await res.json();
    if(report.updated!==snapshot.updated){el.textContent='มีข้อมูลใหม่ กรุณาปิดแล้วเปิดรายงานอีกครั้ง';load();return}
    if(!el.isConnected)return;
    const sorted=report.leagues.sort((a,b)=>b.missing/b.total-a.missing/a.total||b.n-a.n);
    el.innerHTML=\`<b>\${dayLabel(snapshot.today)} – \${dayLabel(snapshot.end)} · \${report.total} คู่ · \${sorted.length} รายการ</b>
    \${windowSummary(snapshot.matches)}
    \${outstanding(snapshot.matches)}
    \${autoPanel(report.automation)}
    \${checkColumns(report.all_columns||{})}
    <h3>ข้อมูลหลัก</h3>
    <p class="hint">ตรวจทุกคู่ในช่วงนี้ รวมทุกตัวกรอง · ระบบทยอยตรวจเพิ่มเมื่อมีข้อมูลจากต้นทาง · นับผลเฉพาะคู่ที่เริ่มหรือจบแล้ว และคะแนนรายเซตเฉพาะเซตที่เล่นจบในแมตช์ที่มีผลยืนยัน อันดับเป็นข้อมูลล่าสุดที่ดึงได้</p>
    <div class="auditGrid">\${Object.entries(report.columns).map(([k,[n,total]])=>barRow(fieldLabel(k),n,total)).join('')}</div>
    <details><summary>ผู้ตัดสิน การถ่ายทอดสด และข้อมูลเสริม</summary>\${Object.entries(report.optional_fields||{}).filter(([k,[,n]])=>n>0).map(([k,[v,n]])=>barRow(fieldLabel(k),v,n)).join('')||'ยังไม่พบข้อมูลเสริมในช่วงนี้'}</details>
    <details><summary>คอลัมน์ต้นฉบับแยกตามแหล่งข้อมูล</summary><p class="hint">จำนวนคู่ที่มีค่าในแต่ละช่อง เทียบกับทุกคู่จากแหล่งนั้น บางช่องใช้กับการแข่งขันบางประเภทเท่านั้น</p>\${allFields(snapshot)}</details>
    <h3>ตรวจรายลีก</h3><p class="hint">เรียงตามสัดส่วนช่องที่ขาด แตะชื่อรายการเพื่อดูคู่แข่งขัน</p>
    \${sorted.map(g=>\`<button class="auditLeague" data-audit="\${esc(g.id)}"><span>\${esc(g.league)} · \${sex(g.gender)}<small>\${esc(countries[g.country]||g.country)} · \${g.n} คู่ · \${g.missing?'ขาด '+Object.keys(g.fields).map(k=>esc(fieldLabel(k))+' ('+g.fields[k]+')').join(', '):'ครบทุกช่องที่ตรวจ'}</small></span><b>\${pct(g.total-g.missing,g.total)}</b></button>\`).join('')}\`;
    if($('#again'))$('#again').onclick=audit;
    const update=()=>columnList(report.all_columns||{});
    $('#columnWord').oninput=update;$('#columnScope').onchange=update;
    $('.allChecks').ontoggle=()=>{if($('.allChecks')?.open)update()};
  }catch{el.textContent='โหลดรายงานไม่สำเร็จ กรุณาลองใหม่'}
}
$('#quality').onclick=audit;
const streak=form=>\`<div class="streak">\${[...form].map(f=>\`<b class="\${f}" aria-label="\${f==='W'?'ชนะ':'แพ้'}">\${f}</b>\`).join('')||'ยังไม่มีผลยืนยัน'}</div>\`;
function pastGames(games){
  return games.map(r=>\`<div class="pastGame"><small>\${fmt(r.date,{day:'numeric',month:'short',year:'2-digit'})}</small><div>\${link(r.url,r.opponent)}<small>\${esc(r.league)}\${r.stale?' · ข้อมูลเดิม':''}</small>\${r.sets.length===r.a+r.b?\`<small>\${r.sets.map(pair=>pair.join('–')).join('   ')}</small>\`:''}</div><b class="\${r.won?'W':'L'}">\${r.a}–\${r.b}</b></div>\`).join('');
}
function teamCard(t){
  const s=t.summary,r=t.rank;
  return \`<div class="formCard"><strong>\${esc(t.name)}</strong>
    <small>\${r?link(r.source,'อันดับ '+r.rank+(r.group?' · '+r.group:'')):'ไม่มีอันดับยืนยัน'}</small>
    \${streak(s.form)}
    \${s.played?\`<b>ชนะ \${s.wins} จาก \${s.played} · \${s.winRate}%</b>\`:''}</div>\`;
}
function comparison(stats){
  const a=stats.home,b=stats.away,h=stats.h2h;
  const item=(title,read)=>\`<tr><td>\${esc(read(a.summary))}</td><th>\${title}</th><td>\${esc(read(b.summary))}</td></tr>\`;
  const split=k=>s=>s.split[k][1]?s.split[k].join(' / '):null;
  const meetWins=h.filter(r=>r.won).length;
  return \`<div class="duo">\${teamCard(a)}\${teamCard(b)}</div>
    <p class="hint">เรียงจากล่าสุด · W ชนะ · L แพ้ · อันดับปัจจุบันของรายการจากแหล่งที่ระบุ</p>
    <table class="compare"><tbody>
    \${item('เซตได้ – เสีย',s=>s.played?s.wonSets+' – '+s.lostSets:null)}
    \${item('แต้มเฉลี่ย / เซต',s=>s.avgPoints)}
    \${item('เซตที่มีคะแนนครบ',s=>s.playedSets)}
    \${item('ชนะ / เล่น เหย้า',split('home'))}
    \${item('ชนะ / เล่น เยือน',split('away'))}
    \${item('วันคั่นจากผลล่าสุด',s=>s.restDays)}
    </tbody></table>
    <details><summary>สถิติรายเซต · ชนะ / เล่น และแต้มได้ – เสีย</summary>
    <table class="compare"><tbody>\${[0,1,2,3,4].map(i=>item('เซต '+(i+1),s=>{const [w,n,x,y]=s.bySet[i];return n?w+'/'+n+' · '+x+'–'+y:null})).join('')}</tbody></table>
    <p class="hint">เฉพาะนัดที่คะแนนทุกเซตตรงกับผลรวมของแมตช์</p></details>
    <details \${h.length?'open':''}><summary>พบกันก่อนหน้า (H2H) · \${h.length} นัด</summary>
    <p class="hint">\${h.length?esc(a.name)+' ชนะ '+meetWins+' · '+esc(b.name)+' ชนะ '+(h.length-meetWins)+' · อ่านคะแนนจากทีมแรก':'ยังไม่พบผลการเจอกันในข้อมูลที่ตรวจสอบได้'}</p>\${pastGames(h)}</details>
    \${[a,b].map(t=>t.list.length?\`<details><summary>\${esc(t.name)} · \${t.list.length} นัดก่อนหน้านี้</summary>\${pastGames(t.list)}</details>\`:'').join('')}
    <p class="hint">ใช้ผลที่จบก่อนคู่ที่เลือกจากฐานย้อนหลัง 90 วัน\${stats.more?' และผลเพิ่มเติมจาก 365Scores ซึ่งอาจเก่ากว่า 90 วัน':''} · H2H สูงสุด 20 นัด · สถิติในไฟล์ใช้เฉพาะข้อมูลที่จัดเก็บ</p>\`;
}
async function showStats(m,n=10,loaded=null){
  const panel=$('#analysis');
  const token=String(n);
  panel.dataset.limit=token;
  panel.innerHTML=\`<div class="analysisTop"><b>ฟอร์มก่อนแข่ง</b><div>\${[5,10,20].map(x=>\`<button data-sample="\${x}" class="\${active(n===x)}" aria-pressed="\${n===x}">\${x} นัด</button>\`).join('')}</div></div><div id="insights" aria-live="polite"><p class="hint">กำลังตรวจผลและอันดับ…</p></div>\`;
  const node=$('#insights');
  if(loaded){node.innerHTML=comparison(loaded);return}
  try{
    const res=await fetch('/api/volleyday/api/analysis?'+new URLSearchParams({key:m.key,period:String(data.period||0),limit:token}));
    if(!res.ok)throw Error();
    const stats=await res.json();
    if(!node.isConnected)return;
    if(stats.sets?.length){
      for(const [i,[h,a]] of stats.sets.entries()){
        m['home_set'+(i+1)]=h;
        m['away_set'+(i+1)]=a;
      }
      m.missing_fields=m.missing_fields.filter(k=>!/^((home)|(away))_set[1-5]$/.test(k));
      results(true);
      if(!$('#modal details[open]')){detail(m,n,stats);return}
      $('.detail .scores').innerHTML=scoreRow(m,'home')+scoreRow(m,'away');
    }
    node.innerHTML=comparison(stats);
  }catch{node.innerHTML='<p class="hint">โหลดสถิติไม่สำเร็จ เลือกจำนวนนัดเพื่อลองอีกครั้ง</p>'}
}

async function load() {
  clearTimeout(pollId);
  const id=++requestId;
  let delay=30000;
  try {
    const same=data&&period===(data.period||0)&&data.days===(period?29:windowDays);
    const res=await fetch('/api/volleyday/api/schedule?'+(period?'period='+period:'days='+windowDays)+(same?'&since='+encodeURIComponent(data.revision||data.updated):''));
    if(id!==requestId)return;
    if(res.status===503){
      delay=4500;busy(true);
      $('#notice').hidden=false;
      $('#notice').textContent='กำลังเตรียมข้อมูลช่วงที่เลือก '+(data?'ระหว่างนี้ยังแสดงตารางเดิม':'กรุณารอสักครู่');
      return;
    }
    if(!res.ok) throw Error();
    const reply=await res.json();
    if(id!==requestId)return;
    const next=reply.unchanged?{...data,busy:reply.busy,server_date:reply.server_date}:reply;
    const switched = (data?.period||0)!==(next.period||0);
    const changed = switched||data?.revision!==next.revision||data?.updated!==next.updated||data?.days!==next.days;
    if(switched) {
      entire=category!=='all'||(!!next.period&&!day);
      if(data)$('#modal').close();
    }
    if(data && data.today!==next.today) {
      if(!switched&&(day===data.today || day<next.today))day=next.today;
      clearFilters();
    }
    data=next;
    days=Array.from({length:data.days+1},(_,i)=>new Date(Date.parse(data.today)+i*86400000).toISOString().slice(0,10));
    if(!days.includes(day)){day=data.today;if(period&&switched)entire=true;}
    periodInfo();
    if(changed) {
      const previousLimit=switched?100:limit;
      render();
      if(previousLimit>100){limit=previousLimit;results(true);}
      if(document.querySelector("#modal[open] .detail")) {
        const game=data.matches.find(m=>m.key===$(".detail").dataset.key);
        if(game && !$("#modal details[open]")) detail(game,Number($("#analysis")?.dataset.limit)||10);
      }
    }
    for(const id of ['sources','schedule','stars','choose','export']) $('#'+id).disabled=false;
    const problems=data.sources.filter(s=>s.error);
    const backupSummary=problems.map(backupText).join('');
    const warn = data.period&&data.today!==new Date(Date.parse(data.server_date)+(data.period*30+Number(data.period>0))*86400000).toISOString().slice(0,10)?'กำลังปรับช่วงวัน โปรดตรวจวันที่ที่แสดงด้านบน' :
      !data.period && data.server_date!==data.today ? 'กำลังเตรียมตารางวันใหม่ ขณะนี้แสดงวันที่ '+dayLabel(data.today) :
      problems.length ? 'ข้อมูลยังไม่ครบจาก '+problems.length+' แหล่ง'+(backupSummary||' · ข้อมูลอาจยังไม่ครบ')+' · ดูที่แหล่งข้อมูล' : '';
    $('#notice').textContent=warn;
    $('#notice').hidden=!warn;
    if(showAudit){showAudit=false;audit();}
    busy(data.busy);
    if(wasBusy&&!data.busy) tell(changed ? 'อัปเดตตารางแล้ว' : 'รอตรวจสอบข้อมูลรอบใหม่');
    wasBusy=data.busy;
    if(data.busy) delay=6500;
  } catch {
    busy(false);delay=8000;
    $('#notice').textContent='ติดต่อเซิร์ฟเวอร์ไม่ได้ กำลังลองอีกครั้ง';
    $('#notice').hidden=false;
  } finally {
    if(id===requestId){clearTimeout(pollId);pollId=setTimeout(load,delay);}
  }
}
$('#refresh').onclick=()=>{busy(true);return load()};
for(const id of ['sources','schedule','stars','choose','export','previous','next','refresh']) $('#'+id).disabled=true;
window.addEventListener('pageshow',e=>{if(e.persisted)load()});
fetch('/api/volleyday/teams/index.json').then(r=>r.json()).then(index=>{logos=index;}).catch(()=>{}).finally(load);

`
  ]
};

// worker/entry.ts
var prefix = "/api/volleyday";
var routes = /* @__PURE__ */ new Set(["/api/automation", "/api/analysis", "/api/quality", "/api/schedule", "/api/refresh", "/export.csv", "/export.json"]);
var defaultColumns = [.../* @__PURE__ */ new Set([...publishedColumns, ...statColumns, ...jobColumns])];
var main = (env) => env.SCHEDULE.getByName("volleyday");
var csp = "default-src 'self'; img-src 'self' https:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
var sameDigest = async (bytes, hex) => {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const target = Uint8Array.from(hex.match(/../g), (b) => parseInt(b, 16));
  return crypto.subtle.timingSafeEqual(hash, target);
};
async function serveVolleyDay(req, env) {
  const url2 = new URL(req.url);
  const path = url2.pathname.slice(prefix.length);
  const read = req.method === "GET" || req.method === "HEAD";
  if (read && path === "/activate") return new Response(null, { status: 302, headers: { ...headers, Location: prefix + "/#" } });
  if (path === "/api/session" || path === "/api/invite") return send({ error: "gone" }, 410);
  const admin = path === "/api/refresh" || path === "/api/initialize";
  if (admin) {
    const value = req.headers.get("authorization") || "";
    if (req.method !== "POST" || req.headers.get("X-Volley-Request") !== "update" || req.headers.has("origin") && req.headers.get("origin") !== url2.origin || !value.startsWith("Basic ") || value.length > 512 || !await sameDigest(new TextEncoder().encode(value), env.VOLLEYDAY_VIEWER_DIGEST || viewerDigest))
      return send({ error: "owner_required" }, 403);
  } else if (!read) return send({ error: "invalid_method" }, 405);
  if (Object.hasOwn(ui, path)) {
    const [type, body] = ui[path];
    return new Response(req.method === "HEAD" ? null : body, { headers: { ...headers, "Content-Type": type + "; charset=utf-8", "Content-Security-Policy": csp } });
  }
  const asset = /^\/(?:(?:fonts|teams)\/[\w-][\w.-]*|(?:mark|court|down|korea)\.svg|volleyday-2026-12-26\.xlsx)$/.test(path);
  if (!admin && !routes.has(path) && !asset) return send({ error: "not_found" }, 404);
  url2.pathname = path;
  const response = await main(env).fetch(url2.href, {
    method: req.method,
    headers: read ? { "X-Volley-Public": "1" } : {},
    body: path === "/api/initialize" ? req.body : null
  });
  if (req.method === "HEAD") return new Response(null, { status: response.status, headers: response.headers });
  return response;
}
async function queueVolleyDay(env, scheduledTime2) {
  const headers2 = {};
  if (Number.isSafeInteger(scheduledTime2)) headers2["X-Scheduled-Time"] = String(scheduledTime2);
  const res = await main(env).fetch("https://internal/cron", { method: "POST", headers: headers2 });
  if (!res.ok) throw Error("Could not queue VolleyDay");
  const result = await res.json();
  if (result.state === "not_installed") throw Error("VolleyDay schedule unavailable");
}
var LeagueFeed = class {
  cached;
  thaiPublic;
  env;
  ctx;
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
    this.thaiPublic = new PublicThaiFeed(ctx);
  }
  async batch(slot, path, body) {
    const reply = await this.env.FEEDS.getByName(slot).fetch("https://internal/" + path, { method: "POST", body: JSON.stringify(body) });
    if (!reply.ok) throw Error("League unavailable");
    return reply.json();
  }
  async fetch(req) {
    if (new URL(req.url).pathname === "/public-vtl") return this.thaiPublic.read();
    const { code, first, last, older, day: day3, match: match3, items } = await req.json();
    const path = new URL(req.url).pathname;
    try {
      if (path === "/team-profiles") return send(await teamProfiles(requestCalendar, items));
      if (path === "/uk-times") return send(await ukClocks(requestCalendar, items));
      if (path === "/uk-fixtures") return send(await english(
        requestCalendar,
        first,
        last,
        older,
        (codes2, i) => this.batch("uk-times-" + i, "uk-times", { items: codes2 })
      ));
      if (path === "/league-pages") {
        if (!Array.isArray(items) || items.length > 8 || !items.every(safeSlug)) throw Error("Invalid league selection");
        return send(await leagueBatch(requestCalendar, items, first, last, this.ctx.storage));
      }
      if (path === "/global-fixtures") {
        const week = first === now() ? download("flash", first, last, older).catch(() => null) : Promise.resolve([]);
        const extra2 = await discover(requestCalendar, this.ctx.storage, first === now()).catch(() => []);
        const pages = await readLeagues((i, items2) => this.batch("volleyball-pages-" + i, "league-pages", { items: items2, first, last }), first, last, extra2);
        return send(mergeCalendars(pages, await week, older));
      }
      if (path === "/asia") return send(await asiaTables(day3));
      if (path === "/rankings") return send(await tableBatch(items));
      if (path === "/jp-times") return send(await japanTimes(requestCalendar, items));
      if (path === "/lvf-finals") return send(await lvfResults(requestCalendar, items));
      if (path === "/details") return send(await checkBatch(items));
      if (path === "/form") {
        const signature3 = [match3.start, match3.status, match3.home_score, match3.away_score, match3.raw["homeCompetitor.id"], match3.raw["awayCompetitor.id"]].join("/");
        if (this.cached?.signature !== signature3 || Date.now() - this.cached?.at > 18e5)
          this.cached = { signature: signature3, at: Date.now(), value: await supplement(match3) };
        return send(this.cached.value);
      }
      return send(await download(code, first, last, older));
    } catch (e) {
      return send({ error: String(e.message || e).slice(0, 160) }, 502);
    }
  }
};
var partSize = 256 * 1024;
var media = {
  svg: "image/svg+xml",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  webp: "image/webp",
  gif: "image/gif",
  ttf: "font/ttf",
  txt: "text/plain; charset=utf-8",
  json: "application/json",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
};
function unbase64(data) {
  const raw = atob(data), out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out.buffer;
}
async function decode(bytes) {
  const stream = new Response(bytes).body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).json();
}
function calendarWake(day3, target) {
  const midnight = Date.parse(lastDay(day3, 1) + "T00:00:00+07:00");
  const time = Date.now();
  return midnight <= time ? time + 500 : Math.min(midnight, Math.max(time + 150, target));
}
function waitingForCalendar(meta) {
  return meta?.calendarRetryAt > Date.now() && meta.calendarAttemptDay === now();
}
var ScheduleStore = class {
  cache;
  running = false;
  collecting = false;
  details;
  sql;
  ctx;
  env;
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
    this.sql = ctx.storage.sql;
    this.details = new DetailQueue(this.sql);
    this.sql.exec("CREATE TABLE IF NOT EXISTS records (name TEXT, part INTEGER, data BLOB, PRIMARY KEY(name,part))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS verified_sets (matchkey TEXT PRIMARY KEY, day TEXT, result TEXT)");
  }
  verified() {
    const map = /* @__PURE__ */ new Map();
    for (const row of this.sql.exec("SELECT matchkey,result FROM verified_sets"))
      map.set(row.matchkey, JSON.parse(row.result));
    return map;
  }
  remember(results, known3) {
    const first = lastDay(now(), -90);
    for (const r of results) {
      if (!r || r.day < first || JSON.stringify(known3.get(r.key)) === JSON.stringify(r)) continue;
      this.sql.exec("INSERT OR REPLACE INTO verified_sets (matchkey,day,result) VALUES (?,?,?)", r.key, r.day, JSON.stringify(r));
      known3.set(r.key, r);
    }
  }
  exists(name2) {
    return this.sql.exec("SELECT 1 FROM records WHERE name=? LIMIT 1", name2).toArray().length > 0;
  }
  write(name2, bytes) {
    this.sql.exec("DELETE FROM records WHERE name=?", name2);
    for (let i = 0; i < bytes.byteLength; i += partSize)
      this.sql.exec("INSERT INTO records VALUES (?,?,?)", name2, i / partSize, bytes.slice(i, i + partSize));
  }
  blob(name2) {
    const chunks = this.sql.exec("SELECT data FROM records WHERE name=? ORDER BY part", name2).toArray();
    return new Blob(chunks.map((row) => row.data));
  }
  snapshot() {
    if (!this.cache) {
      const day3 = this.sql.exec("SELECT max(name) AS key FROM records WHERE name LIKE 'day/%'").one().key;
      if (!day3) return null;
      this.cache = this.blob(day3).arrayBuffer().then(decode);
    }
    return this.cache;
  }
  // A single immutable migration package, checked by digest. No general write or replace endpoint.
  async initialize(req) {
    if (this.exists("installed")) return send({ error: "already_installed" }, 409);
    const size = Number(req.headers.get("content-length"));
    if (!size || size > 1e7) return send({ error: "invalid_size" }, 413);
    const bytes = await req.arrayBuffer();
    if (!await sameDigest(bytes, importDigest)) return send({ error: "invalid_import" }, 400);
    const pack = JSON.parse(new TextDecoder().decode(bytes));
    const snapshot = unbase64(pack.snapshot);
    const data = await decode(snapshot);
    if (this.exists("installed")) return send({ error: "already_installed" }, 409);
    this.ctx.storage.transactionSync(() => {
      this.write("day/" + data.today, snapshot);
      for (const [path, value] of Object.entries(pack.assets)) this.write("asset" + path, unbase64(value));
      this.write("installed", new Uint8Array([1]).buffer);
    });
    this.cache = Promise.resolve(data);
    await this.queueRefresh(true, "install");
    return send({ state: "installed", count: data.matches.length, columns: data.columns.length, files: Object.keys(pack.assets).length });
  }
  async store(data) {
    const stream = new Response(JSON.stringify(data)).body.pipeThrough(new CompressionStream("gzip"));
    const bytes = await new Response(stream).arrayBuffer();
    this.ctx.storage.transactionSync(() => this.write("day/" + data.today, bytes));
    this.cache = Promise.resolve(data);
  }
  async writeJson(key2, value) {
    const stream = new Response(JSON.stringify(value)).body.pipeThrough(new CompressionStream("gzip"));
    const bytes = await new Response(stream).arrayBuffer();
    this.ctx.storage.transactionSync(() => this.write(key2, bytes));
  }
  async readJson(key2) {
    return this.exists(key2) ? decode(await this.blob(key2).arrayBuffer()) : null;
  }
  async upstream(slot, path, body) {
    const res = await this.env.FEEDS.getByName(slot).fetch("https://internal/" + path, { method: "POST", body: JSON.stringify(body) });
    const reply = await res.json();
    if (!res.ok) throw Error(reply.error || "Provider error");
    return reply;
  }
  async base(previous, first, days) {
    const data = await collect2(previous, days, (code, from, last, older) => this.upstream(code, code === "eng_nvl" ? "uk-fixtures" : code === "flash" ? "global-fixtures" : "fixtures", { code, first: from, last, older }), first);
    if (data.matches.some((m) => m.source === "world" && !m.gender && !m.stale))
      await identifyClubs(data.matches, (items) => this.upstream("team-profiles", "team-profiles", { items }));
    if (data.sources.every((s) => s.error && !("failedDays" in s))) throw Error("All calendars failed");
    return data;
  }
  register(data, period, meta) {
    this.ctx.storage.transactionSync(() => this.details.plan(data));
    meta.columns = [.../* @__PURE__ */ new Set([...defaultColumns, ...meta.columns || [], ...data.columns || []])];
    const ids = /* @__PURE__ */ new Map();
    for (const m of data.matches) {
      if (m.source !== "world") continue;
      const id2 = m.raw.competitionId, season2 = m.raw.seasonNum;
      if (!Number.isSafeInteger(id2) || id2 <= 0) continue;
      if (m.raw.hasStandings || m.raw.competition?.hasStandings) ids.set(id2, { id: id2, league: m.league, season: season2 });
      else if (!ids.has(id2) && Number.isSafeInteger(season2) && season2 > 0 && (!m.season || !m.round))
        ids.set(id2, { id: id2, league: m.league, season: season2, seasonOnly: true });
    }
    meta.byPeriod ??= {};
    meta.byPeriod[period] = [...ids.values()];
  }
  async tables(data, meta) {
    meta.tableAttemptAt = Date.now();
    const tables = await this.upstream("asian-tables", "asia", { day: data.today }).catch(() => null);
    const asia2 = mergeAsianTables(tables, await this.readJson("tables/asia"));
    await this.writeJson("tables/asia", asia2);
    const comps = /* @__PURE__ */ new Map();
    for (const p of [-3, -2, -1, 2, 1, 0]) for (const item of meta.byPeriod?.[p] || []) {
      if (!item.seasonOnly || !comps.has(item.id) || comps.get(item.id).seasonOnly) comps.set(item.id, item);
    }
    for (const m of data.matches) {
      const id2 = m.raw.competitionId;
      if (m.source === "world" && (m.raw.hasStandings || m.raw.competition?.hasStandings) && Number.isSafeInteger(id2))
        comps.set(id2, { id: id2, league: m.league, season: m.raw.seasonNum });
    }
    const entries = [...comps.values()].filter((e) => !e.seasonOnly);
    const labels = [...comps.values()].filter((e) => e.seasonOnly);
    const previous = await this.readJson("tables/world");
    const stamp3 = Date.now();
    const cycle = meta.tableRetry && previous?.cycleAt && stamp3 >= previous.cycleAt && stamp3 - previous.cycleAt < 6 * 36e5 ? previous.cycleAt : stamp3;
    const current = /* @__PURE__ */ new Map();
    if (cycle !== stamp3) {
      for (const old of previous?.verified || []) {
        const e = comps.get(old.id);
        if (e && !e.seasonOnly && Number.isSafeInteger(e.season) && e.season > 0 && e.league === old.league && e.season === old.season && old.at >= cycle && old.at <= stamp3 && previous.ranks?.some((r) => r.competitionId === old.id && !r.stale)) current.set(old.id, old);
      }
    }
    const todo = entries.filter((e) => !current.has(e.id));
    const carried = (previous?.ranks || []).filter((r) => !r.stale && current.has(r.competitionId));
    const groups2 = [];
    const requests = [...todo, ...labels];
    const packs = [];
    for (let i = 0; i < requests.length; i += 25) {
      groups2.push(this.upstream("standings-" + i, "rankings", { items: requests.slice(i, i + 25) }).catch(() => ({})));
      if (groups2.length === 3 || i + 25 >= requests.length) packs.push(...await Promise.all(groups2.splice(0)));
    }
    const succeeded = new Set(packs.flatMap((x) => x.succeeded || []));
    const incoming = packs.flatMap((x) => x.ranks || []);
    for (const e of todo) if (succeeded.has(e.id) && incoming.some((r) => r.competitionId === e.id)) current.set(e.id, { ...e, at: stamp3 });
    const ok = new Set(current.keys());
    const inactive = new Set(packs.flatMap((x) => x.inactive || []).filter((id2) => !ok.has(id2) && todo.some((e) => e.id === id2)));
    const eligible = entries.length - inactive.size;
    const ranks = [...carried, ...incoming.filter((r) => ok.has(r.competitionId))], seasons = packs.flatMap((x) => x.seasons || []);
    const staleRanks = retainedRanks(previous, (r) => !ok.has(r.competitionId) && !inactive.has(r.competitionId) && comps.has(r.competitionId) && !comps.get(r.competitionId).seasonOnly);
    const keys = new Set(seasons.map((s) => s.id + "/" + s.num));
    for (const old of previous?.seasons || []) if (!keys.has(old.id + "/" + old.num) && comps.has(old.id)) seasons.push(old);
    const verified = [...current.values()];
    const asOf = ok.size ? new Date(Math.min(...verified.map((v) => v.at))).toISOString() : previous?.asOf || null;
    if (comps.size || previous) await this.writeJson("tables/world", { ranks, staleRanks, seasons, asOf, cycleAt: cycle, verified });
    const complete = !asia2.missing.length && ok.size === eligible;
    const status3 = complete ? "complete" : asia2.ranks.length || tables?.thaiAvailable || ok.size ? "partial" : "failed";
    meta.tables = {
      profileBatch: 10,
      status: status3,
      requested: todo.length,
      reused: entries.length - todo.length,
      asian: asia2.ranks.length,
      world: ranks.length,
      competitions: eligible,
      responded: ok.size,
      inactive: inactive.size,
      seasonOnly: labels.length,
      seasons: seasons.length,
      missingAsia: asia2.missing,
      staleAsian: asia2.staleRanks.length,
      staleWorld: staleRanks.length
    };
    if (complete) {
      meta.tablesAt = Date.now();
      meta.fullTablesDue = cycle + 6 * 36e5;
    }
    meta.tableRetry = complete ? 0 : Date.now() + 36e5;
  }
  async range(period, today, meta) {
    const name2 = "period/" + period;
    const first = lastDay(today, period < 0 ? period * 30 : period * 30 + 1);
    const previous = await this.readJson(name2) || { matches: [], columns: [], sources: [] };
    const data = await this.base(previous, first, 29);
    if (period < 0) {
      data.matches = data.matches.filter(archived);
      if (data.matches.some((m) => m.source === "world" && !m.gender)) {
        const prior = this.details.genderView(data, this.details.window(first, data.end));
        data.matches = await classifyFinals(
          prior.matches,
          previous.matches,
          (items, i) => this.upstream("history-teams-" + i, "details", { items })
        );
      }
      const pending = data.matches.filter((m) => m.source === "it_w" && !m.stale && m.home_set1 == null && !m.raw.detail_checked_at && m.raw.results_url);
      for (let i = 0; i < Math.min(pending.length, 96); i += 24) {
        const items = pending.slice(i, i + 24);
        const checks = await this.upstream("lvf-history-" + i, "lvf-finals", { items }).catch(() => []);
        if (!Array.isArray(checks)) break;
        for (const m of items) {
          const verified = checks.find((x) => x.key === m.key && x.start === m.start && x.home === m.home && x.away === m.away && x.home_score === m.home_score && x.away_score === m.away_score);
          if (!verified) continue;
          for (let n = 1; n <= 5; n++) for (const side of ["home", "away"]) {
            const k = side + "_set" + n;
            if (verified[k] != null) m[k] = verified[k];
          }
          for (const key2 of ["referees", "detail_checked_at", "ticket_url", "detail_unavailable"]) {
            if (verified.raw?.[key2] != null) m.raw[key2] = verified.raw[key2];
          }
        }
        if (!checks.some((x) => x.home_set1 != null)) break;
      }
      const untimed = data.matches.filter((m) => (m.source === "jp_m" || m.source === "jp_w") && !m.time && !m.stale);
      for (let i = 0; i < Math.min(untimed.length, 120); i += 24) {
        const items = untimed.slice(i, i + 24);
        const pack = await this.upstream("sv-history-" + i, "jp-times", { items }).catch(() => null);
        if (!pack?.results?.length) break;
        for (const m of items) {
          const hit = pack.results.find((x) => x.key === m.key && x.date === m.date && x.url === m.url + "?tab=info");
          if (!hit) continue;
          m.start = hit.start;
          m.time = hit.time;
          m.raw.time_source = hit.url;
          m.raw.time_checked_at = (/* @__PURE__ */ new Date()).toISOString();
          delete m.raw.time_note;
        }
        if (pack.limited) break;
      }
      if (untimed.length) data.matches.sort((a, b) => a.date.localeCompare(b.date) || (a.time || "99:99").localeCompare(b.time || "99:99"));
      for (const s of data.sources) s.count = data.matches.filter((m) => m.source === s.key).length;
      await this.writeJson("results/" + period, data.matches.filter(finished).map(compact));
    }
    await this.writeJson(name2, data);
    this.register(data, period, meta);
    return { start: first, end: data.end, count: data.matches.length, errors: data.sources.filter((s) => s.error).length };
  }
  async archive(data) {
    const records = data.matches.filter(finished).map(compact);
    for (const p of [-1, -2, -3]) {
      const rows = await this.readJson("results/" + p);
      if (rows) for (const m of rows) records.push(m);
    }
    const asia2 = await this.readJson("tables/asia"), world2 = await this.readJson("tables/world");
    return {
      records: records.concat(asia2?.matches || []),
      ranks: [...asia2?.ranks || [], ...world2?.ranks || []],
      seasons: new Map((world2?.seasons || []).map((s) => [s.id + "/" + s.num, s])),
      rankDates: { asia: asia2?.asOf, world: world2?.asOf }
    };
  }
  async queueRefresh(force = false, reason = "manual") {
    const store = this.ctx.storage;
    const data = await this.snapshot();
    if (!data) return "not_installed";
    if (reason === "cron") await store.put("volley_cron", Date.now());
    const pending = await store.get("calendar_pending");
    const scheduled = await store.getAlarm();
    if (this.collecting) return "busy";
    const meta = await store.get("statistics_v2");
    if (waitingForCalendar(meta)) {
      if (scheduled === null || scheduled > meta.calendarRetryAt) await store.setAlarm(meta.calendarRetryAt);
      return "wait";
    }
    if (pending && scheduled !== null) return "busy";
    if (!force && data.today === now() && Date.now() - Date.parse(data.updated) < 45e3) return "wait";
    await store.put("calendar_pending", reason);
    await store.setAlarm(calendarWake(now(), Date.now() + 150));
    return "started";
  }
  async fill(meta) {
    const batch = this.details.batch();
    if (!batch.length) return;
    const start = Date.now();
    const pack = await this.upstream("verified-world-details", "details", { items: batch.map((r) => JSON.parse(r.body)) }).catch(() => ({ result: batch.map((r) => ({ key: r.id, outcome: "failed" })), throttle: true }));
    const { sets, summary: summary2 } = this.ctx.storage.transactionSync(() => {
      const work = this.details.apply(batch, pack.result);
      this.remember(work.sets, /* @__PURE__ */ new Map());
      return work;
    });
    meta.lastBatch = summary2;
    meta.pauseUntil = pack.throttle ? Date.now() + 30 * 6e4 : Math.max(Date.now() + 3e3, start + detailCadence);
    meta.backfilled = (meta.backfilled || 0) + sets.length;
  }
  async autoStatus(meta, start, end, progress = false) {
    const store = this.ctx.storage;
    return {
      intervalMinutes: 10,
      zone: "Asia/Bangkok",
      cronAt: await store.get("volley_cron") || null,
      cronScheduledAt: await store.get("volley_scheduled") || null,
      lastCalendar: meta?.calendarAt || null,
      reason: meta?.reason || null,
      lastAttempt: meta?.calendarAttemptAt || null,
      retryAt: meta?.calendarRetryAt || null,
      consecutiveFailures: meta?.calendarFailures || 0,
      lastTables: meta?.tablesAt || null,
      tables: meta?.tables || null,
      windows: meta?.windows || {},
      lastTablesAttempt: meta?.tableAttemptAt || null,
      tablesRetryAt: meta?.tableRetry || null,
      lastBatch: meta?.lastBatch || null,
      scheduled: await store.getAlarm(),
      active: this.collecting || !waitingForCalendar(meta) && !!meta?.queue?.length,
      problems: meta?.problems || {},
      ...progress ? { progress: this.details.progress(start, end) } : {}
    };
  }
  async alarm() {
    if (this.running) return;
    this.running = true;
    const store = this.ctx.storage;
    try {
      const meta = await store.get("statistics_v2") || { windows: {} };
      meta.problems ??= {};
      const today = now();
      if (waitingForCalendar(meta)) {
        await store.setAlarm(meta.calendarRetryAt);
        return;
      }
      const pending = await store.get("calendar_pending");
      const freshDay = meta.day !== today || meta.automatic !== 3;
      const expired = Date.now() - (meta.calendarAt || 0) > cadence + 9e4;
      if (freshDay || pending || expired || meta.calendarRetryAt) {
        this.collecting = true;
        const data = await this.snapshot();
        if (!data) return;
        meta.calendarAttemptAt = Date.now();
        meta.calendarAttemptDay = today;
        try {
          const result = await this.base(data, today, 30);
          this.details.expire(today);
          this.sql.exec("DELETE FROM verified_sets WHERE day<?", lastDay(today, -90));
          this.remember(result.matches.map(toSaved), this.verified());
          this.register(result, 0, meta);
          await this.store(result);
        } catch {
          meta.calendarFailures = (meta.calendarFailures || 0) + 1;
          const delay = Math.min(cadence, 6e4 * 2 ** Math.min(4, meta.calendarFailures - 1));
          meta.calendarRetryAt = calendarWake(today, Date.now() + delay);
          meta.version = meta.problems.calendar = Date.now();
          await store.delete("calendar_pending");
          await store.put("statistics_v2", meta);
          await store.setAlarm(meta.calendarRetryAt);
          return;
        }
        meta.day = today;
        meta.automatic = 3;
        meta.calendarAt = Date.now();
        meta.reason = pending || (meta.calendarRetryAt ? "retry" : "timer");
        meta.calendarRetryAt = 0;
        meta.calendarFailures = 0;
        delete meta.problems.calendar;
        meta.version = Date.now();
        if (freshDay) meta.queue = [];
        if (meta.tables && !meta.tables.status && meta.tables.responded < meta.tables.competitions) {
          meta.tableAttemptAt = meta.tablesAt;
          meta.tables.status = "partial";
          meta.tablesAt = null;
        }
        const catchUp = meta.collectionRevision !== 5 && Object.values(meta.windows).some((w) => w?.start);
        meta.collectionRevision = 5;
        const todo = new Set(meta.queue || []);
        if (catchUp) {
          todo.delete("tables");
          for (const p of [-1, 1, 2, -2, -3]) todo.add(p);
          todo.add("tables");
        }
        for (const p of [-1, 1, 2, -2, -3]) {
          const w = meta.windows[p];
          if (freshDay || !w || Date.now() - w.checked >= (w.errors ? 36e5 : p === -1 ? 6 * 36e5 : 24 * 36e5)) todo.add(p);
        }
        if (meta.tables?.status === "partial" && meta.tables?.inactive != null && meta.tables.profileBatch !== 10 && meta.tables.responded < meta.tables.competitions && meta.profileRetryVersion !== 1) {
          todo.add("tables");
          meta.profileRetryVersion = 1;
        }
        if (meta.tableRetry ? Date.now() >= meta.tableRetry : freshDay || !meta.tablesAt || Date.now() >= (meta.fullTablesDue || meta.tablesAt + 6 * 36e5)) todo.add("tables");
        meta.queue = [...todo];
        await store.delete("calendar_pending");
      } else if (meta.queue?.length) {
        this.collecting = true;
        const task2 = meta.queue.shift();
        try {
          if (task2 === "tables") {
            await this.tables(await this.snapshot(), meta);
          } else {
            const result = await this.range(task2, today, meta);
            meta.windows[task2] = { ...result, checked: Date.now() };
          }
          if (task2 === "tables" && meta.tableRetry) meta.problems.tables = meta.tableAttemptAt;
          else delete meta.problems[task2];
        } catch {
          meta.problems[task2] = Date.now();
          if (task2 === "tables") meta.tableRetry = Date.now() + 36e5;
          else meta.windows[task2] = { ...meta.windows[task2], errors: 1, checked: Date.now() };
        }
        meta.version = Date.now();
      } else if (Date.now() >= (meta.pauseUntil || 0)) await this.fill(meta);
      await store.put("statistics_v2", meta);
      const next = this.details.next();
      const immediate = meta.queue?.length || await store.get("calendar_pending");
      const primary = (meta.calendarAt || Date.now()) + cadence + 95e3;
      const target = immediate ? Date.now() + 600 : Math.min(primary, next == null ? primary : Math.max(next, meta.pauseUntil || 0));
      await store.setAlarm(calendarWake(today, Math.max(target, Date.now() + 500)));
    } finally {
      this.collecting = false;
      this.running = false;
    }
  }
  async analyze(m, base3, limit) {
    const rows = await this.archive(base3);
    let more = false;
    const saved = this.verified();
    if (m.source === "world") {
      try {
        const extra2 = await this.upstream("form-" + m.id, "form", { match: withSaved(m, saved) });
        for (const row of [extra2.played, ...extra2.matches.map(toSaved)]) if (row) saved.set(row.key, row);
        rows.records.push(...extra2.matches);
        rows.ranks.push(...extra2.ranks);
        more = extra2.matches.length > 0;
      } catch {
      }
    }
    const stats = analysis(m, indexRows(rows.records.map((r) => withSaved(r, saved)), rows.ranks), limit);
    const played2 = withSaved(m, saved);
    const sets = played2 === m ? null : toSaved(played2)?.sets;
    return send({ ...stats, limit, more, sets, rankDates: rows.rankDates });
  }
  async fetch(req) {
    const u = new URL(req.url), q = u.searchParams, path = u.pathname;
    const visitor = req.headers.get("X-Volley-Public") === "1";
    if (path === "/api/initialize") return this.initialize(req);
    if (path === "/cron") {
      const scheduled = Number(req.headers.get("X-Scheduled-Time"));
      if (Number.isSafeInteger(scheduled) && scheduled > 0) await this.ctx.storage.put("volley_scheduled", scheduled);
      return send({ state: await this.queueRefresh(false, "cron") });
    }
    if (!routes.has(path)) {
      const key2 = "asset" + path;
      if (!this.exists(key2)) return send({ error: "not_found" }, 404);
      return new Response(req.method === "HEAD" ? null : this.blob(key2), { headers: {
        ...headers,
        "Content-Type": media[path.split(".").pop()] || "application/octet-stream",
        "Content-Security-Policy": csp
      } });
    }
    if (path === "/api/refresh") return send({ state: await this.queueRefresh() }, 202);
    const base3 = await this.snapshot();
    if (!base3) return send({ error: "not_installed" }, 503);
    const period = Number(q.get("period") || 0);
    if (![-3, -2, -1, 0, 1, 2].includes(period)) return send({ error: "invalid_period" }, 400);
    const meta = await this.ctx.storage.get("statistics_v2");
    const age = Date.now() - Date.parse(base3.updated);
    const due = meta?.automatic !== 3 || base3.today !== now() || age >= cadence + 9e4;
    const timer = await this.ctx.storage.getAlarm();
    const waiting = waitingForCalendar(meta);
    let busy = this.collecting || !waiting && !!meta?.queue?.length || !!await this.ctx.storage.get("calendar_pending");
    if (!visitor && !this.running && (timer === null || !waiting && !busy && due)) {
      const state2 = await this.queueRefresh(true, "recovery");
      busy = state2 === "started" || state2 === "busy";
    }
    if (path === "/api/automation") {
      const today = now();
      const start = period ? lastDay(today, period < 0 ? period * 30 : period * 30 + 1) : today;
      const end = lastDay(start, period ? 29 : 30);
      return send({ start, end, ...await this.autoStatus(meta, start, end, true), busy });
    }
    const last = this.sql.exec("SELECT MAX(rowid) AS n FROM verified_sets").one().n || 0;
    const revision = "calendar-v4_coverage5_" + base3.updated + "_" + (meta?.version || 0) + "_" + period + "_" + last + "_" + (meta?.lastBatch?.at || 0);
    const windows2 = meta?.windows || {};
    if (path === "/api/schedule" && q.get("since") === revision)
      return send({ unchanged: true, busy, server_date: now(), windows: windows2 });
    const snapshot = period ? await this.readJson("period/" + period) : base3;
    if (!snapshot) return send({ error: "preparing", busy, windows: windows2 }, 503);
    const stale = !!meta?.problems?.[period || "calendar"];
    const patches = this.details.window(snapshot.today, snapshot.end);
    const data = stale ? snapshot : this.details.genderView(snapshot, patches);
    const current = period ? base3 : data;
    if (path === "/api/analysis") {
      const m = data.matches.find((x) => x.key === q.get("key"));
      const n = Number(q.get("limit") || 10);
      if (![5, 10, 20].includes(n)) return send({ error: "invalid_limit" }, 400);
      if (!m) return send({ error: "not_found" }, 404);
      return this.analyze(m, current, n);
    }
    const scope = q.get("scope") || "all", slice = subset(data, scope, q);
    if (!slice) return send({ error: "invalid_scope" }, 400);
    const rows = await this.archive(current);
    const saved = this.verified();
    const idx = indexRows(rows.records.map((m) => withSaved(m, saved)), rows.ranks);
    const matches2 = slice.matches.map((m) => enrich(enrichDetail(withSaved(stale ? { ...m, stale: true } : m, saved), patches.get(m.key), rows.seasons), idx));
    const headings = /* @__PURE__ */ new Set([...defaultColumns, ...meta?.columns || [], ...slice.columns]);
    for (const m of matches2) for (const k of Object.keys(m.raw)) headings.add("raw." + k);
    const view = { ...slice, period, rankDates: rows.rankDates, columns: [...headings], matches: matches2 };
    if (view.sources.some((s) => s.backupCount != null)) view.sources = view.sources.map((s) => {
      if (s.backupCount == null) return s;
      const retained = matches2.filter((m) => m.source === s.key);
      return {
        ...s,
        backupCount: retained.filter((m) => !m.stale && m.raw.calendar_backup).length,
        staleCount: retained.filter((m) => m.stale).length
      };
    });
    if (view.sources.some((s) => s.failedCalendars)) view.sources = view.sources.map((s) => s.failedCalendars ? { ...s, staleCount: matches2.filter((m) => m.source === s.key && m.stale).length } : s);
    if (view.sources.some((s) => s.failedDays)) view.sources = view.sources.map((s) => {
      if (!s.failedDays) return s;
      const filtered = s.failedDays.filter((day3) => day3 >= slice.today && day3 <= slice.end && (scope === "all" || scope === "today" && day3 === slice.today || scope === "future" && day3 > slice.today || scope === day3));
      return {
        ...s,
        failedDays: filtered,
        staleCount: matches2.filter((m) => m.source === s.key && m.stale).length,
        error: filtered.length ? s.error : null
      };
    });
    if (visitor) view.sources = view.sources.map((s) => s.error ? { ...s, error: "กำลังรอตรวจสอบข้อมูลจากต้นทาง" } : s);
    if (stale) view.sources = view.sources.map((s) => ({ ...s, error: s.error || "ยังอัปเดตตารางไม่ได้ กำลังแสดงข้อมูลเดิม" }));
    if (path === "/api/quality") return send({ ...overview(view), total: matches2.length, updated: data.updated, period, automation: await this.autoStatus(meta, slice.today, slice.end, true) });
    if (path === "/api/schedule") return send({ ...view, busy, revision, windows: windows2, server_date: now(), automation: await this.autoStatus(meta, slice.today, slice.end) });
    const isCsv = path === "/export.csv";
    const name2 = "volleyball-" + view.today + "-" + scope + (isCsv ? ".csv" : ".json");
    return new Response(isCsv ? csv(view) : JSON.stringify(view), { headers: {
      ...headers,
      "Content-Type": isCsv ? "text/csv; charset=utf-8" : "application/json",
      "Content-Disposition": 'attachment; filename="' + name2 + '"'
    } });
  }
};
export {
  LeagueFeed,
  ScheduleStore,
  publicThaiApi,
  queueVolleyDay,
  refreshPublicThai,
  serveVolleyDay
};
