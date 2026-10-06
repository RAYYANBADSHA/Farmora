"""
Cities a listing can be filed under, grouped by province — the structured
half of a listing's location (the free-text `location` field keeps the
area/village detail). A fixed list is what makes "show me goats in
Multan" an exact filter instead of a guess at how a seller spelled it.

Covers the major cities and the main livestock-trading districts. "OTHER"
keeps a seller from an unlisted town from being blocked; their free-text
location still says where they are.
"""

CITIES_BY_PROVINCE = {
    "Punjab": [
        "Lahore", "Faisalabad", "Rawalpindi", "Multan", "Gujranwala", "Sialkot", "Bahawalpur",
        "Sargodha", "Sahiwal", "Okara", "Sheikhupura", "Jhang", "Rahim Yar Khan", "Kasur",
        "Dera Ghazi Khan", "Muzaffargarh", "Vehari", "Pakpattan", "Khanewal", "Gujrat", "Chiniot",
        "Bahawalnagar", "Layyah", "Bhakkar", "Mianwali", "Attock", "Jhelum", "Toba Tek Singh",
    ],
    "Sindh": [
        "Karachi", "Hyderabad", "Sukkur", "Larkana", "Nawabshah", "Mirpur Khas", "Jacobabad",
        "Thatta", "Badin", "Tharparkar",
    ],
    "Khyber Pakhtunkhwa": [
        "Peshawar", "Mardan", "Abbottabad", "Swat", "Kohat", "Dera Ismail Khan", "Bannu", "Mansehra",
    ],
    "Balochistan": ["Quetta", "Turbat", "Khuzdar", "Sibi", "Loralai"],
    "Islamabad Capital Territory": ["Islamabad"],
    "Gilgit-Baltistan": ["Gilgit", "Skardu"],
    "Azad Kashmir": ["Muzaffarabad", "Mirpur"],
}

OTHER = "Other"

CITY_CHOICES = [(city, city) for cities in CITIES_BY_PROVINCE.values() for city in cities] + [(OTHER, OTHER)]

PROVINCE_FOR_CITY = {city: province for province, cities in CITIES_BY_PROVINCE.items() for city in cities}
