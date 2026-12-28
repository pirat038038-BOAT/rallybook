"""Reviewed exact labels. No substring, fuzzy or cross-competition matches."""
LEAGUES = {}


def define(country, labels, article, aliases, heading="League table", section=""):
    for label in labels:
        LEAGUES[country, label] = (article, heading, section, aliases)


define("Thailand", ["Thailand. Thai Premier League", "Thailand Premier League"], "Thai_League_1", {
    "Prachuap": "PT Prachuap", "Ratchaburi FC": "Ratchaburi", "Sukhothai FC": "Sukhothai",
    "Pattani FC": "Pattani", "Rasi Salai United": "Rasisalai United", "Lamphun Warrior FC": "Lamphun Warriors",
})
define("Thailand", ["Thailand. 2nd Division", "Thailand Division 2"], "Thai_League_2", {
    "SCG Muangthong United": "Muangthong United", "Nong Bua Pitchaya": "Nongbua Pitchaya",
    "Uttaradit FC": "Uttaradit", "Kasetsart FC": "Kasetsart", "Songkhla FC": "Songkhla",
    "Nakhon Pathom FC": "Nakhon Pathom United",
}, "Standings", "League table")
define("Indonesia", ["Indonesia. Super League", "Indonesia Super League"], "Super_League_(Indonesia)", {
    "Bali United Pusam": "Bali United", "Persebaya 1927": "Persebaya", "Dewa United": "Dewa United Banten",
    "Persijap Jepara": "Persijap", "PSM Makassar": "PSM", "PSS Sleman": "PSS",
    "Persija Jakarta": "Persija", "Garuda Yaksa": "Garudayaksa", "Bhayangkara FC": "Bhayangkara Lampung",
    "Persik Kediri": "Persik", "Persib Bandung": "Persib", "PSIM Yogyakarta": "PSIM",
    "Arema FC": "Arema", "Persita Tangerang": "Persita", "Borneo FC": "Borneo Samarinda", "Borneo": "Borneo Samarinda",
}, "Standings")
define("Tunisia", ["Tunisia. Ligue 1", "Tunisia League 1"], "Tunisian_Ligue_Professionnelle_1", {
    "Esperance de Tunis": "Espérance de Tunis", "Etoile du Sahel": "Étoile du Sahel",
    "Ben Guerdane": "US Ben Guerdane", "Hammam-Lif": "CS Hammam-Lif", "ES Hammam-Sousse": "ES Hammam Sousse",
    "JS Omrane": "JS El Omrane", "Etoile sportive de Metlaoui": "ES Métlaoui",
    "Sakiet Eddaier": "PS Sakiet Eddaïer", "Olympique Beja": "Olympique Béja",
    "Olympique de Beja": "Olympique Béja", "ES Metlaoui": "ES Métlaoui",
    "CS Hammam Lif": "CS Hammam-Lif", "Etoile Sportive Sahel": "Étoile du Sahel",
}, "Competition", "Table")
define("Albania", ["Albania. Division 1"], "Kategoria_e_Parë", {
    "Besa Kavaje": "Besa", "Kukesi": "Kukësi", "KS Kastrioti": "Kastrioti",
    "Beselidhja Lezhe": "Besëlidhja", "KS Sopoti Librazhd": "Sopoti", "KS Pogradeci": "Pogradeci",
    "KS Bylis Ballsh": "Bylis", "Korabi Peshkopi": "Korabi", "KF Iliria Fushe-Kruje": "Iliria",
    "Flamurtari Vlore": "Flamurtari",
})
define("Cambodia", ["Cambodia Premier League", "Cambodia. Metfone C-League"], "Cambodian_Premier_League", {
    "Dangkor Senchey": "ISI Dangkor Senchey", "Life FC Sihanoukville": "Life Sihanoukville",
    "Naga World FC": "Nagaworld", "Angkor Tiger FC": "Angkor Tiger",
    "Visakha FC": "Visakha", "MOI Kompong Dewa FC": "MOI Kompong Dewa",
}, "League table", "Regular season")
define("Egypt", ["Egypt Division 1", "Egypt. Premier League"], "Egyptian_Premier_League", {
    "Petrojet": "Montakhab El Suez Petrojet", "Pyramids FC": "Pyramids", "El Zamalek": "Zamalek", "Al Moqawloon Al Arab": "Al Mokawloon Al Arab",
    "Abu Qair Semad": "Abou Qir", "El Gounah": "El Gouna", "Ghazl El Mahallah": "Ghazl El Mahalla",
    "Al Ahly Cairo": "Al Ahly", "Al Ittihad Al Sakandary": "Al Ittihad", "Al Qanah": "El Qanah",
    "El Mokawloon": "Al Mokawloon Al Arab", "Al Ittihad Alexandria": "Al Ittihad",
    "Tala'ea El-Gaish": "Tala'ea El Gaish", "Modern Sport FC": "Modern Sport", "ZED FC": "ZED",
    "El Masry": "Al Masry",
}, "Regular season")
define("Algeria", ["Algeria Division 1","Algeria. Ligue 1"], "Algerian_Ligue_Professionnelle_1", {})
define("United Arab Emirates", ["UAE Pro League", "UAE. Pro League"], "UAE_Pro_League", {
    "Sharjah SCC": "Sharjah", "Al Nasr SC": "Al Nasr", "Dubai United": "United",
    "Al Ain SCC": "Al Ain", "Ajman SCC": "Ajman", "Ajman Club": "Ajman",
    "United FC": "United", "Al Sharjah": "Sharjah", "Al Nasr Dubai": "Al Nasr",
    "Al Wahda Abu Dhabi": "Al Wahda", "Hatta Dubai": "Hatta", "Shabab Al Ahli Dubai": "Shabab Al Ahli",
    "Al Ittihad Kalba": "Kalba", "Al Jazira SC": "Al Jazira", "Baniyas SC": "Baniyas",
})
define("Iraq", ["Iraq Stars League", "Iraq. Stars League"], "Iraq_Stars_League", {
    "Newroz SC": "Newroz", "Al Karkh": "Al-Karkh", "Al Talaba": "Al-Talaba", "Mosul FC": "Al-Mosul",
    "Al-Karkh SC": "Al-Karkh", "Al Minaa": "Al-Minaa", "Al Shorta SC": "Al-Shorta",
    "Al Naft SC": "Al-Naft", "Al Zawra'a": "Al-Zawraa", "Erbil SC": "Erbil",
    "Al Quwa Al Jawiya": "Al-Quwa Al-Jawiya", "Al Jolan SC": "Al-Jolan",
})
define("Jordan", ["Jordan League"], "Jordanian_Pro_League", {
    "Al Faisaly Amman": "Al-Faisaly", "Al-Arabi Irbid": "Al-Arabi", "Al-Hussein SC": "Al-Hussein",
    "Al Salt": "Al-Salt", "Shabab Al Ordon": "Shabab Al-Ordon",
})
