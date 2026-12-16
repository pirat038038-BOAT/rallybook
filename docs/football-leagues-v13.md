# Football League Center V13

New read-only entry: dist/football-leagues.html. Uses existing footballLeagueDirectory and retained history/tables via RallybookHubCore. Country/category/league navigation, search, season and snapshot filters, overview, standings, results, upcoming fixtures, calendar grouped by Thai date, teams and coverage. Existing Football V11/V12 pages remain available.

Season filters use explicit single ESPN league-season keys; records without evidence remain visible in all-period view. Future fixtures require scheduled status, a timezone-qualified future kickoff and no explicit conflict or unconfirmed kickoff. Standings are provider snapshots, not reconstructed. No new API calls to external providers. No claim of full worldwide coverage.

Run: node scripts/check-football-leagues-v13.cjs. Follow-up: timeline chart, favorite leagues, team/player deep links, official bracket data, independent browser smoke test and coverage audit.
