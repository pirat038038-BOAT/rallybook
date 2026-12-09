# FIVB VIS — public volleyball source onboarding

Official documentation:
- https://www.fivb.org/VisSDK/VisWebService/Requests.html
- https://www.fivb.org/VisSDK/VisWebService/Application%20identifier.html
- https://www.fivb.org/VisSDK/VisWebService/GetVolleyMatchList.html
- https://www.fivb.org/VisSDK/VisWebService/VolleyMatch.html

Public reads do not require a user login, but the documentation requires a
registered application identifier. Contact FIVB through the application
identifier documentation to obtain the identifier for Rallybook.
Set GitHub Actions repository secret FIVB_VIS_APP_ID to the actual issued ID.
Never use a fake key, print the identifier, or store it in a committed file.

After merging, run Actions > FIVB VIS public volleyball capability >
Run workflow on main. One documented POST request checks the match-list
schema and reports aggregate field availability for the Bangkok date.
Missing identifier skips network access. A denied response does not retry.
Public fields can vary; zero matches is not evidence of worldwide coverage.
The offline PR test uses synthetic XML only.

No automatic schedule or public data import is enabled yet. Validate actual
response, available fields, coverage and applicable reuse conditions before
joining FIVB fixtures to the existing daily feed. Never equate match points
with league standings points, pool round IDs with round names, or tournament
registration IDs with persistent team IDs. No odds endpoint is assumed.


## Structural availability checks

The match probe also requests documented Tournament (Gender, Season), TeamA/B
(NoTournament), and Pool (RoundName, RoundCode) relations. Aggregate
validatedFieldCounts distinguish merely nonempty XML fields from consistent
relation IDs and complete regulation set sequences. The probe accepts only
explicit men's or women's tournament classifications for this count.
Finished results require an explicit supported format, consistent set totals,
and valid regulation set points before complete set scores are counted.

References:
- https://www.fivb.org/VisSDK/VisWebService/VolleyTournament.html
- https://www.fivb.org/VisSDK/VisWebService/VolleyTeam.html
- https://www.fivb.org/VisSDK/VisWebService/VolleyPool.html
- https://www.fivb.org/VisSDK/VisWebService/EventGender.html
- https://www.fivb.org/VisSDK/VisWebService/VolleyMatchStatus.html
- https://www.fivb.org/VisSDK/VisWebService/VolleyMatchFormat.html

Counts are structural checks only, not verified public data rights or evidence
of actual provider coverage. No extra request or data publication is enabled.

### Result type and deleted records

The official ResultType enumeration distinguishes normal completion (0) from forfeits (1–3). Require explicit normal completion before counting final set totals or regulation set scores. Deleted matches are excluded from the confirmed-day count. The official match guide specifies that unplayed sets have no value, so a zero in an unplayed set is not accepted as complete evidence. Real zero points in played sets remain valid. See https://www.fivb.org/VisSDK/VisWebService/VolleyMatchResultType.html and https://www.fivb.org/VisSDK/VisWebService/VolleyMatch.html .
