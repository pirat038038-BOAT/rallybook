# Historical match prices

Scores24 public match boards are available at https://scores24.live/. The retained fields are the two decimal sides of a result market, or all three selections in a 1X2 market. These are public aggregate quotes. The timestamp records when Rallybook observed a completed game's board. No bookmaker or time of issue is inferred.

UFC odds are from [Ultimate UFC Dataset](https://www.kaggle.com/datasets/mdabbert/ultimate-ufc-dataset) by mdabbert, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The dataset cites BestFightOdds for pricing. Rallybook selects only completed outcomes with matching fighter names, event date and result, converts US moneylines to decimal prices and aligns the pair with the fixture order. Archive references include the version. No opening or closing time is available.

NHL historical prices are taken from two MIT repositories. The published date of a fixture does not prove when its price was set. Only the source's opening and closing prices are retained, without timestamps. The static files can be reproduced with `python3 scripts/history-odds-source.py --static`.

## NHL archive from [Finn Lancaster](https://github.com/flancast90/sportsbookreview-scraper/tree/1a820e50c6fbd0276cde073c22bfffae78930868)

American moneylines converted to decimal.

Copyright © 2023 Finn Lancaster

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the “Software”), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED “AS IS”, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## [Pinnacle historical odds](https://github.com/minmaxxxer/pinnacle-historical-odds/tree/40a92b99714405aadffaf6738a6a145963b05cd9) from minmaxxxer, NHL 2024–25

MIT License

Copyright (c) 2026 minmaxxxer

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Additional archives

The archived [Football-Data.co.uk](https://www.football-data.co.uk/) 1X2 prices for seasons beginning 2000 to 2018 use one complete bookmaker triplet per match from the original division and season CSV file. Bookmaker codes are IW for Interwetten, LB for Ladbrokes, GB for Gamebookers and SB for Sportingbet. The source names, date and score must match the existing result. Rebuild with `--football-dir` and the season zip archives named by start and end year, such as `0001.zip`.

For cross-provider matches we require both participants, final result, score and kickoff time. Two host-date archives, the English Rugby League Championship and men's Vitality Blast, use their exact local date, provider, competition, complete score and both names instead of a kickoff. Prices are reversed when the stored batting order is opposite the order of the quote.
