// Decimal prices. Supply one sample per match with the score already aligned
// to the requested period, unit and A/B order.
(() => {
  'use strict';
  const labels = {
    '1x2': ['A', 'X', 'B'], ml: ['A', 'B'], dc: ['1X', '12', 'X2'],
    ah: ['A', 'B'], ou: ['Over', 'Under']
  };
  const marketKnown = m => typeof m === 'string' && Object.hasOwn(labels, m);
  const hasLine = m => m === 'ah' || m === 'ou';
  const validLine = (market, line) => hasLine(market)
    ? Number.isFinite(line) && Number.isSafeInteger(line * 4) && (market !== 'ou' || line >= 0)
    : line == null;
  const validScore = score => Array.isArray(score) && score.length === 2 &&
    Number.isSafeInteger(score[0]) && score[0] >= 0 &&
    Number.isSafeInteger(score[1]) && score[1] >= 0 &&
    Number.isSafeInteger((score[0] + score[1]) * 4);

  // The handicap always belongs to A. A quarter-line splits the stake between
  // adjacent half-lines. At a quarter from zero one half pushes. Farther away
  // both halves settle on the same side.
  function grade(market, index, score, line = null) {
    if (!marketKnown(market) || !Number.isInteger(index) || index < 0 ||
        index >= labels[market].length || !validScore(score) || !validLine(market, line)) return null;
    const [a, b] = score;
    const winner = a > b ? 0 : a === b ? 1 : 2;
    if (market === '1x2') return winner === index ? 'W' : 'L';
    if (market === 'dc') return winner === 2 - index ? 'L' : 'W';
    if (market === 'ml') return a === b ? null : (index * 2 === winner ? 'W' : 'L');
    const quarters = market === 'ah' ? (a - b) * 4 + line * 4 : (a + b) * 4 - line * 4;
    const delta = index ? -quarters : quarters;
    if (delta === 0) return 'P';
    if (delta === 1 || delta === -1) return delta > 0 ? 'HW' : 'HL';
    return delta > 0 ? 'W' : 'L';
  }

  const phases = {open: 0, snapshot: 1, close: 2};
  const phaseKnown = v => typeof v === 'string' && Object.hasOwn(phases, v);
  const validUnit = v => v == null || ['GAMES', 'POINTS', 'SETS'].includes(v);
  const named = v => typeof v === 'string' && v.length > 0 && v === v.trim();
  const price = v => Number.isFinite(v) && v > 1 && v < 100000;
  function instant(at) {
    if (typeof at !== 'string' ||
        !/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-]\d\d:[0-5]\d)$/i.test(at)) return NaN;
    const timestamp = Date.parse(at);
    // Date.parse normalizes some impossible dates, e.g. February 30.
    if (!Number.isFinite(timestamp) || new Date(at.slice(0, 10)).toISOString().slice(0, 10) !== at.slice(0, 10)) return NaN;
    return timestamp;
  }
  function validQuote(q, at) {
    if (!q || !marketKnown(q.market) || !named(q.period) || !named(q.book) ||
        !validUnit(q.unit) || !validLine(q.market, q.line) || !phaseKnown(q.phase) ||
        !Number.isFinite(at) || !Array.isArray(q.prices) || q.prices.length !== labels[q.market].length) return false;
    for (const p of q.prices) if (p !== null && !price(p)) return false;
    return q.prices.some(price);
  }
  function scope(options, theory) {
    if (!marketKnown(options?.market)) return null;
    const {market, period = 'ft', unit = null, line = null} = options;
    if (!named(period) || !validUnit(unit) || ((theory || line !== null) && !validLine(market, line))) return null;
    if (theory) return {market, period, unit, line};
    const {book = '', phase = 'latest', minPrice = null, maxPrice = null} = options;
    if ((book !== '' && !named(book)) || (phase !== 'latest' && !phaseKnown(phase)) ||
        ![minPrice, maxPrice].every(v => v === null || (Number.isFinite(v) && v >= 1)) ||
        (minPrice !== null && maxPrice !== null && minPrice > maxPrice)) return null;
    return {market, period, unit, line, book, phase, minPrice, maxPrice};
  }
  // Equal time and phase with inconsistent prices is ambiguous. Do not fall
  // back to a stale observation, nor combine prices from different snapshots.
  function choose(prev, q, at, first) {
    const order = prev && (at - prev.at || phases[q.phase] - phases[prev.quote.phase]);
    if (!prev || (first ? order < 0 : order > 0)) return {quote:q, at, conflict:false};
    if (!order && q.prices.some((p,i) => p !== prev.quote.prices[i])) prev.conflict = true;
    return prev;
  }
  function selected(quotes, o) {
    if (!Array.isArray(quotes)) return [];
    const groups = new Map();
    for (const q of quotes) {
      if (q?.market !== o.market || q.period !== o.period || (q.unit ?? null) !== o.unit ||
          (o.book && q.book !== o.book) || (o.line !== null && q.line !== o.line)) continue;
      const at = instant(q.at);
      if (!validQuote(q, at)) continue;
      const key = JSON.stringify([q.book, q.line]);
      if (!groups.has(key)) groups.set(key, {});
      const g = groups.get(key);
      if (q.phase === 'open') g.open = choose(g.open, q, at, true);
      if (o.phase === 'latest' || q.phase === o.phase)
        g.current = choose(g.current, q, at, o.phase === 'open');
    }
    const result = [];
    for (const {current, open} of groups.values()) {
      if (!current || current.conflict) continue;
      const q = current.quote;
      // Apply bounds after deduplication, keeping unfiltered prices for margins.
      const filtered = q.prices.map(p => price(p) &&
        (o.minPrice === null || p >= o.minPrice) && (o.maxPrice === null || p <= o.maxPrice) ? p : null);
      if (!filtered.some(price)) continue;
      const opening = open && !open.conflict && open.at < current.at ? open.quote.prices : null;
      result.push({quote:q, filtered, opening});
    }
    return result;
  }
  function pick(quotes, options) {
    const o = scope(options);
    if (!o) return [];
    return selected(quotes, o).map(({quote:q, filtered}) => ({
      book:q.book, period:q.period, market:q.market, unit:q.unit ?? null,
      prices:filtered, at:q.at, phase:q.phase, line:q.line ?? null
    }));
  }

  // Double chance outcomes overlap: exactly two of the three win, so their fair
  // shares sum to 200%. On refund markets the shares refer to settled stake.
  function implied(quote) {
    if (!quote.prices.every(price)) return null;
    const sum = quote.prices.reduce((s, p) => s + 1/p, 0);
    const factor = sum / (quote.market === 'dc' ? 2 : 1);
    const shares = quote.prices.map(p => 100 / (p * factor));
    if (shares.some(p => p > 100 + 1e-10)) return null;
    return {shares, margin:100 * (factor - 1)};
  }
  function selection(label, index) {
    return {index, label, n:0, priced:0, avgPrice:null, minPrice:null, maxPrice:null,
      impliedN:0, impliedPct:null, marginPct:null, moveN:0, avgMove:null,
      W:0, HW:0, P:0, HL:0, L:0, profit:null, roiPct:null};
  }
  const mean = (previous, value, n) => previous === null ? value : previous + (value - previous)/n;
  function recordPrice(row, p, fair, opening) {
    row.avgPrice = mean(row.avgPrice, p, ++row.priced);
    row.minPrice = Math.min(row.minPrice ?? p, p);
    row.maxPrice = Math.max(row.maxPrice ?? p, p);
    if (fair) {
      row.impliedPct = mean(row.impliedPct, fair.shares[row.index], ++row.impliedN);
      row.marginPct = mean(row.marginPct, fair.margin, row.impliedN);
    }
    const first = opening?.[row.index];
    if (price(first)) row.avgMove = mean(row.avgMove, p - first, ++row.moveN);
  }
  function settle(row, result, p) {
    if (!result) return false;
    row.n++;
    row[result]++;
    if (p !== null) {
      const net = result === 'W' ? p - 1 : result === 'HW' ? (p - 1) / 2 :
                  result === 'P' ? 0 : result === 'HL' ? -0.5 : -1;
      row.profit = (row.profit ?? 0) + net;
      row.roiPct = 100 * row.profit / row.n;
    }
    return true;
  }
  function analyze(samples, options, theory) {
    const o = scope(options, theory);
    const result = {
      mode:theory ? 'theoretical' : 'historical', total:Array.isArray(samples) ? samples.length : 0,
      matches:0, quotes:0, settledMatches:0, selections:[],
      error:!Array.isArray(samples) ? 'INVALID_SAMPLES' : !o ? 'INVALID_OPTIONS' : null
    };
    if (result.error) return result;
    const rows = result.selections = labels[o.market].map(selection);
    for (const sample of samples) {
      let settled = false;
      if (theory) {
        if (!validScore(sample?.score)) continue;
        for (const row of rows) {
          if (settle(row, grade(o.market, row.index, sample.score, o.line), null)) settled = true;
        }
      } else {
        const observations = selected(sample?.quotes, o);
        if (!observations.length) continue;
        result.quotes += observations.length;
        for (const {quote, filtered, opening} of observations) {
          const fair = implied(quote);
          for (const row of rows) {
            const p = filtered[row.index];
            if (p === null) continue;
            recordPrice(row, p, fair, opening);
            if (settle(row, grade(o.market, row.index, sample.score, quote.line), p)) settled = true;
          }
        }
      }
      result.matches++;
      if (settled) result.settledMatches++;
    }
    return result;
  }
  const api = Object.freeze({
    grade, validQuote:q => validQuote(q, instant(q?.at)), pick,
    summarize:(samples, options) => analyze(samples, options, false),
    theoretical:(samples, options) => analyze(samples, options, true)
  });
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof window !== 'undefined') window.ResearchMarkets = api;
})();
