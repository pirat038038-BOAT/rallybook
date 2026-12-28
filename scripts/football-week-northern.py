"""Exact MoviOdds competitions, English Wikipedia season articles and club labels."""

# (country, displayed competition) -> (article suffix, h2, h3, club aliases).
# Each alias is local to its division. In particular, Porto B is a reserve side
# and the table's AFS links to AVS Futebol SAD.
LEAGUES = {
    ("Scotland", "Scotland League One"): (
        "Scottish_League_One", "League table", "",
        {"Hamilton": "Hamilton Academical", "Queen of South": "Queen of the South"},
    ),
    ("Scotland", "Scotland League Two"): (
        "Scottish_League_Two", "League table", "",
        {"Spartans FC": "The Spartans", "Stirling": "Stirling Albion"},
    ),
    ("Scotland", "Scotland. Highland League"): (
        "Highland_Football_League", "League table", "", {},
    ),
    ("Scotland", "Scotland Highland League"): (
        "Highland_Football_League", "League table", "",
        {"Brora Rangers FC": "Brora Rangers"},
    ),
    ("Northern Ireland", "Northern Ireland Premier"): (
        "NIFL_Premiership", "Regular season", "League table",
        {"Ballymena Utd": "Ballymena United"},
    ),
    ("Northern Ireland", "Northern Ireland Championship"): (
        "NIFL_Championship", "Regular season", "League table",
        {
            "Ballinamallard Utd": "Ballinamallard United",
            "HW Welders": "Harland & Wolff Welders",
            "Newington FC": "Newington",
            "Queens University": "Queen's University",
        },
    ),
    ("Portugal", "Portugal Segunda Liga"): (
        "Liga_Portugal_2", "Standings", "League table",
        {
            "AVS": "AFS",
            "Academica": "Académica",
            "FC Porto B": "Porto B",
            "Felgueiras 1932": "Felgueiras",
            "SC Farense": "Farense",
            "Sporting B": "Sporting CP B",
            "Lusitania Lourosa": "Lusitânia Lourosa",
            "UD Leiria": "União de Leiria",
        },
    ),
    ("Belgium", "Belgium First Division A"): (
        "Belgian_Pro_League", "League table", "", {},
    ),
}
