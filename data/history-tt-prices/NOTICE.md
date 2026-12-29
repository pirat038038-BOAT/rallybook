# Scores24 table tennis archive

The [Scores24 public table tennis boards](https://scores24.live/en/table-tennis) provide historical aggregate winner odds. Each archived pair retains its match slug, native ID, UTC start, players, final score, Rallybook match ID, decimal prices in source order, and time the board was checked. The observation time cannot establish when a bookmaker issued, opened or closed the market.

To extend the historical queue, supply a previously verified Rallybook release with both its match packets and native ID references.

```sh
python3 scripts/history-tt-prices.py --seed center/data/tour --refs center/data/refs/TT.json.gz
python3 scripts/history-tt-prices.py --refresh
```

The weekly check retries one batch of unpriced archived matches. The rolling feed remains with `history-odds-source.py`. Neither job replaces prices already present in a history row.
