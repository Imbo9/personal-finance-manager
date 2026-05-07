"""Rule-based transaction categorizer with keyword pattern matching."""
import re
from typing import Tuple

# Each entry: (regex pattern, category name)
# Ordered from most specific to most general.
RULES: list[Tuple[str, str]] = [
    # Income
    (r"salary|payroll|wage|payslip|employer", "Income"),
    # Food & Dining
    (r"uber\s?eats|deliveroo|just\s?eat|dominos|mcdonald|subway|kfc|burger\s?king|"
     r"pizza|nando|gregg|pret\s?a|wasabi|wagamama|dishoom|five\s?guys|leon|costa|"
     r"starbucks|caffe\s?nero|restaurant|bistro|brasserie|dining|sushi|ramen|"
     r"takeaway|take\s?away|food\s?delivery", "Food & Dining"),
    # Groceries
    (r"tesco|sainsbury|asda|lidl|aldi|waitrose|morrisons|co-?op|marks\s?&?\s?spencer\s?food|"
     r"whole\s?foods|iceland|farmfoods|supermarket|grocery|groceries", "Groceries"),
    # Transport
    (r"\btfl\b|transport\s?for\s?london|oyster|tube|underground|overground|"
     r"national\s?rail|trainline|avanti|gwr|lner|southern|southeastern|"
     r"uber(?!\s?eats)|bolt\s?ride|black\s?cab|taxi|addison\s?lee|"
     r"parking|ringgo|justpark|ncp\s?|fuel|petrol|\bbp\b|shell|esso|"
     r"total\s?energies|jet2|easyjet|ryanair|british\s?airways|\bba\b", "Transport"),
    # Shopping
    (r"amazon(?!\s?prime|\s?video|\s?music)|ebay|etsy|asos|zara|h&m|primark|"
     r"next\s?plc|topshop|boohoo|pretty\s?little|nike|adidas|sports\s?direct|"
     r"argos|currys|john\s?lewis|ikea|dunelm|b&q|homebase|screwfix", "Shopping"),
    # Entertainment & Subscriptions
    (r"netflix|spotify|disney\+?|apple\s?tv|hbo|amazon\s?prime|amazon\s?video|"
     r"youtube\s?premium|deezer|tidal|paramount|crunchyroll|twitch|"
     r"cinema|odeon|vue|cineworld|ticketmaster|eventbrite|"
     r"\bsteam\b|playstation|xbox|nintendo|epic\s?games", "Entertainment"),
    # Utilities & Bills
    (r"british\s?gas|e\.?on|ovo\s?energy|bulb|octopus\s?energy|edf|npower|"
     r"thames\s?water|united\s?utilities|anglian\s?water|"
     r"sky\s?(?:tv|broadband|mobile)|bt\s|virgin\s?media|talk\s?talk|"
     r"council\s?tax|tv\s?licen[cs]e|water\s?rate", "Utilities"),
    # Phone / Mobile
    (r"\bo2\b|vodafone|ee\s|three\s?(?:mobile|uk)|\bgiffgaff\b|lebara|"
     r"mobile\s?phone|sim\s?card|phone\s?bill", "Phone"),
    # Health & Fitness
    (r"pharmacy|chemist|boots\s?(?:pharmacy|uk)|superdrug|lloyds\s?pharmacy|"
     r"gym|pure\s?gym|david\s?lloyd|virgin\s?active|anytime\s?fitness|"
     r"\bnhs\b|gp\s?|doctor|hospital|dental|dentist|optician|specsavers|"
     r"vision\s?express|bupa|axa\s?health|health\s?insurance", "Health"),
    # Travel & Accommodation
    (r"hotel|premier\s?inn|travelodge|marriott|hilton|hyatt|airbnb|"
     r"booking\.com|expedia|hotels\.com|hostel|holiday\s?inn|ibis|"
     r"airport|heathrow|gatwick|stansted|luton\s?airport|"
     r"jet2\s?holidays|tui|thomsons|ba\s?holidays", "Travel"),
    # Insurance
    (r"insurance|insure|policy|premium|underwrite|aviva|axa|allianz|"
     r"direct\s?line|admiral|churchill|comparethemarket|moneysupermarket", "Insurance"),
    # Transfers / Peer payments
    (r"revolut\s?peer|monzo|wise|transferwise|paypal|western\s?union|"
     r"cash\s?app|venmo|sent\s?to|transfer\s?to|bank\s?transfer", "Transfers"),
    # Savings / Investments
    (r"savings|vanguard|hargreaves\s?lansdown|trading\s?212|freetrade|"
     r"moneybox|nutmeg|wealthify|pension|isa\s?|sipp", "Savings & Investments"),
    # Education
    (r"udemy|coursera|skillshare|linkedin\s?learning|duolingo|"
     r"university|college|tuition|school\s?fee|student", "Education"),
    # Subscriptions (catch-all)
    (r"subscription|monthly\s?fee|annual\s?fee|membership", "Subscriptions"),
]

_COMPILED = [(re.compile(p, re.IGNORECASE), cat) for p, cat in RULES]


def categorize(description: str, creditor_name: str = "", amount: float = 0.0) -> str:
    text = f"{description} {creditor_name}".strip()
    if not text:
        return "Income" if amount > 0 else "Uncategorized"

    for pattern, category in _COMPILED:
        if pattern.search(text):
            # Don't tag outgoing transfers as Income
            if category == "Income" and amount < 0:
                continue
            return category

    return "Income" if amount > 0 else "Uncategorized"
