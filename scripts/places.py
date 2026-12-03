#!/usr/bin/env python3
"""
places.py — work out which country a job location names (used ONLY by the registry sort).

The daily filter (common.location_matches) is not changed. This is a wider place list made for
sorting companies by country: every world country (names + ISO codes), US states, Canadian provinces,
Australian states, Indian states, German states, main cities of the kit's countries and big world cities,
plus each country's location_keywords from countries/<country>.md.

Rules:
- A country name anywhere in a location part wins ("Cambridge, MA, United States" → US).
- A state / province beats a city with the same name ("London, ON" → CA, "Cambridge, MA" → US).
- A code that means two things ("CA" = California or Canada, "DE" = Delaware or Germany) is settled by the
  city next to it ("Toronto, CA" → CA, "Berlin, DE" → DE); with no such city the state meaning wins.
- "Remote - Canada" counts as Canada. Bare "Remote", "Anywhere", "Europe" or empty → no country.

    python3 scripts/places.py --build          # (re)write data/registry/places.json
    python3 scripts/places.py "London, ON"     # → CA
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

PLACES_FILE = C.path("data", "registry", "places.json")

# ── world countries: ISO2 | ISO3 | name ; other names ────────────────────
COUNTRIES = """
AD|AND|Andorra
AE|ARE|United Arab Emirates;U.A.E.;Emirates
AF|AFG|Afghanistan
AG|ATG|Antigua and Barbuda
AI|AIA|Anguilla
AL|ALB|Albania
AM|ARM|Armenia
AO|AGO|Angola
AR|ARG|Argentina
AS|ASM|American Samoa
AT|AUT|Austria;Österreich;Osterreich
AU|AUS|Australia
AW|ABW|Aruba
AZ|AZE|Azerbaijan
BA|BIH|Bosnia and Herzegovina;Bosnia
BB|BRB|Barbados
BD|BGD|Bangladesh
BE|BEL|Belgium;België;Belgique;Belgien
BF|BFA|Burkina Faso
BG|BGR|Bulgaria
BH|BHR|Bahrain
BI|BDI|Burundi
BJ|BEN|Benin
BM|BMU|Bermuda
BN|BRN|Brunei;Brunei Darussalam
BO|BOL|Bolivia
BR|BRA|Brazil;Brasil
BS|BHS|Bahamas
BT|BTN|Bhutan
BW|BWA|Botswana
BY|BLR|Belarus
BZ|BLZ|Belize
CA|CAN|Canada
CD|COD|Democratic Republic of the Congo;DR Congo;DRC
CF|CAF|Central African Republic
CG|COG|Republic of the Congo;Congo
CH|CHE|Switzerland;Schweiz;Suisse;Svizzera
CI|CIV|Côte d'Ivoire;Cote d'Ivoire;Ivory Coast
CL|CHL|Chile
CM|CMR|Cameroon
CN|CHN|China;PRC;Mainland China
CO|COL|Colombia
CR|CRI|Costa Rica
CU|CUB|Cuba
CV|CPV|Cabo Verde;Cape Verde
CW|CUW|Curaçao;Curacao
CY|CYP|Cyprus
CZ|CZE|Czech Republic;Czechia;Česko
DE|DEU|Germany;Deutschland
DJ|DJI|Djibouti
DK|DNK|Denmark;Danmark
DM|DMA|Dominica
DO|DOM|Dominican Republic
DZ|DZA|Algeria
EC|ECU|Ecuador
EE|EST|Estonia;Eesti
EG|EGY|Egypt
ER|ERI|Eritrea
ES|ESP|Spain;España;Espana
ET|ETH|Ethiopia
FI|FIN|Finland;Suomi
FJ|FJI|Fiji
FO|FRO|Faroe Islands
FR|FRA|France
GA|GAB|Gabon
GB|GBR|United Kingdom;UK;U.K.;Great Britain;Britain;England;Scotland;Wales;Northern Ireland
GD|GRD|Grenada
GE|GEO|Republic of Georgia
GH|GHA|Ghana
GI|GIB|Gibraltar
GL|GRL|Greenland
GM|GMB|Gambia
GN|GIN|Guinea
GQ|GNQ|Equatorial Guinea
GR|GRC|Greece;Hellas
GT|GTM|Guatemala
GU|GUM|Guam
GW|GNB|Guinea-Bissau
GY|GUY|Guyana
HK|HKG|Hong Kong;Hong Kong SAR
HN|HND|Honduras
HR|HRV|Croatia;Hrvatska
HT|HTI|Haiti
HU|HUN|Hungary;Magyarország
ID|IDN|Indonesia
IE|IRL|Ireland;Republic of Ireland;Éire
IL|ISR|Israel
IM|IMN|Isle of Man
IN|IND|India;Bharat
IQ|IRQ|Iraq
IR|IRN|Iran
IS|ISL|Iceland
IT|ITA|Italy;Italia
JE|JEY|Jersey
JM|JAM|Jamaica
JO|JOR|Jordan
JP|JPN|Japan
KE|KEN|Kenya
KG|KGZ|Kyrgyzstan
KH|KHM|Cambodia
KN|KNA|Saint Kitts and Nevis
KR|KOR|South Korea;Korea;Republic of Korea
KW|KWT|Kuwait
KY|CYM|Cayman Islands
KZ|KAZ|Kazakhstan
LA|LAO|Laos
LB|LBN|Lebanon
LC|LCA|Saint Lucia
LI|LIE|Liechtenstein
LK|LKA|Sri Lanka
LR|LBR|Liberia
LS|LSO|Lesotho
LT|LTU|Lithuania;Lietuva
LU|LUX|Luxembourg;Luxemburg
LV|LVA|Latvia;Latvija
LY|LBY|Libya
MA|MAR|Morocco
MC|MCO|Monaco
MD|MDA|Moldova
ME|MNE|Montenegro
MG|MDG|Madagascar
MK|MKD|North Macedonia;Macedonia
ML|MLI|Mali
MM|MMR|Myanmar;Burma
MN|MNG|Mongolia
MO|MAC|Macau;Macao
MT|MLT|Malta
MU|MUS|Mauritius
MV|MDV|Maldives
MW|MWI|Malawi
MX|MEX|Mexico;México
MY|MYS|Malaysia
MZ|MOZ|Mozambique
NA|NAM|Namibia
NE|NER|Niger
NG|NGA|Nigeria
NI|NIC|Nicaragua
NL|NLD|Netherlands;The Netherlands;Nederland;Holland
NO|NOR|Norway;Norge
NP|NPL|Nepal
NZ|NZL|New Zealand;Aotearoa
OM|OMN|Oman
PA|PAN|Panama;Panamá
PE|PER|Peru;Perú
PG|PNG|Papua New Guinea
PH|PHL|Philippines
PK|PAK|Pakistan
PL|POL|Poland;Polska
PR|PRI|Puerto Rico
PS|PSE|Palestine
PT|PRT|Portugal
PY|PRY|Paraguay
QA|QAT|Qatar
RO|ROU|Romania;România
RS|SRB|Serbia;Srbija
RU|RUS|Russia;Russian Federation
RW|RWA|Rwanda
SA|SAU|Saudi Arabia;Kingdom of Saudi Arabia
SC|SYC|Seychelles
SD|SDN|Sudan
SE|SWE|Sweden;Sverige
SG|SGP|Singapore
SI|SVN|Slovenia;Slovenija
SK|SVK|Slovakia;Slovensko
SL|SLE|Sierra Leone
SM|SMR|San Marino
SN|SEN|Senegal
SO|SOM|Somalia
SR|SUR|Suriname
SS|SSD|South Sudan
SV|SLV|El Salvador
SY|SYR|Syria
SZ|SWZ|Eswatini;Swaziland
TD|TCD|Chad
TG|TGO|Togo
TH|THA|Thailand
TJ|TJK|Tajikistan
TL|TLS|Timor-Leste;East Timor
TM|TKM|Turkmenistan
TN|TUN|Tunisia
TR|TUR|Turkey;Türkiye;Turkiye
TT|TTO|Trinidad and Tobago
TW|TWN|Taiwan
TZ|TZA|Tanzania
UA|UKR|Ukraine
UG|UGA|Uganda
US|USA|United States;United States of America;U.S.;U.S.A.
UY|URY|Uruguay
UZ|UZB|Uzbekistan
VE|VEN|Venezuela
VG|VGB|British Virgin Islands
VN|VNM|Vietnam;Viet Nam
XK|XKX|Kosovo
YE|YEM|Yemen
ZA|ZAF|South Africa
ZM|ZMB|Zambia
ZW|ZWE|Zimbabwe
"""

# extra short codes people write (exact, case-sensitive, a whole location part)
EXTRA_CODES = {"UK": "GB", "UAE": "AE", "KSA": "SA", "ROK": "KR", "PRC": "CN", "RSA": "ZA", "NZ": "NZ"}

# ── states / provinces: name;other names | code ──────────────────────────
US_STATES = """
Alabama|AL
Alaska|AK
Arizona|AZ
Arkansas|AR
California|CA
Colorado|CO
Connecticut|CT
Delaware|DE
District of Columbia;Washington DC;Washington, D.C.;Washington D.C.|DC
Florida|FL
Georgia|GA
Hawaii|HI
Idaho|ID
Illinois|IL
Indiana|IN
Iowa|IA
Kansas|KS
Kentucky|KY
Louisiana|LA
Maine|ME
Maryland|MD
Massachusetts|MA
Michigan|MI
Minnesota|MN
Mississippi|MS
Missouri|MO
Montana|MT
Nebraska|NE
Nevada|NV
New Hampshire|NH
New Jersey|NJ
New Mexico|NM
New York State|NY
North Carolina|NC
North Dakota|ND
Ohio|OH
Oklahoma|OK
Oregon|OR
Pennsylvania|PA
Rhode Island|RI
South Carolina|SC
South Dakota|SD
Tennessee|TN
Texas|TX
Utah|UT
Vermont|VT
Virginia|VA
Washington State|WA
West Virginia|WV
Wisconsin|WI
Wyoming|WY
"""

CA_PROVINCES = """
Ontario|ON
Quebec;Québec|QC
British Columbia|BC
Alberta|AB
Manitoba|MB
Saskatchewan|SK
Nova Scotia|NS
New Brunswick|NB
Newfoundland and Labrador;Newfoundland|NL
Prince Edward Island|PE
Northwest Territories|NT
Nunavut|NU
Yukon|YT
"""

AU_STATES = """
New South Wales|NSW
Victoria State|VIC
Queensland|QLD
Western Australia|WA
South Australia|SA
Tasmania|TAS
Australian Capital Territory|ACT
Northern Territory|NT
"""

IN_STATES = """
Andhra Pradesh;Arunachal Pradesh;Assam;Bihar;Chhattisgarh;Goa;Gujarat;Haryana;Himachal Pradesh;Jharkhand;
Karnataka;Kerala;Madhya Pradesh;Maharashtra;Manipur;Meghalaya;Mizoram;Nagaland;Odisha;Orissa;Rajasthan;
Sikkim;Tamil Nadu;Telangana;Tripura;Uttar Pradesh;Uttarakhand;West Bengal;Jammu and Kashmir;Ladakh;
Chandigarh;Puducherry;NCR;Delhi NCR;National Capital Region
"""

DE_STATES = """
Baden-Württemberg;Baden-Wurttemberg;Bavaria;Bayern;Brandenburg;Hesse;Hessen;Lower Saxony;Niedersachsen;
Mecklenburg-Vorpommern;North Rhine-Westphalia;Nordrhein-Westfalen;NRW;Rhineland-Palatinate;Rheinland-Pfalz;
Saarland;Saxony;Sachsen;Saxony-Anhalt;Sachsen-Anhalt;Schleswig-Holstein;Thuringia;Thüringen
"""

# ── cities: ISO2: city;city;… (a city in several lists is settled by the first list it appears in,
#    unless a state / code next to it says otherwise) ─────────────────────
CITIES = """
GB: London;Greater London;Manchester;Cambridge;Oxford;Edinburgh;Bristol;Birmingham;Leeds;Glasgow;Belfast;Reading;
    Liverpool;Newcastle;Newcastle upon Tyne;Sheffield;Nottingham;Leicester;Southampton;Brighton;Cardiff;Swansea;
    Aberdeen;Dundee;Coventry;Milton Keynes;Guildford;Slough;Bath;York;Exeter;Plymouth;Norwich;Bournemouth;
    Basingstoke;Watford;Stevenage;Harlow;Crawley;Leatherhead;Chester;Warrington;Bracknell;Farnborough;Swindon;
    Derby;Stoke-on-Trent;Wolverhampton;Sunderland;Middlesbrough;Hull;Ipswich;Peterborough;Luton;Hemel Hempstead;
    Maidenhead;Uxbridge;Canary Wharf;City of London;Bedford;Cheltenham;Gloucester;Worcester;Inverness;Stirling;
    Chelmsford;Colchester;Northampton;Lincoln;Preston;Bolton;Salford;Stockport
US: New York;New York City;NYC;Manhattan;Brooklyn;San Francisco;San Francisco Bay Area;Bay Area;Silicon Valley;
    Seattle;Austin;Boston;Chicago;Los Angeles;Mountain View;Palo Alto;San Jose;Sunnyvale;Atlanta;Denver;Dallas;
    Washington;Houston;Philadelphia;Phoenix;San Diego;Miami;Portland;Minneapolis;Detroit;Pittsburgh;Nashville;
    Charlotte;Raleigh;Durham;Salt Lake City;Las Vegas;Baltimore;Columbus;Cleveland;Cincinnati;Indianapolis;
    Kansas City;St. Louis;Saint Louis;Milwaukee;Orlando;Tampa;Sacramento;Oakland;Berkeley;Menlo Park;
    Redwood City;Santa Clara;Cupertino;San Mateo;South San Francisco;Irvine;Santa Monica;Pasadena;Boulder;
    Arlington;Alexandria;Reston;Herndon;McLean;Bethesda;Rockville;Cambridge MA;Somerville;Waltham;Burlington;
    Princeton;Jersey City;Hoboken;Newark;Stamford;Hartford;New Haven;Providence;Albany;Buffalo;Rochester;
    Ann Arbor;Madison;Omaha;Des Moines;Louisville;Memphis;Birmingham AL;Richmond;Norfolk;Charleston;
    Greenville;Jacksonville;Fort Lauderdale;Boca Raton;San Antonio;Fort Worth;Plano;Irving;Frisco;El Paso;
    Albuquerque;Tucson;Scottsdale;Tempe;Chandler;Boise;Spokane;Tacoma;Bellevue;Redmond;Kirkland;Anchorage;
    Honolulu;Oklahoma City;Tulsa;Little Rock;New Orleans;Baton Rouge;Lehi;Provo;Fremont;Milpitas;Los Gatos;
    Foster City;Emeryville;Long Beach;Burbank;Culver City;Huntsville;Durham NC;Research Triangle;Chapel Hill
CA: Toronto;Vancouver;Montreal;Montréal;Ottawa;Calgary;Waterloo;Edmonton;Winnipeg;Quebec City;Québec City;
    Halifax;Victoria BC;Kitchener;Mississauga;Markham;Hamilton ON;Burnaby;Surrey BC;Richmond BC;Saskatoon;Regina;
    Oakville;Brampton;Vaughan;Laval;Gatineau;Fredericton;St. John's;Guelph;Kelowna
AU: Sydney;Melbourne;Brisbane;Perth;Canberra;Adelaide;Gold Coast;Hobart;Darwin;Newcastle NSW;Geelong;
    Wollongong;Parramatta;North Sydney;Townsville;Cairns;Sunshine Coast
DE: Berlin;Munich;München;Muenchen;Hamburg;Frankfurt;Frankfurt am Main;Cologne;Köln;Koeln;Stuttgart;
    Düsseldorf;Dusseldorf;Duesseldorf;Leipzig;Dresden;Nuremberg;Nürnberg;Nuernberg;Karlsruhe;Bonn;Hannover;
    Hanover;Bremen;Essen;Dortmund;Duisburg;Bochum;Wuppertal;Bielefeld;Mannheim;Heidelberg;Augsburg;Wiesbaden;
    Mainz;Darmstadt;Freiburg;Münster;Muenster;Aachen;Kiel;Lübeck;Rostock;Potsdam;Erlangen;Regensburg;Ingolstadt;
    Ulm;Wolfsburg;Braunschweig;Göttingen;Kassel;Jena;Walldorf;Garching;Unterföhring;Eschborn;Gütersloh;Paderborn
FR: Paris;Lyon;Toulouse;Nice;Grenoble;Lille;Nantes;Marseille;Bordeaux;Strasbourg;Montpellier;Rennes;
    Sophia Antipolis;Nanterre;La Défense;La Defense;Boulogne-Billancourt;Issy-les-Moulineaux;Saclay;Rouen;
    Reims;Le Havre;Saint-Étienne;Toulon;Angers;Dijon;Brest;Clermont-Ferrand;Aix-en-Provence;Massy;Levallois-Perret
IN: Bengaluru;Bangalore;Chennai;Hyderabad;Pune;Mumbai;Gurgaon;Gurugram;Noida;Delhi;New Delhi;Kolkata;Ahmedabad;
    Kochi;Cochin;Jaipur;Chandigarh;Indore;Coimbatore;Trivandrum;Thiruvananthapuram;Nagpur;Bhubaneswar;Vadodara;
    Surat;Lucknow;Mysore;Mysuru;Mangalore;Visakhapatnam;Vizag;Navi Mumbai;Thane;Greater Noida;Faridabad;
    Ghaziabad;Bhopal;Patna;Guwahati;Madurai;Vijayawada;Ranchi;Dehradun;Goa
IE: Dublin;Cork;Galway;Limerick;Waterford;Sligo;Athlone;Kilkenny;Dundalk;Drogheda;Shannon
IT: Milan;Milano;Rome;Roma;Turin;Torino;Bologna;Florence;Firenze;Naples;Napoli;Genoa;Genova;Padua;Padova;
    Verona;Venice;Venezia;Bari;Palermo;Catania;Trieste;Pisa;Brescia;Bergamo;Modena;Parma
JP: Tokyo;Osaka;Kyoto;Fukuoka;Yokohama;Nagoya;Sapporo;Kobe;Kawasaki;Sendai;Shibuya;Minato;Chiyoda;Shinjuku
LU: Luxembourg City;Esch-sur-Alzette;Kirchberg;Belval;Strassen;Bertrange;Leudelange;Munsbach;Capellen
NL: Amsterdam;Rotterdam;Utrecht;Eindhoven;The Hague;Den Haag;Delft;Groningen;Leiden;Haarlem;Nijmegen;
    Tilburg;Breda;Arnhem;Enschede;Maastricht;Amersfoort;Hilversum;Almere;Zwolle;Schiphol;Amstelveen;Hoofddorp;
    Veldhoven;Wageningen;'s-Hertogenbosch;Den Bosch
PL: Warsaw;Warszawa;Krakow;Kraków;Cracow;Wroclaw;Wrocław;Gdansk;Gdańsk;Poznan;Poznań;Lodz;Łódź;Katowice;
    Szczecin;Lublin;Bydgoszcz;Gdynia;Sopot;Bialystok;Białystok;Rzeszow;Rzeszów;Gliwice;Torun;Toruń
PT: Lisbon;Lisboa;Porto;Braga;Coimbra;Aveiro;Faro;Funchal;Setúbal;Guimarães;Oeiras;Matosinhos
SA: Riyadh;Jeddah;Dammam;Khobar;Al Khobar;NEOM;Mecca;Makkah;Medina;Madinah;Dhahran;Jubail;Thuwal;Tabuk
SG: Singapore City;Jurong;One-North;Changi
ES: Madrid;Barcelona;Valencia;Málaga;Malaga;Seville;Sevilla;Bilbao;Zaragoza;Alicante;Palma;Palma de Mallorca;
    Las Palmas;Murcia;Valladolid;Vigo;Gijón;A Coruña;Granada;San Sebastián;Donostia;Santander;Pamplona;
    Tarragona;Girona;Sant Cugat
SE: Stockholm;Gothenburg;Göteborg;Goteborg;Malmö;Malmo;Uppsala;Lund;Linköping;Linkoping;Västerås;Örebro;
    Umeå;Helsingborg;Jönköping;Norrköping;Kista;Solna;Sundbyberg
CH: Zurich;Zürich;Zuerich;Geneva;Genève;Geneve;Genf;Basel;Lausanne;Bern;Berne;Lucerne;Luzern;Zug;Lugano;
    St. Gallen;Winterthur;Baden;Schaffhausen;Neuchâtel;Fribourg;Rotkreuz
AE: Dubai;Abu Dhabi;Sharjah;Ajman;Ras Al Khaimah;Fujairah;Al Ain;Dubai Internet City;DIFC;Masdar City
AT: Vienna;Wien;Graz;Linz;Salzburg;Innsbruck;Klagenfurt
BE: Brussels;Bruxelles;Brussel;Antwerp;Antwerpen;Ghent;Gent;Leuven;Liège;Liege;Mechelen;Bruges;Namur
DK: Copenhagen;København;Aarhus;Odense;Aalborg
NO: Oslo;Bergen;Trondheim;Stavanger
FI: Helsinki;Espoo;Tampere;Oulu;Turku;Vantaa
EE: Tallinn;Tartu
LV: Riga
LT: Vilnius;Kaunas
CZ: Prague;Praha;Brno;Ostrava
SK: Bratislava;Kosice;Košice
HU: Budapest;Debrecen
RO: Bucharest;Bucuresti;Cluj-Napoca;Cluj;Iasi;Iași;Timisoara;Timișoara;Brasov
BG: Sofia;Plovdiv;Varna
GR: Athens;Thessaloniki
HR: Zagreb;Split
RS: Belgrade;Novi Sad
SI: Ljubljana
UA: Kyiv;Kiev;Lviv;Kharkiv;Odesa;Odessa;Dnipro
BY: Minsk
RU: Moscow;Saint Petersburg;St. Petersburg
TR: Istanbul;İstanbul;Ankara;Izmir;İzmir
IL: Tel Aviv;Tel Aviv-Yafo;Jerusalem;Haifa;Herzliya;Ra'anana;Raanana;Petah Tikva;Netanya;Beersheba
CY: Nicosia;Limassol;Larnaca
MT: Valletta;Sliema;St. Julian's
IS: Reykjavik;Reykjavík
EG: Cairo;Alexandria Egypt;Giza
MA: Casablanca;Rabat;Marrakech
TN: Tunis
NG: Lagos;Abuja
KE: Nairobi;Mombasa
GH: Accra
ZA: Cape Town;Johannesburg;Pretoria;Durban;Sandton
RW: Kigali
ET: Addis Ababa
QA: Doha
BH: Manama
KW: Kuwait City
OM: Muscat
JO: Amman
LB: Beirut
PK: Karachi;Lahore;Islamabad;Rawalpindi;Faisalabad
BD: Dhaka;Chittagong
LK: Colombo
NP: Kathmandu
CN: Beijing;Shanghai;Shenzhen;Guangzhou;Hangzhou;Chengdu;Suzhou;Nanjing;Wuhan;Xi'an;Tianjin;Dalian;Xiamen
HK: Kowloon
TW: Taipei;Hsinchu;Taichung;Kaohsiung
KR: Seoul;Busan;Incheon;Pangyo;Seongnam
PH: Manila;Makati;Taguig;Cebu;Quezon City;Pasig
ID: Jakarta;Bandung;Surabaya;Bali;Yogyakarta
MY: Kuala Lumpur;Penang;Johor Bahru;Cyberjaya;Petaling Jaya
TH: Bangkok;Chiang Mai
VN: Ho Chi Minh City;Hanoi;Ha Noi;Da Nang
NZ: Auckland;Wellington;Christchurch
MX: Mexico City;Ciudad de México;CDMX;Guadalajara;Monterrey;Tijuana;Querétaro;Queretaro;Puebla
BR: São Paulo;Sao Paulo;Rio de Janeiro;Belo Horizonte;Curitiba;Porto Alegre;Brasília;Brasilia;Recife;
    Florianópolis;Florianopolis;Campinas;Fortaleza;Salvador
AR: Buenos Aires;Córdoba;Cordoba;Rosario;Mendoza
CL: Santiago;Santiago de Chile
CO: Bogotá;Bogota;Medellín;Medellin;Cali;Barranquilla
PE: Lima
UY: Montevideo
EC: Quito;Guayaquil
CR: San José Costa Rica
GT: Guatemala City
PA: Panama City
DO: Santo Domingo
PR: San Juan
VE: Caracas
GE: Tbilisi
AM: Yerevan
AZ: Baku
KZ: Almaty;Astana
UZ: Tashkent
"""

# a few cities share a name across countries: these extra countries are possible too (first list = default)
SHARED_CITIES = {
    "London": ["GB", "CA"], "Cambridge": ["GB", "US"], "Birmingham": ["GB", "US"], "Reading": ["GB", "US"],
    "Paris": ["FR", "US"], "Perth": ["AU", "GB"], "Richmond": ["US", "CA", "GB"], "Hamilton": ["CA", "NZ", "GB"],
    "Victoria": ["CA", "AU"], "Valencia": ["ES", "VE"], "Santiago": ["CL", "ES"], "Hyderabad": ["IN", "PK"],
    "Newcastle": ["GB", "AU"], "Portland": ["US"], "Burlington": ["US", "CA"], "Waterloo": ["CA", "BE"],
    "Arlington": ["US"], "Alexandria": ["US", "EG"], "Washington": ["US", "GB"], "Kingston": ["CA", "JM", "GB"],
    "Windsor": ["CA", "GB"], "Durham": ["US", "GB"], "Manchester": ["GB", "US"], "Dublin": ["IE", "US"],
    "Athens": ["GR", "US"], "Berlin": ["DE", "US"], "Frankfurt": ["DE"], "Baden": ["CH", "DE", "AT"],
    "San Jose": ["US", "CR"], "Córdoba": ["AR", "ES"], "Cordoba": ["AR", "ES"], "Salvador": ["BR"],
    "Luxembourg": ["LU"], "Singapore": ["SG"], "Lima": ["PE", "US"], "Delhi": ["IN"],
}

# words that say how/where you work, not a place (stripped before a code is matched)
MODE_WORDS = re.compile(
    r"\b(?:remote|fully remote|remote[- ]first|hybrid|on[- ]?site|in[- ]office|office|based|work from home|wfh|"
    r"anywhere|flexible|home[- ]based|country|region|location|locations|area|metro|greater|headquarters|hq|only)\b",
    re.I)
LOWER_FILLER = re.compile(r"\b(?:in|within|across|from|the)\b")  # lowercase only: "IN" is a code
SEGMENT_SPLIT = re.compile(r"\s*(?:;|\||/|•|·|\n|\bor\b|\+)\s*", re.I)
PART_SPLIT = re.compile(r"\s*(?:,|\(|\)|\[|\]|:|\s[-–—]\s|^[-–—]\s|\s[-–—]$|–|—|&|\band\b)\s*", re.I)


def _lines(block):
    return [x.strip() for x in block.strip().splitlines() if x.strip()]


def _semi(s):
    return [x.strip() for x in s.split(";") if x.strip()]


def build(countries_dir=None):
    """Build the place data dict (what data/registry/places.json holds)."""
    countries, codes, names = {}, {}, {}
    for line in _lines(COUNTRIES):
        iso2, iso3, rest = line.split("|", 2)
        allnames = _semi(rest)
        countries[iso2] = {"name": allnames[0], "iso3": iso3}
        for n in allnames:
            names[n] = iso2
        codes.setdefault(iso2, []).append({"country": iso2, "kind": "country"})
        codes.setdefault(iso3, []).append({"country": iso2, "kind": "country"})
    for code, iso in EXTRA_CODES.items():
        codes.setdefault(code, []).append({"country": iso, "kind": "country"})
    states = {}
    for block, iso in ((US_STATES, "US"), (CA_PROVINCES, "CA"), (AU_STATES, "AU")):
        for line in _lines(block):
            nm, code = line.rsplit("|", 1)
            for n in _semi(nm):
                states.setdefault(n, []).append(iso)
            lst = codes.setdefault(code, [])
            lst.insert(sum(1 for e in lst if e["kind"] == "state"), {"country": iso, "kind": "state"})
    for block, iso in ((IN_STATES, "IN"), (DE_STATES, "DE")):
        for n in _semi(block.replace("\n", "")):
            states.setdefault(n, []).append(iso)
    cities = {}
    cur = None
    for raw in CITIES.strip().splitlines():
        m = re.match(r"^([A-Z]{2}):\s*(.*)$", raw.strip())
        if m:
            cur, rest = m.group(1), m.group(2)
        else:
            rest = raw.strip()
        for c in _semi(rest):
            cities.setdefault(c, [])
            if cur not in cities[c]:
                cities[c].append(cur)
    for c, isos in SHARED_CITIES.items():  # SHARED_CITIES order sets the default country
        cities[c] = list(dict.fromkeys(isos + cities.get(c, [])))
    data = {"countries": countries, "names": names, "states": states, "codes": codes, "cities": cities,
            "kit": {}}
    merge_country_keywords(data, countries_dir)
    return data


def _kit_files(countries_dir=None):
    d = countries_dir or C.path("countries")
    if not os.path.isdir(d):
        return []
    return sorted(f[:-3] for f in os.listdir(d) if f.endswith(".md") and not f.startswith("_"))


def _keywords(stem, countries_dir=None):
    p = os.path.join(countries_dir or C.path("countries"), f"{stem}.md")
    try:
        with open(p, encoding="utf-8") as f:
            m = re.search(r"```json\s*(\{.*?\})\s*```", f.read(), re.S)
        return json.loads(m.group(1)).get("location_keywords") or [] if m else []
    except (OSError, ValueError):
        return []


def _norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def merge_country_keywords(data, countries_dir=None):
    """Map each kit country file (countries/<stem>.md) to an ISO code and add its location_keywords."""
    by_norm = {_norm(n): iso for n, iso in data["names"].items()}
    alias = {"uk": "GB", "usa": "US", "uae": "AE", "saudi": "SA"}
    for stem in _kit_files(countries_dir):
        kws = _keywords(stem, countries_dir)
        iso = data["kit"].get(stem) if stem in data["kit"] else None
        iso = iso or alias.get(stem) or by_norm.get(_norm(stem))
        if not iso:
            for k in kws:
                iso = by_norm.get(_norm(k))
                if iso:
                    break
        if not iso:
            continue
        data["kit"][stem] = iso
        for k in kws:
            if k in data["names"] or k in data["states"] or k in data["cities"]:
                continue
            if re.fullmatch(r"[A-Z.]{2,5}", k):
                entry = {"country": iso, "kind": "country"}
                lst = data["codes"].setdefault(k.replace(".", "") if len(k.replace(".", "")) >= 2 else k, [])
                if entry not in lst:
                    lst.append(entry)
            else:
                data["cities"][k] = [iso]
    return data


def save(data, path=PLACES_FILE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write("\n")


_CACHE = {}


def load(path=PLACES_FILE, countries_dir=None):
    """Place data: places.json if present (else built in memory), plus today's countries/ keywords."""
    key = (path, countries_dir)
    if key in _CACHE:
        return _CACHE[key]
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        merge_country_keywords(data, countries_dir)
    else:
        data = build(countries_dir)
    _CACHE[key] = Matcher(data)
    return _CACHE[key]


class Matcher:
    """Turns a job location string into a set of ISO2 country codes."""

    RANK = {"country": 0, "state": 1, "city": 2}

    def __init__(self, data):
        self.data = data
        self.kit = dict(data.get("kit", {}))
        self.iso_to_kit = {}
        for stem, iso in self.kit.items():
            self.iso_to_kit.setdefault(iso, stem)
        self.lookup = {}  # lower text -> (kind, [iso…]); one text can be several kinds: country > state > city
        for kind, table in (("country", {n: [i] for n, i in data["names"].items()}),
                            ("state", data["states"]), ("city", data["cities"])):
            for text, isos in table.items():
                k = text.lower()
                prev = self.lookup.get(k)
                if prev is None or self.RANK[kind] < self.RANK[prev[0]]:
                    self.lookup[k] = (kind, list(isos))
        alts = sorted(self.lookup, key=len, reverse=True)  # longest first: "New South Wales" before "Wales"
        self.rx = re.compile(r"(?<![\w])(" + "|".join(re.escape(a) for a in alts) + r")(?![\w])", re.I)
        self.codes = data["codes"]
        self._memo = {}

    # ── public ──
    def countries(self, location):
        """All ISO2 codes named in a location string ('' / 'Remote' / 'Europe' → empty set)."""
        loc = location or ""
        hit = self._memo.get(loc)
        if hit is None:
            hit = set()
            for seg in SEGMENT_SPLIT.split(loc):
                hit |= self._segment(seg)
            hit = frozenset(hit)
            if len(self._memo) < 200000:
                self._memo[loc] = hit
        return set(hit)

    def kit_country(self, iso):
        """countries/<stem>.md stem for an ISO code, or None if the kit doesn't cover it."""
        return self.iso_to_kit.get(iso)

    # ── inside ──
    def _segment(self, seg):
        seg = (seg or "").strip()
        if not seg:
            return set()
        named, state_sets, cities = set(), [], []
        for m in self.rx.finditer(seg):
            kind, isos = self.lookup[m.group(1).lower()]
            if kind == "country":
                named.add(isos[0])
            elif kind == "state":
                state_sets.append(set(isos))
            else:
                cities.append(isos)
        if named:  # a country name wins
            return named
        codes = []  # (state meanings, country meanings) per code part, e.g. "CA" -> ([US], [CA])
        for part in PART_SPLIT.split(self.rx.sub(",", seg)):
            p = LOWER_FILLER.sub(" ", MODE_WORDS.sub(" ", part or ""))
            p = re.sub(r"\s+", " ", p).strip(" .-–—")
            key = p.replace(".", "") if re.fullmatch(r"(?:[A-Z]\.){2,3}", p) else p
            es = self.codes.get(key)
            if es:
                codes.append(([e["country"] for e in es if e["kind"] == "state"],
                              [e["country"] for e in es if e["kind"] == "country"]))
        city_union = set().union(*map(set, cities)) if cities else set()
        defaults = {c[0] for c in cities}
        out = set()
        for s in state_sets:  # state / province names beat cities
            both = s & city_union
            out |= both or s
        for st, iso in codes:  # a code: the city next to it settles it, else the state meaning wins
            meanings = st + iso
            near = [c for c in meanings if c in defaults] or [c for c in meanings if c in city_union]
            if near:
                out.add(near[0])
            elif st:
                out.add(st[0])
            elif cities:  # a bare country code that clashes with the city ("Munich, BY"): trust the city
                out |= defaults
            else:
                out.add(iso[0])
        if out:
            return out
        if cities:  # cities alone: a country they all share, else each city's default
            common = set.intersection(*map(set, cities))
            return {next(c for c in cities[0] if c in common)} if common else {c[0] for c in cities}
        return set()


def countries_of(location, matcher=None):
    return (matcher or load()).countries(location)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true", help="write data/registry/places.json")
    ap.add_argument("location", nargs="*", help="location strings to classify")
    a = ap.parse_args()
    if a.build:
        data = build()
        save(data)
        print(f"wrote {os.path.relpath(PLACES_FILE, C.ROOT)}: {len(data['countries'])} countries, "
              f"{len(data['states'])} states, {len(data['cities'])} cities, {len(data['codes'])} codes, "
              f"kit: {len(data['kit'])} countries")
    m = load()
    for loc in a.location:
        isos = sorted(m.countries(loc))
        shown = ", ".join(f"{i} ({m.kit_country(i) or 'other'})" for i in isos) or "no country"
        print(f"{loc!r}: {shown}")


if __name__ == "__main__":
    main()
