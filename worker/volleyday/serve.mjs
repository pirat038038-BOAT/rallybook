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
function day(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || new Date(value).toISOString().slice(0, 10) !== value) throw Error("Invalid schedule day");
  return value;
}
function tomorrow(date) {
  return new Date(Date.parse(day(date)) + 864e5).toISOString().slice(0, 10);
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
function jpDay($, date, season, gender) {
  const list = $("dl#match-list");
  const headers2 = list.length ? list.children("dt") : $.root().children("dt");
  const games = list.length ? list.children("dd") : $.root().children("dd");
  if (!headers2.length || games.length !== headers2.length) throw Error("Invalid SV.LEAGUE rows on " + date);
  return games.toArray().map((node, i) => {
    const header = headers2.eq(i);
    const game = $(node);
    const href = (name) => game.find("a").filter((_, el) => clean($(el).text()) === name).first().attr("href");
    const detail2 = href("Detail");
    const id = detail2?.match(/^\/en\/match\/detail\/(\d+)\/?$/)?.[1];
    const teams = game.children("ul").children("li");
    if (!id || teams.length !== 2) throw Error("Invalid SV.LEAGUE fixture on " + date);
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
      const name = clean(img.attr("alt")) || clean(a.text()) || logo2?.split("/").pop()?.split(".")[0] || null;
      broadcasts.push({ name, logo: logo2, url: link(a.attr("href")) });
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
      id,
      url: jp + detail2,
      country: "Japan",
      league: "SV.LEAGUE " + title(gender),
      gender,
      season,
      round: clean(header.children("div").children("b").text()),
      venue: clean(header.children("div").children("p").text()),
      raw,
      start: localTime(date, note)
    };
    sides.forEach((side, index) => {
      const team = teams.eq(index);
      const label = clean(team.children("b").text());
      const cells = team.children("div.game").children("span");
      if (!label || cells.length !== 6 || clean(team.children("em").text()) !== side.toUpperCase()) {
        throw Error("Invalid SV.LEAGUE score columns for " + id);
      }
      row[side] = label;
      row[side + "_logo"] = link(team.children("img").attr("src"));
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
  const base2 = jp + "/en/match/sv/" + title(gender).toLowerCase() + "/";
  return async (get, first, last, previous) => {
    const end = tomorrow(last);
    const rows = [];
    for (let month = first.slice(0, 7); month <= end.slice(0, 7); ) {
      const [y, m] = month.split("-").map(Number);
      const year = m >= 7 ? y : y - 1;
      const season = year + "-" + String(year + 1).slice(-2);
      const monthly = base2 + "?s=" + year + "&y=" + y + "&m=" + m;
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
          const date = day(month + "-" + pad(d));
          if (date < first || date > end) continue;
          const page = String(d) === active ? $ : load(await get(monthly + "&d=" + d + "&mode=ajax"));
          rows.push(...jpDay(page, date, season, gender));
        }
      }
      month = new Date(Date.UTC(y, m, 1)).toISOString().slice(0, 7);
    }
    if (!rows.length) return [];
    const prior = new Map(previous.map((row) => [String(row.id), row.start]));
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
      const $ = load(await get(base2.replace("/match/", "/team/")));
      for (const el of $("li > div img[src]").toArray()) {
        const logo2 = link($(el).attr("src"));
        const team = $(el).closest("li");
        const name = clean(team.children("b").text());
        if (name && logo2) teams.set(logo2, { name, url: link(team.find("ul > li > a").first().attr("href")) });
      }
    }
    for (const row of rows) {
      if (row.start.length === 10 && ["live", "finished"].includes(row.status)) {
        const old = prior.get(row.id);
        if (typeof old === "string" && old.startsWith(row.start + "T") && old.endsWith("+09:00")) {
          row.start = old;
        } else {
          const $ = load(await get(row.url + "?tab=info"));
          const stamp3 = $("div.date").first();
          if (clean(stamp3.children("em").first().text()) !== row.start.replace(/-/g, ".")) {
            throw Error("Incorrect SV.LEAGUE detail day for " + row.id);
          }
          row.start = localTime(row.start, stamp3.children("em").eq(1).text() || stamp3.nextAll("b").first().text());
        }
      }
      if (row.start.length === 10) row.raw.time_note = "Time not published (Japan local date)";
      for (const side of sides) {
        const team = teams.get(row[side + "_logo"]);
        row.raw[side + "_short"] = row[side];
        row[side] = team?.name || row[side];
        row.raw[side + "_url"] = team?.url || null;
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
function krGame(game, start, gender, season) {
  const raw = { ...game };
  raw.broadcasts = (game.gtv || "").split(",").map(clean).filter(Boolean).map((name) => ({ name, logo: null, url: null }));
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
    season,
    round: [game.leagueName, game.roundName].filter(Boolean).join(" · ") || null,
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
  const division = gender === "F" ? "2" : "1";
  return async (get, first, last) => {
    const seasons = await payload(get, "/matches/001/seasons");
    if (!Array.isArray(seasons) || !seasons.length) throw Error("Missing KOVO seasons");
    const end = tomorrow(last);
    const rows = [];
    for (const season of seasons) {
      const opened = day(season.openedAt), closed = day(season.closedAt);
      if (opened > end || closed < first) continue;
      if (!season.season) throw Error("Missing KOVO season code");
      for (let n = 0; ; n++) {
        const query = new URLSearchParams({
          gcode: "001",
          seasonCode: season.season,
          gender: division,
          page: String(n),
          size: "500"
        });
        const { page, content } = await payload(get, "/stat/game-schedule?" + query);
        if (page?.number !== n || !Number.isInteger(page.totalPages) || !Array.isArray(content)) {
          throw Error("Invalid KOVO schedule page");
        }
        for (const game of content) {
          if (game.gender !== division || game.seasonCode !== season.season || !("gstime" in game)) {
            throw Error("Incorrect KOVO division, season or time");
          }
          const date = day(game.gdate);
          if (date < first || date > end) continue;
          const stamp3 = localTime(date, game.gstime);
          if (game.gstime && stamp3 === date) throw Error("Incorrect KOVO time");
          const local2 = bangkok(stamp3);
          if (first <= local2 && local2 <= last) {
            rows.push(krGame(game, stamp3, gender, opened.slice(0, 4) + "/" + closed.slice(0, 4)));
          }
        }
        if (n + 1 >= page.totalPages) break;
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
import { load as load2 } from "./slim.mjs";
var womenURL = "https://www.legavolleyfemminile.it/calendario/";
var resultsURL = "https://www.legavolleyfemminile.it/risultati/";
var menURL = "https://www.legavolley.it/calendario/";
var plusURL = "https://www.plusliga.pl/games.html";
var host = "https://www.tauronliga.pl";
var cupURL = host + "/ppcup/nocookies/1.html";
var sides2 = ["home", "away"];
var pad2 = (n) => String(n).padStart(2, "0");
var bangkok2 = (ms) => new Date(ms + 7 * 36e5).toISOString().slice(0, 10);
function check(ok, message) {
  if (!ok) throw new Error(message);
}
function text(node) {
  return node.text().replace(/\s+/g, " ").trim();
}
function clean2(value) {
  return value && value !== "-" && value !== "—" ? value : null;
}
function num(value) {
  return /^\d+$/.test(value) ? Number(value) : null;
}
function attr(node, name) {
  const value = node.attr(name);
  check(value, "Missing calendar attribute " + name);
  return value;
}
function image(node, base2) {
  const path = node.find("img[src]").first().attr("src");
  return path && !path.includes("empty_logo_") ? new URL(path, base2).href : null;
}
function dayISO(day2, month, year) {
  const iso = year + "-" + pad2(month) + "-" + pad2(day2);
  check(new Date(iso).toISOString().slice(0, 10) === iso, "Invalid calendar day");
  return iso;
}
var zones = {
  Italy: new Intl.DateTimeFormat("en", { timeZone: "Europe/Rome", timeZoneName: "longOffset" }),
  Poland: new Intl.DateTimeFormat("en", { timeZone: "Europe/Warsaw", timeZoneName: "longOffset" })
};
function match(id, day2, clock, year, country, gender) {
  check(/^\d+$/.test(id) && Number.isInteger(year), "Invalid calendar match or season");
  const row = {
    id,
    country,
    gender,
    start: day2,
    season: year + "/" + (year + 1),
    raw: { broadcasts: [] },
    status: "scheduled",
    venue: null,
    home_score: null,
    away_score: null
  };
  if (/^\d{1,2}:\d\d$/.test(clock)) {
    const local2 = day2 + "T" + clock.padStart(5, "0") + ":00";
    const parts = zones[country].formatToParts(/* @__PURE__ */ new Date(local2 + "+01:00"));
    const offset = parts.find((p) => p.type === "timeZoneName")?.value.slice(3);
    check(offset && /^\+0[12]:00$/.test(offset), "Invalid European offset");
    row.start = local2 + offset;
  } else row.raw.time_note = clock || (country === "Italy" ? "Time not provided" : "ยังไม่ระบุเวลาแข่งขัน");
  for (const side of sides2) for (let i = 1; i <= 5; i++) row[side + "_set" + i] = null;
  return row;
}
function inRange(row, first, last) {
  const day2 = row.start.length === 10 ? row.start : bangkok2(Date.parse(row.start));
  return first <= day2 && day2 <= last;
}
function italianTeams(row, teams, base2) {
  check(teams.length === 2, "Expected two Italian teams");
  sides2.forEach((side, i) => {
    const team = teams.eq(i);
    const link3 = team.find("a");
    check(link3.length === 1 && text(link3), "Italian team missing");
    row[side] = text(link3);
    row[side + "_logo"] = image(team, base2);
    row.raw[side + "_url"] = new URL(attr(link3, "href"), base2).href;
  });
}
function italianTV(node) {
  const links = node.find("a[href]");
  return Array.from({ length: links.length }, (_, i) => {
    const a = links.eq(i);
    const logo2 = a.children("img").attr("src") ?? null;
    const name = a.attr("title") || clean2(text(a)) || logo2?.split("/").pop()?.split(".")[0] || null;
    return { name, logo: logo2, url: attr(a, "href") };
  });
}
var women = async (get, first, last) => {
  const page = load2(await get(womenURL));
  const href = attr(page('ul[aria-labelledby="filtroSerie"] a.active'), "href");
  const season = /[?&]stagione=(\d{4})\b/.exec(href);
  check(season, "LVF season missing");
  const year = Number(season[1]);
  const rows = /* @__PURE__ */ new Map();
  function parse($, results) {
    const tables = $("table.risultati");
    check(tables.length || $("#filtroGiornata").length, "LVF calendar or results missing");
    tables.each((_, el) => {
      const card = $(el);
      const cells = card.find("thead > tr > th");
      check(cells.length === 7, "LVF columns changed");
      const [d, m, y] = text(cells.eq(1)).split("/").map(Number);
      const day2 = dayISO(d, m, y);
      const url = new URL(attr(cells.eq(6).find('a[href*="/match-center/"]'), "href"), womenURL).href;
      const id = /\/match-center\/(\d+)\/?$/.exec(url)?.[1];
      check(id, "LVF match ID missing");
      const row = match(id, day2, text(cells.eq(2)), year, "Italy", "F");
      if (!inRange(row, first, last)) return;
      row.url = url;
      row.raw.match_number = clean2(text(cells.eq(0)));
      row.raw.broadcasts = italianTV(cells.eq(5));
      italianTeams(row, card.find("tbody > tr > td"), womenURL);
      if (results) {
        row.league = text($("#filtroCompetizione"));
        row.round = text($("#filtroGiornata")).replace(/ - [^-]+$/, "");
        const scores2 = card.find("tbody > tr > th");
        check(scores2.length === 2, "LVF results columns changed");
        const home = num(text(scores2.eq(0))), away = num(text(scores2.eq(1)));
        if (home !== null && away !== null) {
          row.home_score = home;
          row.away_score = away;
        }
        row.status = [row.home_score, row.away_score].includes(3) ? "finished" : "unknown";
        row.venue = clean2(text(cells.eq(3)));
        row.raw.note = clean2(text(cells.eq(4)));
      } else {
        const competition = cells.eq(3);
        check(competition.children("br").length === 1, "LVF competition missing");
        row.league = text(competition.contents().first());
        row.round = text(competition).slice(row.league.length).trim();
        row.venue = clean2(text(cells.eq(4)));
      }
      check(row.league && row.round, "LVF competition or round missing");
      rows.set(id, row);
    });
  }
  parse(page, false);
  if (first <= bangkok2(Date.now())) {
    for (const url of [resultsURL, resultsURL + "?serie=2&stagione=" + year]) {
      parse(load2(await get(url)), true);
    }
  }
  return Array.from(rows.values());
};
var months = "gen feb mar apr mag giu lug ago set ott nov dic".split(" ");
function italianDates(label, year) {
  const dates = Array.from(label.toLowerCase().matchAll(/(\d{1,2})\s+([a-z]{3})\b/g), (m) => {
    const month = months.indexOf(m[2]) + 1;
    return dayISO(Number(m[1]), month, month < 7 ? year + 1 : year);
  });
  check(dates.length, "SuperLega dates missing");
  return dates.sort();
}
function menRow($, card, year, league2, period, url) {
  const foot = card.find(".match-foot");
  const stamp3 = text(foot.children("span").first());
  const dates = italianDates(stamp3, year);
  check(dates.length === 1, "Ambiguous SuperLega match date");
  const id = attr(card, "data-match-id");
  const row = match(id, dates[0], stamp3.match(/\b\d{1,2}:\d\d\b/)?.[0] || stamp3, year, "Italy", "M");
  const meta = card.find(".match-meta");
  check(meta.length && meta.children("b").length, "SuperLega match information missing");
  const info = /* @__PURE__ */ Object.create(null);
  meta.children("i").each((_, element) => {
    const [key, ...parts] = text($(element)).split(":");
    info[key.trim().toLowerCase()] = clean2(parts.join(":").trim());
  });
  const { impianto, arbitri, note, ...extra } = info;
  Object.assign(row, {
    league: league2,
    round: period,
    venue: impianto || null,
    url: "https://www.legavolley.it/dettaglio-partita/?gara=" + id
  });
  const links = Object.fromEntries(card.find(".match-actions a[href]").toArray().map((a) => [text($(a)), attr($(a), "href")]));
  Object.assign(row.raw, {
    round_url: url,
    phase: clean2(text(meta.children("b"))),
    referees: arbitri || null,
    note: note || null,
    broadcasts: italianTV(foot),
    links,
    ...extra
  });
  const teams = card.find("div.match-team");
  italianTeams(row, teams, menURL);
  sides2.forEach((side, i) => {
    const team = teams.eq(i);
    const sets = team.children("span").slice(1);
    check(sets.length === 5 && team.children("strong").length === 1, "SuperLega score columns changed");
    row[side + "_score"] = num(text(team.children("strong")));
    for (let n = 1; n <= 5; n++) row[side + "_set" + n] = num(text(sets.eq(n - 1)));
  });
  const state2 = [card.attr("class"), stamp3, note].join(" ").toLowerCase();
  if (/rinviat|posticipat/.test(state2)) row.status = "postponed";
  else if (state2.includes("annullat")) row.status = "cancelled";
  else if ([row.home_score, row.away_score].includes(3)) row.status = "finished";
  else if (state2.includes("live") || row.home_set1 !== null) row.status = "live";
  if (!["finished", "live"].includes(row.status)) row.home_score = row.away_score = null;
  return row;
}
var men = async (get, first, last) => {
  const page = load2(await get(menURL));
  const year = Number(attr(page('select[data-lvsa-param="stagione"] option[selected]'), "value"));
  const league2 = text(page('select[data-lvsa-param="campionato"] option[selected]'));
  const buttons = page("button[data-round]");
  check(buttons.length && league2, "SuperLega competition or rounds missing");
  const rows = [];
  const earliest = new Date(Date.parse(first) - 864e5).toISOString().slice(0, 10);
  for (const button of buttons.toArray()) {
    const tab = page(button);
    const dates = italianDates(text(tab.children("small")), year);
    if (dates[dates.length - 1] < earliest || dates[0] > last) continue;
    const source = attr(tab, "data-lvsa-url");
    check(source.startsWith(menURL + "?"), "Unexpected SuperLega calendar URL");
    const $ = tab.attr("aria-current") === "true" ? page : load2(await get(source));
    const active = $('button[data-round][aria-current="true"]');
    check(active.attr("data-round") === tab.attr("data-round"), "SuperLega round mismatch");
    const period = text(tab.contents().first());
    const cards = $("#calendar-list > article[data-match-id]");
    check(period && cards.length, "SuperLega match list missing");
    cards.each((_, card) => {
      const row = menRow($, $(card), year, league2, period, source);
      if (inRange(row, first, last)) rows.push(row);
    });
  }
  return rows;
};
function polishMatch(stamp3, id, league2) {
  const parts = /^(\d{1,2})\.(\d{1,2})\.(\d{4})(?:, (\d{1,2}:\d\d))?$/.exec(stamp3);
  check(parts, "Missing Polish calendar date");
  const month = Number(parts[2]), year = Number(parts[3]);
  const day2 = dayISO(Number(parts[1]), month, year);
  const row = match(id, day2, parts[4] || "", month < 7 ? year - 1 : year, "Poland", "M");
  row.league = league2;
  return row;
}
function polishTV($, imgs, label) {
  return imgs.toArray().map((img) => ({
    name: $(img).attr(label) ?? null,
    url: null,
    logo: new URL(attr($(img), "src"), host).href
  }));
}
function polishTiles($, source) {
  const tiles = /* @__PURE__ */ new Map();
  $("div[data-game-id][data-game-source=" + source + "]").each((_, tile) => {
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
    for (const status2 of (tile.attr("class") || "").split(/\s+/)) {
      if (states.has(status2)) {
        row.status = states.get(status2);
        row.raw.status = status2;
      }
    }
    tile.find("[data-synced-games-content]").each((_, el) => {
      const value = num(text($(el)));
      if (value !== null) values.set(attr($(el), "data-synced-games-content"), value);
    });
    const links = /* @__PURE__ */ new Map();
    tile.find("a.btn[href]").each((_, link3) => {
      const name = text($(link3)), href = attr($(link3), "href");
      if (name && !href.startsWith("#")) {
        const absolute = /^https?:/.test(href) ? href : new URL(href, host).href;
        links.set(name, absolute.replace(/#$/, ""));
      }
    });
    row.raw.links = Object.fromEntries(links);
    if (!row.raw.broadcasts.length) row.raw.broadcasts = polishTV($, tile.find(".gamesbox-header img[src]"), "alt");
  }
  const home = values.get("setsTeamA") ?? num(text(cells.eq(0)));
  const away = values.get("setsTeamB") ?? num(text(cells.eq(1)));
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
  sides2.forEach((side, i) => {
    row[side] = text(teams.eq(i));
    row[side + "_logo"] = image(logos.eq(i), host);
  });
}
var league = async (get, first, last) => {
  const $ = load2(await get(plusURL));
  const tiles = polishTiles($, "g");
  const cards = $("section[data-game-id]");
  check(cards.length, "PlusLiga schedule missing");
  const rows = [];
  cards.each((_, el) => {
    const card = $(el);
    const box = card.find("div.game-date");
    const row = polishMatch(text(box.children("span").first()), attr(card, "data-game-id"), "PlusLiga");
    if (!inRange(row, first, last)) return;
    polishTeams(row, card.find("div.game-team"), card.find("div.game-logo"));
    const period = card.closest("section[data-term]");
    row.round = attr(period, "data-term");
    row.url = new URL(attr(card.find(".game-more > a"), "href"), host).href;
    Object.assign(row.raw, {
      phase: period.attr("data-phase") ?? null,
      stage: text(box.find(".game-stage")),
      phase_round: period.attr("data-round") ?? null,
      team_ids: card.attr("data-team") ?? null,
      broadcasts: polishTV($, card.find(".game-tv img[src]"), "title")
    });
    const note = box.find("span[title]").toArray().map((s) => $(s).attr("title")).join(" ");
    if (note) row.raw.time_note = note;
    polishScores($, row, card.find("span.game-score"), tiles.get(row.id));
    rows.push(row);
  });
  return rows;
};
var cup = async (get, first, last) => {
  const home = load2(await get(cupURL));
  const path = attr(home('a:contains("Terminarz i wyniki")'), "href");
  check(/^\/ppcup\/id\/\d+\/pagesId\/\d+\.html$/.test(path), "Unexpected Polish Cup schedule path");
  const source = host + path.replace(/\.html$/, "/nocookies/1.html");
  const $ = load2(await get(source));
  const tiles = polishTiles($, "e");
  const games = $("table.pp_games_list tr:has(> td)");
  check(games.length, "Polish Cup schedule missing");
  const rows = [];
  games.each((_, el) => {
    const game = $(el);
    const href = attr(game.find(".pp_games_buttons > span > a"), "href");
    const id = /\/gid\/(\d+)\//.exec(href)?.[1];
    check(id, "Polish Cup match ID missing");
    const row = polishMatch(text(game.children("td").first()), id, "TAURON Puchar Polski Mężczyzn");
    if (!inRange(row, first, last)) return;
    row.url = new URL(href, host).href;
    row.raw.match_number = text(game.children("td.pp_games_number"));
    row.round = "Mecz nr " + row.raw.match_number;
    row.raw.calendar_url = source;
    polishTeams(row, game.children("td.pp_games_team"), game.children("td.pp_games_logo"));
    for (const side of sides2) {
      const seed = /^(\d+)\s*dr\.\s*FZ$/i.exec(row[side]), winner = /^W(\d+)$/i.exec(row[side]);
      if (seed) row.raw[side + "_note"] = "ทีมอันดับ " + seed[1] + " ตามเกณฑ์รอบปกติ (FZ)";
      if (winner) row.raw[side + "_note"] = "ผู้ชนะการแข่งขันหมายเลข " + winner[1];
    }
    polishScores($, row, game.find("td.pp_games_results > div"), tiles.get(row.id));
    rows.push(row);
  });
  return rows;
};
var europe = { it_m: men, it_w: women, pl_m: league, pl_cup: cup };

// worker/national.ts
import { load as load3 } from "./slim.mjs";
var endpoint = "https://www.fivb.org/Vis2009/XmlRequest.asmx?Request=";
var matchFields = [
  "No NoTournament NoInTournament NoPool NoPoolRound DateLocal TimeLocal DateTimeLocal DateTimeUtc",
  "BeginDateTimeUtc EndDateTimeUtc City CountryCode CountryName Hall Format ScheduleInfo",
  "Status StatusText MatchPointsA MatchPointsB MatchResultText SetsResultsText NbSets ResultType ResultTypeText",
  "NoTeamA TeamACode TeamAName TeamAText TeamACalculatedCode TeamACalculatedName TeamAShirtColor TeamALiberoUniformColor",
  "NoTeamB TeamBCode TeamBName TeamBText TeamBCalculatedCode TeamBCalculatedName TeamBShirtColor TeamBLiberoUniformColor",
  ...Array.from({ length: 7 }, (_, index) => ["PointsTeamASet", "PointsTeamBSet", "DurationSet"].map((field) => field + (index + 1)).join(" ")),
  "NoReferee1 NoReferee2 NoRefereeChallenge NoRefereeDelegate Referee1Name Referee2Name Referee1FederationCode Referee2FederationCode",
  "DurationTotal FullDuration NbSpectators NoDocumentP2 NoDocumentScoresheet WinnerRank LoserRank",
  "IsFreeEntrance BuyTicketsUrl HasLiveData LiveScoreFromScoresheet LiveStreamUri DeletedDT Version"
].join(" ");
var tournamentFields = "No Code Name ShortName Gender Type TeamType Season Status OrganizerType OrganizerCode CountryCode City StartDate EndDate WebSite";
function dateShift(date, offset) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw Error("Invalid VIS calendar day");
  return new Date(Date.parse(date) + offset * 864e5).toISOString().slice(0, 10);
}
function matchUrl(number) {
  const fields2 = "No DateTimeLocal DateTimeUtc TeamACalculatedName TeamBCalculatedName StatusText MatchResultText SetsResultsText City Hall";
  return endpoint + encodeURIComponent('<Request Type="GetVolleyMatch" No="' + number + '" Fields="' + fields2 + '"/>');
}
function scheduledTime(m) {
  if (!m.DateTimeUtc) return m.DateLocal || m.DateTimeLocal?.slice(0, 10) || null;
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
    const key = "Team" + side;
    const code = m[key + "Code"] || m[key + "CalculatedCode"] || "";
    const name = m[key + "Name"] || m[key + "CalculatedName"] || "";
    return /^THA$/i.test(code.trim()) || /^Thailand(?:$|\s+U[- ]?\d+\b)/i.test(name.trim());
  });
}
function coveredElsewhere(t) {
  return /^(?:[MW]JPN|[MW]ITA|MCOPIT|MPOL|[MW]KOR)\d{2,4}$/i.test(t.Code) || t.Gender === "0" && /\b(?:PlusLiga|Puchar Polski)\b/i.test(t.Name);
}
function state(status2, eventStatus) {
  if (eventStatus === "5") return "cancelled";
  if (status2 >= 24 && status2 <= 27) return "finished";
  if (status2 >= 5 && status2 <= 23) return "live";
  if (status2 >= 1 && status2 <= 4) return "scheduled";
  return "unknown";
}
function points(value) {
  if (value == null || value === "") return null;
  if (!/^\d+$/.test(value)) throw Error("Invalid VIS score");
  return Number(value);
}
function toRow(m, t, pool, start) {
  const international = isNational(t);
  const status2 = state(Number(m.Status), t.Status);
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
  if (start.length === 10) raw.time_note = "Time or UTC offset not published (venue local date)";
  const row = {
    id: m.No,
    url: matchUrl(m.No),
    start,
    country: m.CountryName || t.CountryCode || "International",
    league: t.Name,
    season: t.Season || null,
    gender: t.Gender === "1" ? "F" : "M",
    round: [pool.RoundName, pool.Name || pool.Code].filter(Boolean).join(" · ") || null,
    venue: m.Hall || null,
    home_logo: null,
    away_logo: null,
    status: status2,
    raw
  };
  for (const [side, code] of [["home", "A"], ["away", "B"]]) {
    const key = "Team" + code;
    row[side] = m[key + "Name"] || m[key + "CalculatedName"] || m[key + "Code"] || m[key + "Text"] || "TBD";
    const played2 = status2 === "finished" || status2 === "live";
    row[side + "_score"] = played2 ? points(m["MatchPoints" + code]) : null;
    for (let n = 1; n <= 5; n++) {
      row[side + "_set" + n] = played2 ? points(m["Points" + key + "Set" + n]) : null;
    }
  }
  return row;
}
var fivb = async (get, first, last) => {
  const filter = '<Filter FirstDate="' + dateShift(first, -1) + '" LastDate="' + dateShift(last, 1) + '"/>';
  const request = '<Request Type="GetVolleyMatchList" Fields="' + matchFields + '">' + filter + '<Relation Name="Tournament" Fields="' + tournamentFields + '"/><Relation Name="Pool" Fields="No Code Name Location RoundCode RoundName"/></Request>';
  const xml = await get(endpoint + encodeURIComponent(request));
  const $ = load3(xml, { xml: true });
  const list = $("VolleyballMatches");
  const records = list.children("VolleyballMatch");
  if (list.length !== 1 || Number(list.attr("NbItems")) !== records.length) {
    throw Error("Invalid or incomplete VIS match list");
  }
  const rows = [];
  for (const el of records.toArray()) {
    const m = el.attribs;
    const t = $(el).children("Tournament").attr();
    if (!t?.Name || !/^\d+$/.test(m.No) || !m.Status) throw Error("Missing VIS match or competition metadata");
    if (m.DeletedDT || t.Type === "6" || !["0", "1"].includes(t.Gender) || coveredElsewhere(t)) continue;
    const stamp3 = scheduledTime(m);
    if (!stamp3) continue;
    const date = stamp3.length === 10 ? stamp3 : new Date(Date.parse(stamp3) + 7 * 36e5).toISOString().slice(0, 10);
    if (date < first || date > last) continue;
    rows.push(toRow(m, t, $(el).children("Pool").attr() || {}, stamp3));
  }
  return rows;
};
var national = { fivb };

// worker/world.ts
var api = "https://webws.365scores.com/web/";
var local = "langId=1&timezoneName=Asia%2FBangkok";
var dayMs = 864e5;
var dayString = (ms) => new Date(ms).toISOString().slice(0, 10).split("-").reverse().join("%2F");
var points2 = (n) => Number.isInteger(n) && n >= 0 ? n : null;
var logo = (team) => team.imageVersion ? "https://imagecache.365scores.com/image/upload/f_png,w_48,h_48,c_limit,q_auto:eco,dpr_2,d_Competitors:default1.png/v" + team.imageVersion + "/Competitors/" + team.id : null;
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
  const status2 = played(g);
  const gender = h.gender ?? a.gender;
  const slug = [h.nameForURL, a.nameForURL, h.id, a.id, c.id].join("-");
  const link3 = "https://www.365scores.com/volleyball/match/" + c.nameForURL + "-" + c.id + "/" + slug + "#id=" + g.id;
  const raw = { competition: c, region, national_team: h.type === 2 || a.type === 2, thai_national: thai(h) || thai(a) };
  for (const [key, value] of Object.entries(g)) {
    if (key === "homeCompetitor" || key === "awayCompetitor") {
      for (const [k, v] of Object.entries(value)) raw[key + "." + k] = v;
    } else raw[key] = value;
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
    status: status2,
    url: c.nameForURL && h.nameForURL && a.nameForURL ? link3 : "https://www.365scores.com/volleyball",
    venue: g.venue?.name || null,
    raw
  };
  if (status2 === "live" || status2 === "finished") {
    row.home_score = points2(h.score);
    row.away_score = points2(a.score);
  }
  return row;
}
async function slice(get, from, to) {
  const body = JSON.parse(await get(api + "games/allscores?" + local + "&sports=8&startDate=" + dayString(from) + "&endDate=" + dayString(to)));
  if (!Array.isArray(body.games)) throw Error("Invalid volleyball feed");
  if (from < to && (body.games.length >= 800 || body.games.some((g) => !g.homeCompetitor?.gender && !g.awayCompetitor?.gender))) {
    const mid = from + Math.floor((to - from) / dayMs / 2) * dayMs;
    return (await slice(get, from, mid)).concat(await slice(get, mid + dayMs, to));
  }
  if (body.games.length >= 800) throw Error("Daily volleyball feed exceeded page limit");
  const comps = new Map((body.competitions || []).map((c) => [c.id, c]));
  const regions = new Map((body.countries || []).map((c) => [c.id, c]));
  const rows = [];
  for (const game of body.games) {
    if (game.sportId !== 8) continue;
    const c = comps.get(game.competitionId);
    if (!c || !game.id || !game.startTime || !game.homeCompetitor?.name || !game.awayCompetitor?.name) throw Error("Invalid volleyball fixture");
    rows.push(match2(game, c, regions.get(c.countryId)));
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
async function allScores(get, first, last, older) {
  const chunks = [];
  for (let ms = Date.parse(first); ms <= Date.parse(last); ms += 3 * dayMs) chunks.push(ms);
  const unique = /* @__PURE__ */ new Map();
  for (let i = 0; i < chunks.length; i += 3) {
    const pages = await Promise.all(chunks.slice(i, i + 3).map((ms) => slice(get, ms, Math.min(Date.parse(last), ms + 2 * dayMs))));
    for (const row of pages.flat()) unique.set(row.id, row);
  }
  const prior = new Map(older.map((m) => [m.id, m]));
  const pending = [];
  for (const m of unique.values()) {
    const saved = prior.get(m.id);
    if (m.status === "finished" && saved?.status === "finished" && saved.raw.stages?.length && saved.home_score === m.home_score && saved.away_score === m.away_score) populate(m, saved.raw);
    else if (["live", "finished"].includes(m.status) && !direct[m.raw.competitionId]) pending.push(m);
  }
  pending.sort((a, b) => Number(b.status === "live") - Number(a.status === "live"));
  for (let i = 0; i < Math.min(pending.length, 15); i += 3) {
    await Promise.all(pending.slice(i, i + 3).map(async (row) => {
      try {
        const detail2 = JSON.parse(await get(api + "game/?gameId=" + row.id + "&" + local)).game;
        if (String(detail2.id) !== row.id) throw Error("Game mismatch");
        populate(row, detail2);
      } catch {
        row.raw.detail_note = "ยังไม่มีข้อมูลคะแนนรายเซตจากต้นทาง";
      }
    }));
  }
  return [...unique.values()];
}
function reconcile(parts) {
  const sources = new Map(parts.map((p) => [p.source.key, p.rows]));
  const official = sources.get("fivb") || [];
  const score = parts.find((p) => p.source.key === "world");
  if (!score) return;
  const norm = (name) => name.toLowerCase().replace(/\s+\(w\)$/, "").replace(/[^a-z0-9]/g, "");
  const teams = (m) => [norm(m.home), norm(m.away)].sort().join("/");
  score.rows = score.rows.filter((m) => {
    const id = m.raw.competitionId;
    const key = direct[id];
    if (key) {
      const covered = (sources.get(key) || []).some((r) => {
        if (id === 8093) return /tauron liga kobiet/i.test(r.league);
        if (key === "it_w") return r.league.includes(id === 5729 ? "A1" : "A2");
        return true;
      });
      if (covered) return false;
    }
    return !official.some((o) => o.gender === m.gender && o.date === m.date && (teams(o) === teams(m) || o.raw.thai_national && m.raw.thai_national && o.time === m.time));
  });
  score.source.count = score.rows.length;
}
var world = { world: allScores };

// worker/thai.ts
import { load as load4 } from "./slim.mjs";
var host2 = "https://vtl.in.th";
var clean3 = (s) => s?.trim().replace(/\s+/g, " ") || null;
var link2 = (path) => path ? new URL(path, host2).href : null;
function scores(row, home, away, sets) {
  if (![home, away].every((n) => Number.isInteger(n) && n >= 0 && n <= 3) || sets.length > 5)
    throw Error("Invalid VTL set wins");
  row.home_score = home;
  row.away_score = away;
  sets.forEach(([a, b], i) => {
    if (![a, b].every((n) => Number.isInteger(n) && n >= 0)) throw Error("Invalid VTL set points");
    row["home_set" + (i + 1)] = a;
    row["away_set" + (i + 1)] = b;
  });
}
async function liveScores(get, base2, row) {
  const url = base2 + "/live.php?no=" + row.raw.match_number;
  row.raw.live_url = url;
  try {
    const data = JSON.parse(await get(url));
    if (!data?.found || !["finished", "live"].includes(data.status) || !Array.isArray(data.sets)) return;
    row.raw.status = data.status;
    if (Date.parse(row.start) > Date.now() && data.status === "live" && !data.sets.length) return;
    scores(row, data.sets_won.home, data.sets_won.away, data.sets);
    row.status = data.status;
  } catch {
    row.raw.live_note = "ดึงคะแนนรายเซตจากกระดานสดไม่ได้";
  }
}
var domestic = async (get, first, last) => {
  let season = "2027";
  if (first >= "2027-07-01") {
    const path = load4(await get(host2 + "/"))('a[data-nav="schedule"]').first().attr("href");
    const selected = path?.match(/^\/vtl(\d{4})\/match-schedule$/)?.[1];
    if (!selected) throw Error("Missing active VTL season");
    season = selected;
  }
  const base2 = host2 + "/vtl" + season;
  const source = base2 + "/match-schedule";
  const $ = load4(await get(source));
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
    if (!no || !detail2?.startsWith("/vtl" + season + "/match-centre/" + no + "-") || !["men", "women"].includes(gender || "")) throw Error("Invalid VTL match on " + date);
    const week = fixture.closest("[data-schedule-week]");
    const phase = fixture.closest("[data-schedule-phase]");
    const clock = clean3(fixture.find(".fx-time").text());
    const hm = clock?.match(/^([01]?\d|2[0-3])[.:]([0-5]\d)$/);
    const broadcasts = fixture.find(".fx-tv img").toArray().map((img) => ({
      name: clean3($(img).attr("alt")) || clean3($(img).attr("title")),
      logo: link2($(img).attr("src")),
      url: link2($(img).closest("a").attr("href"))
    }));
    const row = {
      id: season + "-" + no,
      url: link2(detail2),
      country: "Thailand",
      league: "Volleyball Thailand League",
      season,
      gender: gender === "men" ? "M" : "F",
      round: clean3(week.find(".wk-no").first().text()),
      venue: clean3(week.find(".wk-venue").first().text()),
      start: hm ? date + "T" + hm[1].padStart(2, "0") + ":" + hm[2] + ":00+07:00" : date,
      status: "scheduled",
      raw: {
        calendar_url: source,
        match_number: no,
        broadcasts,
        phase: phase.attr("data-phase") || null,
        stage: clean3(phase.children(".schedule-phase-title").text()),
        round_name: clean3(fixture.find(".fx-round").text())
      }
    };
    if (!hm) row.raw.time_note = clock || "ยังไม่ระบุเวลาแข่งขัน";
    for (const side of ["home", "away"]) {
      const team = fixture.find(".fx-" + side);
      const slug = fixture.attr("data-" + side);
      row[side] = clean3(team.find(".fx-name").text());
      if (!row[side]) throw Error("Missing VTL team for " + no);
      row[side + "_logo"] = link2(team.find("img.fx-crest").attr("src"));
      row.raw[side + "_url"] = slug ? base2 + "/clubs/" + slug : null;
      row[side + "_score"] = null;
      for (let n = 1; n <= 5; n++) row[side + "_set" + n] = null;
    }
    const final = fixture.hasClass("is-played") || fixture.find(".is-final").length > 0;
    const live = fixture.find(".is-live").length > 0;
    const cell = fixture.find(".fx-score").first();
    const wins = cell.text().match(/\d+/g)?.map(Number);
    const pairs = Array.from(
      (cell.attr("title") || "").matchAll(/(\d+)\s*[–—:\-]\s*(\d+)/g),
      (m) => [Number(m[1]), Number(m[2])]
    );
    row.raw.status = final ? "finished" : live ? "live" : "scheduled";
    if (final || live) {
      if (wins?.length !== 2) throw Error("Missing VTL scores for " + no);
      if (final || wins.some(Boolean) || pairs.length || Date.parse(row.start) <= Date.now()) {
        row.status = row.raw.status;
        scores(row, wins[0], wins[1], pairs);
      }
      if (live || !pairs.length) await liveScores(get, base2, row);
    }
    rows.push(row);
  }
  return rows;
};
var thai2 = { th_domestic: domestic };

// worker/flash.ts
import { load as load5 } from "./slim.mjs";
var host3 = "https://m.flashscore.co.uk";
var base = host3 + "/volleyball/";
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
var isoDay = (ms) => new Date(ms).toISOString().slice(0, 10);
function stamp(day2, time) {
  const wall = day2 + "T" + time;
  for (const offset of ["+00:00", "+01:00"]) {
    const value = wall + ":00" + offset;
    if (ukTime(Date.parse(value)) === wall) return value;
  }
  throw Error("Invalid UK fixture time");
}
var extraCountries = /* @__PURE__ */ new Set(["Australia", "Belarus", "England", "India", "Iran", "Philippines", "Ukraine"]);
function included(country, league2) {
  if (extraCountries.has(country)) return true;
  if (country === "France") return /^Ligue B\b/i.test(league2);
  if (country === "Germany") return /^2\. Bundesliga\b/i.test(league2);
  if (country === "Russia") return /^Vysshaya Liga\b/i.test(league2);
  if (country === "Turkey") return /^1\. Ligi\b/i.test(league2);
  return false;
}
function status(text2, classes) {
  if (/cancel|abandon/i.test(text2)) return "cancelled";
  if (/postp|delayed/i.test(text2)) return "postponed";
  if (/\bfin\b/.test(classes)) return "finished";
  if (/\blive\b/.test(classes)) return "live";
  return /\bsched\b/.test(classes) ? "scheduled" : "unknown";
}
function parseDay(body, day2, offset) {
  const $ = load5(body);
  const label = ["Yesterday", "Today", "Tomorrow"][offset + 1] || day2.split("-").reverse().join(".");
  const header = $("#main.volleyball h2").first().text().trim().replace(/\s+/g, " ");
  const list = $("#score-data");
  if (header !== "Volleyball » " + label + " » All Games" || list.length !== 1) {
    throw Error("Missing or incorrect Flashscore calendar on " + day2);
  }
  if (!list.children("a").length && !/no (games|matches|events)/i.test(list.text())) {
    throw Error("Missing Flashscore match rows on " + day2);
  }
  const matches = [];
  let heading = "", country = "", league2 = "";
  for (const el of list.children("h4,a").toArray()) {
    const a = $(el);
    if (a.is("h4")) {
      heading = a.text().trim();
      const parts = heading.match(/^([^:]+):\s*(.+)$/);
      if (!parts) throw Error("Invalid Flashscore league");
      country = parts[1].toLowerCase().replace(/\b[a-z]/g, (ch) => ch.toUpperCase());
      league2 = parts[2].replace(/Vysshaya Liga А/u, "Vysshaya Liga A");
      continue;
    }
    if (!heading) throw Error("Missing Flashscore league");
    if (!included(country, league2)) continue;
    const id = a.attr("href")?.match(/^\/match\/([a-zA-Z0-9]+)\/(?:\?.*)?$/)?.[1];
    const span = a.prev("span");
    const text2 = el.prev?.type === "text" ? el.prev.data.trim() : "";
    const teams = text2.split(" - ");
    const clock = span.text().trim();
    const result = a.text().trim();
    const score = result.match(/^(\d+)\s*[-:]\s*(\d+)/);
    if (!id || !span.length || teams.length !== 2 || teams.some((t) => !t)) {
      throw Error("Invalid Flashscore fixture on " + day2);
    }
    const classes = a.attr("class") || "";
    const women2 = /\bWomen\b|\bFemale\b/i.test(league2) || teams.every((t) => t.endsWith(" W"));
    const row = {
      id,
      country: country === "Turkey" ? "Turkiye" : country,
      league: league2,
      gender: women2 ? "F" : "M",
      season: null,
      venue: null,
      round: league2.split(" - ").slice(1).join(" - ") || null,
      start: /^\d\d:\d\d$/.test(clock) ? stamp(day2, clock) : day2,
      home: teams[0],
      away: teams[1],
      home_logo: null,
      away_logo: null,
      url: host3 + "/match/" + id + "/",
      status: status(clock + " " + result, classes),
      home_score: score ? +score[1] : null,
      away_score: score ? +score[2] : null,
      raw: { league_label: heading, uk_day: day2, schedule_note: clock, result, status: classes }
    };
    for (let set = 1; set <= 5; set++) row["home_set" + set] = row["away_set" + set] = null;
    matches.push(row);
  }
  return matches;
}
async function detail(get, row) {
  const $ = load5(await get(row.url));
  if ($("body").attr("data-match-id") !== row.id) throw Error("Wrong Flashscore match " + row.id);
  const info = $("#main > .detail");
  const when = info.toArray().map((n) => $(n).text().trim()).find((v) => /^\d\d\.\d\d\.\d{4} \d\d:\d\d$/.test(v));
  if (when) {
    const [date, clock] = when.split(" ");
    if (date.split(".").reverse().join("-") !== row.raw.uk_day) throw Error("Wrong Flashscore match day");
    row.start = stamp(row.raw.uk_day, clock);
  }
  const score = info.first().find("b").text().trim().match(/^(\d+)-(\d+)$/);
  if (score) {
    row.home_score = +score[1];
    row.away_score = +score[2];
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
    const groups = await Promise.all(dates.slice(i, i + 3).map(async (offset) => {
      const url = base + (offset === 0 ? "" : "?d=" + offset);
      return parseDay(await get(url), isoDay(origin + offset * dayMs2), offset);
    }));
    for (const row of groups.flat()) map.set(row.id, row);
  }
  if (ukTime(Date.now()).slice(0, 10) !== today) throw Error("Flashscore UK day changed during refresh");
  const prior = new Map(previous.map((row) => [String(row.id), row]));
  const pending = [];
  const inRange2 = (row) => {
    const date = row.start.length > 10 ? isoDay(Date.parse(row.start) + 7 * 36e5) : row.start;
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
  const priority = (row) => row.start.length === 10 ? 2 : Number(row.status === "live");
  pending.sort((a, b) => priority(b) - priority(a));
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
var adapters = { ...asia, ...europe, ...thai2, ...national, ...world, ...flash };
var specs = schema_default.sources.map(({ key, label, url }) => ({ key, label, url }));
var allowed = /* @__PURE__ */ new Set([
  "www.fivb.org",
  "vtl.in.th",
  "webws.365scores.com",
  "m.flashscore.co.uk",
  "www.svleague.jp",
  "user-api.kovo.co.kr",
  "www.plusliga.pl",
  "www.tauronliga.pl",
  "www.legavolley.it",
  "www.legavolleyfemminile.it"
]);
var stamp2 = (ms = Date.now()) => new Date(ms + 7 * 36e5).toISOString().slice(0, 19) + "+07:00";
var now = () => stamp2().slice(0, 10);
var lastDay = (day2, n) => new Date(Date.parse(day2) + n * 864e5).toISOString().slice(0, 10);
var fields = schema_default.columns.filter((k) => !k.startsWith("raw."));
var states2 = /* @__PURE__ */ new Set(["live", "scheduled", "finished", "postponed", "cancelled", "unknown"]);
var headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer" };
var send = (obj, status2 = 200) => Response.json(obj, { headers, status: status2 });
async function requestCalendar(url) {
  const remote = new URL(url);
  if (remote.protocol !== "https:" || !allowed.has(remote.hostname)) throw Error("Unexpected calendar host");
  const response = await fetch(url, { headers: { "User-Agent": "VolleyballDaily/1.0 (public schedule reader)" }, signal: AbortSignal.timeout(12e3) });
  if (!response.ok) {
    await response.body?.cancel();
    throw Error(remote.hostname + " HTTP " + response.status);
  }
  const body = await response.text();
  if (body.length > 1e7) throw Error("Unexpected response size");
  return body;
}
function normalize(row, source, instant) {
  if (!row.id || !row.home || !row.away || !row.league || !row.url || !states2.has(row.status)) throw Error("Incomplete record");
  const hasClock = row.start?.length > 10;
  if (hasClock && !/(Z|[+-]\d\d:\d\d)$/.test(row.start)) throw Error("Missing timezone");
  const local2 = hasClock ? stamp2(Date.parse(row.start)) : row.start;
  if (!/^\d{4}-\d{2}-\d{2}/.test(local2)) throw Error("Invalid match date");
  const normalized = Object.fromEntries(fields.map((k) => [k, row[k] ?? null]));
  return {
    ...normalized,
    ...row,
    source,
    key: source + ":" + row.id,
    id: String(row.id),
    raw: row.raw || {},
    fetched_at: instant,
    stale: false,
    date: local2.slice(0, 10),
    time: hasClock ? local2.slice(11, 16) : null
  };
}
async function download(code, first, end, older) {
  if (!Object.hasOwn(adapters, code)) throw Error("Invalid feed");
  let requests = 0;
  const started = Date.now();
  const queue = [];
  let active = 0;
  async function fetchOne(url) {
    if (++requests > 47 || Date.now() - started > 15e4) throw Error("Feed request budget exhausted");
    if (active >= 5) await new Promise((resolve) => queue.push(resolve));
    active++;
    try {
      return await requestCalendar(url);
    } finally {
      active--;
      queue.shift()?.();
    }
  }
  return adapters[code](fetchOne, first, end, older);
}
async function collect2(previous, days = 30, readSource = download, first = now()) {
  const end = lastDay(first, days);
  const parts = [];
  async function fetchPart(spec) {
    const code = spec.key;
    const archive = previous;
    const older = archive.matches.filter((m) => m.source === code);
    try {
      const rows = await readSource(code, first, end, older);
      const seen = /* @__PURE__ */ new Map(), fetched_at = stamp2();
      for (const row of rows) {
        const m = normalize(row, code, fetched_at);
        if (m.date < first || m.date > end) continue;
        if (seen.has(m.key) && JSON.stringify(seen.get(m.key)) !== JSON.stringify(m)) throw Error("Duplicate match identifier");
        seen.set(m.key, m);
      }
      return { rows: [...seen.values()], source: { ...spec, count: seen.size, error: null, fetched_at } };
    } catch (e) {
      const rows = older.filter((m) => first <= m.date && m.date <= end).map((m) => ({ ...m, stale: true }));
      const old = archive.sources.find((s) => s.key === code);
      return { rows, source: { ...spec, error: String(e.message || e).slice(0, 160), count: rows.length, fetched_at: old?.fetched_at || null } };
    }
  }
  for (let i = 0; i < specs.length; i += 4) {
    parts.push(...await Promise.all(specs.slice(i, i + 4).map(fetchPart)));
  }
  reconcile(parts);
  const matches = parts.flatMap((p) => p.rows).sort((a, b) => [a.date, a.time || "99:99", a.league, a.key].join("|").localeCompare([b.date, b.time || "99:99", b.league, b.key].join("|")));
  const columns = /* @__PURE__ */ new Set([...schema_default.columns, ...previous.columns]);
  for (const m of matches) for (const k of Object.keys(m.raw)) columns.add("raw." + k);
  return { today: first, end, days, updated: stamp2(), timezone: "Asia/Bangkok", sources: parts.map((v) => v.source), columns: [...columns], matches };
}
function subset(data, scope, q) {
  const days = Number(q.get("days") || data.days);
  if (![7, 14, 30].includes(days) || days > data.days) return null;
  if (days !== data.days) {
    const end = lastDay(data.today, days);
    const matches2 = data.matches.filter((m) => m.date <= end);
    data = { ...data, end, days, matches: matches2, sources: data.sources.map((s) => ({ ...s, count: matches2.filter((m) => m.source === s.key).length })) };
  }
  const category = q.get("category") || "all", gender = q.get("gender"), country = q.get("country"), league2 = q.get("league");
  if (!["all", "league_th", "national_th"].includes(category) || gender && !["F", "M"].includes(gender)) return null;
  if (scope === "all" && category === "all" && !gender && !country && !league2) return data;
  const day2 = scope === "today" ? data.today : scope;
  if (scope !== "all" && scope !== "future" && (!/^\d{4}-\d{2}-\d{2}$/.test(day2) || day2 < data.today || day2 > data.end)) return null;
  const matches = data.matches.filter((m) => (scope === "all" || (scope === "future" ? m.date > data.today : m.date === day2)) && (category === "all" || (category === "league_th" ? m.source === "th_domestic" : m.raw.thai_national === true)) && (!country || m.country === country) && (!gender || m.gender === gender) && (!league2 || [m.source, m.country, m.league, m.gender].join("|") === league2));
  const sources = data.sources.map((s) => ({ ...s, count: matches.filter((m) => m.source === s.key).length }));
  return { ...data, scope, sources, matches };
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

// worker/verification.ts
var viewerDigest = "579595b93ee87c1687300e970e9bd299e891b4f5cfc994b6504424510af01e09";
var importDigest = "2b4c3c182c4b374ba49d912b593574961b889eab329d1ff72800aea713ef5e6c";

// worker/ui.ts
var ui = {
  "/": [
    "text/html",
    '<!doctype html>\n<html lang="th">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="theme-color" content="#3521aa">\n<title>VolleyDay • โปรแกรมและผลวอลเลย์บอล</title>\n<link rel="icon" href="/api/volleyday/mark.svg">\n<link rel="preload" as="font" crossorigin href="/api/volleyday/fonts/Thai.ttf">\n<link rel="stylesheet" href="/api/volleyday/style.css">\n<script defer src="/api/volleyday/app.js"><\/script>\n</head>\n<body>\n<header>\n <div class="wrap bar">\n  <a href="/api/volleyday/" class="brand"><img src="/api/volleyday/mark.svg" alt="" width="35" height="35">Volley<span>Day</span></a>\n  <nav>\n    <button class="active" id="schedule"><i data-icon="calendar"></i>ตารางแข่งขัน</button>\n    <button id="stars"><i data-icon="star"></i>รายการโปรด<span id="favnum"></span></button>\n    <button id="sources"><i data-icon="db"></i>แหล่งข้อมูล</button>\n  </nav>\n  <div class="actions">\n    <button class="sync" title="ดึงข้อมูลล่าสุด" aria-label="ดึงข้อมูลล่าสุด" id="refresh"><i data-icon="refresh"></i><span id="last">กำลังโหลด</span></button>\n    <button class="primary" id="export"><i data-icon="download"></i>ดาวน์โหลด<span>ข้อมูล</span></button>\n  </div>\n </div>\n</header>\n<main class="wrap">\n <a class="rally-back" href="/sports.html?sport=volleyball">← กลับไปตาราง Rallybook Sports</a>\n <section id="hero">\n    <div class="heroText">\n      <div class="overline"><i data-icon="calendar"></i><span id="thaiDate"></span></div>\n      <h1>โปรแกรมวอลเลย์บอล</h1>\n      <div id="stats"></div>\n    </div>\n </section>\n <div id="notice" hidden role="alert"></div>\n <div id="collections" aria-label="ขอบเขตการแข่งขัน" hidden>\n  <div id="categories"></div>\n  <select id="country" aria-label="เลือกประเทศหรือภูมิภาค"></select>\n </div>\n <div id="rail" class="panel">\n   <button id="entire" disabled>ทุกวัน</button>\n   <button id="previous" aria-label="วันก่อนหน้า"><i data-icon="left"></i></button>\n   <div id="dates"></div>\n   <button id="next" aria-label="วันถัดไป"><i data-icon="right"></i></button>\n   <button id="choose" title="เลือกวันและช่วงเวลาล่วงหน้า" aria-label="เลือกวันและช่วงเวลาล่วงหน้า"><i data-icon="calendar"></i></button>\n </div>\n <div class="columns">\n   <aside>\n    <section class="panel sidebox">\n      <div class="sidebar-title"><i data-icon="trophy"></i>ลีกและรายการ</div>\n\n      <div class="gender-filter">\n       <b>ประเภททีม</b>\n       <div id="genders"></div>\n      </div>\n      <div id="leagues"></div>\n    </section>\n    <div class="timezone"><i data-icon="clock"></i>เวลาไทย (UTC+7)</div>\n   </aside>\n   <section id="content" aria-label="คู่แข่งขัน">\n     <div class="toolbar">\n      <div id="statuses"></div>\n      <label class="search"><i data-icon="search"></i><input type="search" placeholder="ค้นหาทีม ลีก หรือประเทศ" id="search" aria-label="ค้นหาทีมหรือลีก"></label>\n      <button id="mobFilter" aria-label="กรองรายการ"><i data-icon="sliders"></i></button>\n     </div>\n     <div id="heading"></div>\n     <div id="list" aria-live="polite"><div class="panel empty">กำลังโหลดโปรแกรมการแข่งขัน…</div></div>\n     <div class="footnote">แสดงคู่ที่แหล่งข้อมูลเผยแพร่แล้ว บางลีกอาจยังไม่ครอบคลุมหรือคะแนนล่าช้า · เครื่องหมายขีดหมายถึงยังไม่มีข้อมูล</div>\n   </section>\n </div>\n</main>\n<dialog id="modal">\n <div class="dialogHeader"><h2></h2><button id="close" aria-label="ปิด"><i data-icon="close"></i></button></div>\n <div id="dialogBody"></div>\n</dialog>\n<div id="toast" role="status" hidden></div>\n<noscript>กรุณาเปิด JavaScript เพื่อดูตารางแข่งขัน หรือ <a href="/api/volleyday/export.csv">ดาวน์โหลด CSV</a></noscript>\n</body>\n</html>\n'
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
  $('#dates').innerHTML = days.map((d,i)=>\`<button class="\${active(!entire&&d===day)}" data-day="\${d}" aria-pressed="\${!entire&&d===day}"><small>\${i === 0 ? 'วันนี้' : i===1 ? 'พรุ่งนี้' : fmt(d,{weekday:'long'}).replace(/^วัน/,'')}</small><b>\${dayLabel(d)}</b></button>\`).join('');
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
  day=d; entire=false;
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
  category=k; mode='all'; day=data.today; entire=k!=='all';
  history.replaceState(null,'',k==='all'?'/api/volleyday/':'/api/volleyday/?category='+k);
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
      <span class="when"><b>\${esc(m.time || 'รอเวลา')}</b><small>\${m.stale ? 'ข้อมูลเดิม' : m.status==='live' ? '<span>กำลังแข่ง</span><i>สด</i>' : labels[m.status]}</small></span>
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
    const empty = hasFilters ? 'ไม่พบคู่แข่งขันตามตัวกรอง' : mode==='stars' ? 'กดดาวข้างคู่แข่งขันเพื่อเก็บไว้ดูที่นี่' : data.sources.some(s=>s.error) ? 'ข้อมูลของวันนี้ยังไม่ครบ' : 'ไม่พบคู่แข่งขันในตารางที่เชื่อมต่อสำหรับวันนี้';
    body = \`<div class="panel empty">\${icon(mode==='stars'?'star':'calendar')}<b>\${empty}</b><button class="secondary" id="reset">\${hasFilters?'ล้างตัวกรอง':'ดูตารางวันนี้'}</button></div>\`;
  }
  $('#list').innerHTML = body;
  $('#mobFilter').classList.toggle('selected',!!(gender||league));
}
function render() {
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
$('#schedule').onclick=()=>setCategory('all');
$('#entire').onclick=()=>{entire=true;statusKey='all';render();};
$('#country').onchange=e=>{country=e.target.value;league='';entire=!!country;statusKey='all';render();};
$('#stars').onclick=()=>{mode='stars'; clearFilters(); render();};
$('#search').oninput=e=>{search=e.target.value.toLowerCase().trim(); results();};
$('#mobFilter').onclick=()=>dialog('กรองการแข่งขัน',\`<div class="gender-filter"><b>ประเภททีม</b><div class="genderMobile">\${genderButtons()}</div></div><div class="mobileLeagues">\${leagueButtons(byDate())}</div><button id="apply" class="primary wide">แสดงผล</button>\`);
window.addEventListener('resize',()=>{if(data && mode!=='stars') dateRail();});

function detail(m) {
  const info = [
    ['วันแข่งขัน',fullDay(m.date)], ['เวลาไทย',m.time ? m.time+' น.' : 'รอประกาศเวลา · ใช้วันที่ต้นทาง'],
    ['ประเทศ / ภูมิภาค',countries[m.country]||m.country], ['รายการ',m.league+' · '+sex(m.gender)], ['ฤดูกาล',m.season], ['รอบ',m.round],
    ['สนาม',m.venue], ['ผู้ตัดสิน',m.raw.referees], ['อัปเดตล่าสุด',at(m.fetched_at)+' น.'],
  ];
  const broadcasts = (m.raw.broadcasts || []).map(b=>link(b.url,b.name||'ช่องถ่ายทอดสด'));
  const list = Object.entries({...m,raw:undefined,...Object.fromEntries(Object.entries(m.raw).map(([k,v])=>['raw.'+k,v]))}).filter(([,v])=>v!==undefined);
  dialog('รายละเอียดการแข่งขัน',\`<div class="detail \${m.status}" data-key="\${esc(m.key)}">
    <div class="groupHead">\${flag(m.country)} <b>\${labels[m.status]}\${m.stale?' · ข้อมูลเดิม':''}</b>\${setHeader}</div>
    <div class="scores">\${scoreRow(m,'home')}\${scoreRow(m,'away')}</div>
    </div><dl>\${info.map(([k,v])=>\`<dt>\${k}</dt><dd>\${esc(v || '–')}</dd>\`).join('')}
    <dt>ถ่ายทอดสด</dt><dd>\${broadcasts.join(' · ') || '–'}</dd></dl>
    <p class="hint">\${m.source.startsWith('kr')?'คะแนนรายเซตของ KOVO อาจอัปเดตช้ากว่ายอดเซตที่ชนะ ':''}ขีดแสดงช่องที่ยังไม่มีข้อมูล</p>
    <div class="origin">\${link(m.url,'ดูหน้าการแข่งขันต้นทาง')}</div>
    <details><summary>ดูข้อมูลทุกคอลัมน์ (\${list.length})</summary><dl class="raw">\${list.map(([k,v])=>\`<dt>\${esc(k)}</dt><dd>\${typeof v==='object' && v!==null ? esc(JSON.stringify(v,null,2)) : esc(v)}</dd>\`).join('')}</dl></details>\`);
}
function sourceDialog() {
  dialog('แหล่งข้อมูล',\`<p class="hint">ตารางจากลีก สหพันธ์ และผู้ให้บริการข้อมูลกีฬา \${dayLabel(data.today)} – \${dayLabel(data.end)} ตามเวลาไทย ระหว่างเปิดเว็บไซต์ ระบบตรวจข้อมูลใหม่ทุก 10 นาที</p>
    \${data.sources.map(s=>\`<div class="sourceRow">\${flag(({jp:'Japan',kr:'South Korea',pl:'Poland',it:'Italy',th:'Thailand'})[s.key.slice(0,2)])}<div>\${link(s.url,s.label)}<small>\${s.error?'โหลดไม่สำเร็จ · ':''}\${s.fetched_at ? 'ดึงล่าสุด '+dayLabel(s.fetched_at)+' '+ at(s.fetched_at)+' น.' : 'ยังไม่มีข้อมูล'} </small></div><b>\${s.count} คู่</b></div>\`).join('')}
    <p class="hint">แสดงเฉพาะคู่ที่เผยแพร่โดยแหล่งข้อมูลข้างต้น จึงยังยืนยันไม่ได้ว่าครบทุกลีกทั่วโลก รายการเสริมจาก Flashscore มีถึง 7 วันล่วงหน้าตามเวลาสหราชอาณาจักร คะแนนสดอาจล่าช้า หากยังไม่ประกาศเวลา ใช้วันที่ตามปฏิทินของลีกนั้น</p>\`);
}
$('#sources').onclick=sourceDialog;
$('#choose').onclick=()=>{
  dialog('เลือกวันแข่งขัน',\`<label class="formLabel">วันแข่งขัน<input id="picker" type="date" value="\${day}" min="\${data.today}" max="\${data.end}"></label>
    <button class="primary wide" id="goDate">ดูตารางแข่งขัน</button>
    <hr><b>ช่วงที่แสดงล่วงหน้า</b>
    <p class="hint">รวมวันนี้เพิ่มอีก 1 วัน บันทึกช่วงที่เลือกไว้ในเบราว์เซอร์นี้</p>
    <div class="period">\${[7,14,30].map(n=>\`<button data-span="\${n}" class="secondary \${active(n===data.days)}">\${n} วัน</button>\`).join('')}</div>\`);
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
  const filtered=data.matches.filter(m=>belongs(m,selected)&&(!country||m.country===country)&&(!gender||m.gender===gender)&&(!league||leagueId(m)===league));
  const desc=[scopes[selected],countries[country]||country,gender?sex(gender):'',league?league.split('|')[2]:''].filter(Boolean).join(' · ');
  dialog('ดาวน์โหลดข้อมูล',\`<b>\${esc(desc)} · \${data.columns.length} คอลัมน์</b>
    <p class="hint">รวมทุกสถานะตามประเทศ ลีก และประเภททีมที่เลือก โดยไม่จำกัดคำค้นและรายการโปรด</p>
    <label class="formLabel">ช่วงการแข่งขัน<select id="scope">
      <option value="all">วันนี้และล่วงหน้า \${data.days} วัน (\${filtered.length} คู่)</option>
      <option value="today">วันนี้ (\${filtered.filter(m=>m.date===data.today).length} คู่)</option>
      <option value="future">เฉพาะวันล่วงหน้า (\${filtered.filter(m=>m.date>data.today).length} คู่)</option>
      \${days.slice(1).map(d=>\`<option value="\${d}" \${mode!=='stars'&&!entire&&d===day?'selected':''}>\${fullDay(d)} (\${filtered.filter(m=>m.date===d).length} คู่)</option>\`).join('')}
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
    if(!country&&!gender&&!league&&!search&&statusKey==='all') setCategory('all');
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

async function load() {
  clearTimeout(pollId);
  const id=++requestId;
  let delay=30000;
  try {
    const res=await fetch('/api/volleyday/api/schedule?days='+windowDays+(data?.days===windowDays?'&since='+encodeURIComponent(data.updated):''));
    if(id!==requestId)return;
    if(res.status===503){delay=8000;busy(true);$('#notice').textContent='กำลังเตรียมข้อมูลสำหรับบัญชีนี้';$('#notice').hidden=false;return;}
    if(!res.ok) throw Error();
    const reply=await res.json();
    if(id!==requestId)return;
    const next=reply.unchanged?{...data,busy:reply.busy,server_date:reply.server_date}:reply;
    const changed = data?.updated!==next.updated||data?.days!==next.days;
    if(data && data.today!==next.today) {
      if(day===data.today || day<next.today)day=next.today;
      clearFilters();
    }
    data=next;
    days=Array.from({length:data.days+1},(_,i)=>new Date(Date.parse(data.today)+i*86400000).toISOString().slice(0,10));
    if(!days.includes(day)) day=data.today;
    if(changed) {
      const previousLimit=limit;
      render();
      if(previousLimit>100){limit=previousLimit;results(true);}
      if(document.querySelector("#modal[open] .detail")) {
        const game=data.matches.find(m=>m.key===$(".detail").dataset.key);
        if(game && !$("#modal details").open) detail(game);
      }
    }
    for(const id of ['sources','schedule','stars','choose','export']) $('#'+id).disabled=false;
    const problems=data.sources.filter(s=>s.error);
    const warn = data.server_date!==data.today ? 'กำลังเตรียมตารางวันใหม่ ขณะนี้แสดงวันที่ '+dayLabel(data.today) :
      problems.length ? 'ดึงข้อมูลไม่สำเร็จ '+problems.length+' แหล่ง ข้อมูลอาจไม่ครบหรือเป็นข้อมูลเดิม โปรดตรวจที่แหล่งข้อมูล' : '';
    $('#notice').textContent=warn;
    $('#notice').hidden=!warn;
    busy(data.busy);
    if(wasBusy&&!data.busy) tell(changed ? 'อัปเดตตารางแล้ว' : 'รอตรวจสอบข้อมูลรอบใหม่');
    wasBusy=data.busy;
    if(data.busy) delay=2200;
  } catch {
    busy(false);delay=8000;
    $('#notice').textContent='ติดต่อเซิร์ฟเวอร์ไม่ได้ กำลังลองอีกครั้ง';
    $('#notice').hidden=false;
  } finally {
    if(id===requestId){clearTimeout(pollId);pollId=setTimeout(load,delay);}
  }
}
async function refresh() {
  busy(true);
  try {
    const res=await fetch('/api/volleyday/api/refresh',{method:'POST',headers:{'X-Volley-Request':'update'}});
    if(!res.ok) throw Error();
    const state=(await res.json()).state;
    if(state==='wait') tell('เพิ่งดึงข้อมูล กรุณารอประมาณ 45 วินาที');
    if(state==='busy') tell('กำลังอัปเดตตาราง');
    if(state==='started') wasBusy=true;
    await load();
  } catch {busy(false);tell('ดึงข้อมูลไม่สำเร็จ ลองอีกครั้ง');}
}
$('#refresh').onclick=()=>refresh();
for(const id of ['sources','schedule','stars','choose','export','previous','next','refresh']) $('#'+id).disabled=true;
fetch('/api/volleyday/teams/index.json').then(r=>r.json()).then(index=>{logos=index;}).catch(()=>{}).finally(load);

`
  ]
};

// worker/entry.ts
var prefix = "/api/volleyday";
var routes = /* @__PURE__ */ new Set(["/api/schedule", "/api/refresh", "/export.csv", "/export.json"]);
var main = (env) => env.SCHEDULE.getByName("volleyday");
var csp = "default-src 'self'; img-src 'self' https:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
var sameDigest = async (bytes, hex) => {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const target = Uint8Array.from(hex.match(/../g), (b) => parseInt(b, 16));
  return crypto.subtle.timingSafeEqual(hash, target);
};
async function serveVolleyDay(req, env) {
  const url = new URL(req.url);
  const path = url.pathname.slice(prefix.length);
  const auth = req.headers.get("authorization") || "";
  if (!auth.startsWith("Basic ") || auth.length > 512 || !await sameDigest(new TextEncoder().encode(auth), env.VOLLEYDAY_VIEWER_DIGEST || viewerDigest)) {
    return new Response("VolleyDay · ต้องเข้าสู่ระบบ", {
      status: 401,
      headers: { ...headers, "WWW-Authenticate": 'Basic realm="Rallybook VolleyDay"' }
    });
  }
  if (path === "/api/refresh" || path === "/api/initialize") {
    if (req.method !== "POST" || req.headers.get("X-Volley-Request") !== "update" || req.headers.has("origin") && req.headers.get("origin") !== url.origin)
      return send({ error: "invalid_request" }, 403);
  } else if (!["GET", "HEAD"].includes(req.method)) return send({ error: "invalid_method" }, 405);
  if (Object.hasOwn(ui, path)) {
    const [type, body2] = ui[path];
    return new Response(req.method === "HEAD" ? null : body2, { headers: { ...headers, "Content-Type": type + "; charset=utf-8", "Content-Security-Policy": csp } });
  }
  if (!routes.has(path) && path !== "/api/initialize" && !/^\/(?:fonts|teams)\/[\w.-]+$|^\/(?:[\w-]+\.svg|volleyday-2026-12-26\.xlsx)$/.test(path))
    return send({ error: "not_found" }, 404);
  url.pathname = path;
  const body = path === "/api/initialize" ? req.body : null;
  return main(env).fetch(url.href, { method: req.method, body });
}
async function queueVolleyDay(env) {
  const res = await main(env).fetch("https://internal/cron", { method: "POST" });
  if (!res.ok) throw Error("Could not queue VolleyDay");
  await res.body?.cancel();
}
var LeagueFeed = class {
  async fetch(req) {
    const { code, first, last, older } = await req.json();
    try {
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
var ScheduleStore = class {
  cache;
  running = false;
  sql;
  ctx;
  env;
  constructor(ctx, env) {
    this.ctx = ctx;
    this.env = env;
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS records (name TEXT, part INTEGER, data BLOB, PRIMARY KEY(name,part))");
  }
  exists(name) {
    return this.sql.exec("SELECT 1 FROM records WHERE name=? LIMIT 1", name).toArray().length > 0;
  }
  write(name, bytes) {
    this.sql.exec("DELETE FROM records WHERE name=?", name);
    for (let i = 0; i < bytes.byteLength; i += partSize)
      this.sql.exec("INSERT INTO records VALUES (?,?,?)", name, i / partSize, bytes.slice(i, i + partSize));
  }
  blob(name) {
    const chunks = this.sql.exec("SELECT data FROM records WHERE name=? ORDER BY part", name).toArray();
    return new Blob(chunks.map((row) => row.data));
  }
  snapshot() {
    if (!this.cache) {
      const day2 = this.sql.exec("SELECT max(name) AS key FROM records WHERE name LIKE 'day/%'").one().key;
      if (!day2) return null;
      this.cache = this.blob(day2).arrayBuffer().then(decode);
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
    return send({ state: "installed", count: data.matches.length, columns: data.columns.length, files: Object.keys(pack.assets).length });
  }
  async store(data) {
    const stream = new Response(JSON.stringify(data)).body.pipeThrough(new CompressionStream("gzip"));
    const bytes = await new Response(stream).arrayBuffer();
    this.ctx.storage.transactionSync(() => this.write("day/" + data.today, bytes));
    this.cache = Promise.resolve(data);
  }
  async queueRefresh(force = false) {
    if (this.running || await this.ctx.storage.getAlarm() !== null) return "busy";
    const data = await this.snapshot();
    if (!data) return "not_installed";
    if (!force && data.today === now() && Date.now() - Date.parse(data.updated) < 45e3) return "wait";
    await this.ctx.storage.setAlarm(Date.now() + 150);
    return "started";
  }
  async alarm() {
    if (this.running) return;
    this.running = true;
    try {
      const before = await this.snapshot();
      if (!before) return;
      const data = await collect2(before, 30, async (code, first, last, older) => {
        const res = await this.env.FEEDS.getByName(code).fetch("https://internal/fixtures", {
          method: "POST",
          body: JSON.stringify({ code, first, last, older })
        });
        const rows = await res.json();
        if (!res.ok) throw Error(rows.error);
        return rows;
      });
      if (data.sources.every((s) => s.error) && !data.matches.length && before.matches.length)
        throw Error("All calendars failed");
      await this.store(data);
    } finally {
      this.running = false;
    }
  }
  async fetch(req) {
    const u = new URL(req.url), q = u.searchParams, path = u.pathname;
    if (path === "/api/initialize") return this.initialize(req);
    if (path === "/cron") return send({ state: await this.queueRefresh(true) });
    if (!routes.has(path)) {
      const key = "asset" + path;
      if (!this.exists(key)) return send({ error: "not_found" }, 404);
      return new Response(req.method === "HEAD" ? null : this.blob(key), { headers: {
        ...headers,
        "Content-Type": media[path.split(".").pop()] || "application/octet-stream",
        "Content-Security-Policy": csp
      } });
    }
    if (path === "/api/refresh") return send({ state: await this.queueRefresh() }, 202);
    const data = await this.snapshot();
    if (!data) return send({ error: "not_installed" }, 503);
    const age = Date.now() - Date.parse(data.updated);
    const due = data.today !== now() || age >= (data.sources.some((s) => s.error) ? 12e4 : 6e5);
    let busy = this.running || await this.ctx.storage.getAlarm() !== null;
    if (!busy && due) {
      await this.queueRefresh();
      busy = true;
    }
    if (path === "/api/schedule" && q.get("since") === data.updated)
      return send({ unchanged: true, busy, server_date: now() });
    const scope = q.get("scope") || "all";
    const view = subset(data, scope, q);
    if (!view) return send({ error: "invalid_scope" }, 400);
    if (path === "/api/schedule") return send({ ...view, busy, server_date: now() });
    const isCsv = path === "/export.csv";
    const name = "volleyball-" + view.today + "-" + scope + (isCsv ? ".csv" : ".json");
    return new Response(isCsv ? csv(view) : JSON.stringify(view), { headers: {
      ...headers,
      "Content-Type": isCsv ? "text/csv; charset=utf-8" : "application/json",
      "Content-Disposition": 'attachment; filename="' + name + '"'
    } });
  }
};
export {
  LeagueFeed,
  ScheduleStore,
  queueVolleyDay,
  serveVolleyDay
};
