"""Domestic airport directory. Codes are airport identifiers, not metro codes."""

# IATA -> (city, state or union territory, additional search terms)
AIRPORTS = {
    "DEL": ("New Delhi", "Delhi", "Indira Gandhi IGI NCR Gurgaon Gurugram Noida"),
    "BOM": ("Mumbai", "Maharashtra", "Bombay Chhatrapati Shivaji Maharaj"),
    "BLR": ("Bengaluru", "Karnataka", "Bangalore Kempegowda"),
    "CCU": ("Kolkata", "West Bengal", "Calcutta Dum Dum Netaji Subhas Chandra Bose"),
    "HYD": ("Hyderabad", "Telangana", "Rajiv Gandhi Shamshabad"),
    "MAA": ("Chennai", "Tamil Nadu", "Madras"),
    "GOI": ("Goa · Dabolim", "Goa", "South Goa Panaji"),
    "GOX": ("Goa · Mopa", "Goa", "North Goa Manohar"),
    "COK": ("Kochi", "Kerala", "Cochin Ernakulam Alappuzha Alleppey"),
    "JAI": ("Jaipur", "Rajasthan", "Sanganer"),
    "PNQ": ("Pune", "Maharashtra", "Poona"),
    "AMD": ("Ahmedabad", "Gujarat", "Gandhinagar Sardar Vallabhbhai Patel"),
    "SXR": ("Srinagar", "Jammu and Kashmir", "Kashmir"),
    "IXJ": ("Jammu", "Jammu and Kashmir", "Katra"),
    "IXL": ("Leh", "Ladakh", ""),
    "IXC": ("Chandigarh", "Chandigarh", "Mohali Punjab Haryana"),
    "ATQ": ("Amritsar", "Punjab", ""),
    "DHM": ("Dharamshala", "Himachal Pradesh", "Kangra Gaggal"),
    "DED": ("Dehradun", "Uttarakhand", "Jolly Grant Rishikesh Haridwar"),
    "PGH": ("Pantnagar", "Uttarakhand", ""),
    "LKO": ("Lucknow", "Uttar Pradesh", ""),
    "VNS": ("Varanasi", "Uttar Pradesh", "Kashi Banaras"),
    "IXD": ("Prayagraj", "Uttar Pradesh", "Allahabad"),
    "AYJ": ("Ayodhya", "Uttar Pradesh", ""),
    "GOP": ("Gorakhpur", "Uttar Pradesh", ""),
    "AGR": ("Agra", "Uttar Pradesh", ""),
    "KNU": ("Kanpur", "Uttar Pradesh", ""),
    "BEK": ("Bareilly", "Uttar Pradesh", ""),
    "PAT": ("Patna", "Bihar", ""),
    "GAY": ("Gaya", "Bihar", "Bodh Gaya"),
    "DBR": ("Darbhanga", "Bihar", ""),
    "IXR": ("Ranchi", "Jharkhand", ""),
    "DGH": ("Deoghar", "Jharkhand", ""),
    "IXB": ("Bagdogra", "West Bengal", "Siliguri Darjeeling Gangtok Sikkim"),
    "RDP": ("Durgapur", "West Bengal", "Andal Asansol"),
    "BBI": ("Bhubaneswar", "Odisha", "Biju Patnaik Puri"),
    "JRG": ("Jharsuguda", "Odisha", ""),
    "GAU": ("Guwahati", "Assam", ""),
    "DIB": ("Dibrugarh", "Assam", ""),
    "IXS": ("Silchar", "Assam", ""),
    "JRH": ("Jorhat", "Assam", ""),
    "IXA": ("Agartala", "Tripura", ""),
    "IMF": ("Imphal", "Manipur", ""),
    "AJL": ("Aizawl", "Mizoram", ""),
    "DMU": ("Dimapur", "Nagaland", ""),
    "SHL": ("Shillong", "Meghalaya", ""),
    "HGI": ("Itanagar", "Arunachal Pradesh", "Donyi Polo"),
    "RPR": ("Raipur", "Chhattisgarh", ""),
    "JGB": ("Jagdalpur", "Chhattisgarh", ""),
    "IDR": ("Indore", "Madhya Pradesh", ""),
    "BHO": ("Bhopal", "Madhya Pradesh", ""),
    "JLR": ("Jabalpur", "Madhya Pradesh", ""),
    "GWL": ("Gwalior", "Madhya Pradesh", ""),
    "HJR": ("Khajuraho", "Madhya Pradesh", ""),
    "JDH": ("Jodhpur", "Rajasthan", ""),
    "UDR": ("Udaipur", "Rajasthan", ""),
    "JSA": ("Jaisalmer", "Rajasthan", ""),
    "STV": ("Surat", "Gujarat", ""),
    "BDQ": ("Vadodara", "Gujarat", "Baroda"),
    "HSR": ("Rajkot", "Gujarat", "Hirasar"),
    "DIU": ("Diu", "Dadra and Nagar Haveli and Daman and Diu", ""),
    "NAG": ("Nagpur", "Maharashtra", ""),
    "IXU": ("Aurangabad", "Maharashtra", "Chhatrapati Sambhajinagar"),
    "ISK": ("Nashik", "Maharashtra", ""),
    "SAG": ("Shirdi", "Maharashtra", ""),
    "KLH": ("Kolhapur", "Maharashtra", ""),
    "IXE": ("Mangaluru", "Karnataka", "Mangalore"),
    "MYQ": ("Mysuru", "Karnataka", "Mysore"),
    "HBX": ("Hubballi", "Karnataka", "Hubli Dharwad"),
    "IXG": ("Belagavi", "Karnataka", "Belgaum"),
    "VTZ": ("Visakhapatnam", "Andhra Pradesh", "Vizag"),
    "VGA": ("Vijayawada", "Andhra Pradesh", ""),
    "TIR": ("Tirupati", "Andhra Pradesh", ""),
    "RJA": ("Rajahmundry", "Andhra Pradesh", "Rajamahendravaram"),
    "CDP": ("Kadapa", "Andhra Pradesh", ""),
    "CJB": ("Coimbatore", "Tamil Nadu", ""),
    "IXM": ("Madurai", "Tamil Nadu", ""),
    "TRZ": ("Tiruchirappalli", "Tamil Nadu", "Trichy"),
    "TCR": ("Thoothukudi", "Tamil Nadu", "Tuticorin"),
    "SXV": ("Salem", "Tamil Nadu", ""),
    "PNY": ("Puducherry", "Puducherry", "Pondicherry"),
    "TRV": ("Thiruvananthapuram", "Kerala", "Trivandrum"),
    "CCJ": ("Kozhikode", "Kerala", "Calicut"),
    "CNN": ("Kannur", "Kerala", ""),
    "IXZ": ("Sri Vijaya Puram", "Andaman and Nicobar Islands", "Port Blair"),
    "AGX": ("Agatti", "Lakshadweep", ""),
}


def locations(keyword: str) -> list[dict]:
    query = keyword.strip().casefold()
    results = []
    for code, (city, state, aliases) in AIRPORTS.items():
        if query not in f"{code} {city} {state} {aliases}".casefold():
            continue
        results.append({
            "id": "A" + code, "name": city, "detailedName": f"{city}, {state}",
            "type": "location", "subType": "AIRPORT", "iataCode": code,
            "timeZoneOffset": "+05:30",
            "self": {"href": f"/api/v1/reference-data/locations?keyword={code}", "methods": ["GET"]},
            "address": {"cityName": city, "cityCode": code, "countryCode": "IN",
                        "countryName": "India", "regionCode": "ASIA", "stateName": state},
        })
    return sorted(results, key=lambda row: (
        row["iataCode"].casefold() != query, not row["name"].casefold().startswith(query)
    ))


def domestic_offer(offer: dict) -> bool:
    try:
        routes = offer["itineraries"]
        return (
            offer["price"]["currency"] == "INR"
            and bool(routes)
            and all(route["segments"] and all(
                segment[side]["iataCode"] in AIRPORTS for segment in route["segments"]
                for side in ("departure", "arrival")
            ) for route in routes)
        )
    except (AttributeError, KeyError, TypeError):
        return False
