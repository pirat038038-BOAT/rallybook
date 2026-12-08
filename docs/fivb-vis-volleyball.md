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
