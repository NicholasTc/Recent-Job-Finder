"""Filtering: entry-level SWE relevance, US location, sponsorship detection."""
import re

# Titles that disqualify a posting outright.
EXCLUDE_TITLE = re.compile(
    r"\b(senior|staff|principal|sr\.?|lead|manager|director|head of|vp|vice president"
    r"|architect|distinguished|postdoc(toral)?|intern(ship)?|iii|iv|phd)\b",
    re.I,
)

# The role must look like software engineering.
SWE_TITLE = re.compile(
    r"software|engineer|developer|\bswe\b|full[- ]?stack|front[- ]?end|back[- ]?end"
    r"|mobile|\bios\b|android|devops|\bsre\b|site reliability|machine learning"
    r"|\bml\b|infrastructure|platform|security|\bqa\b|test automation",
    re.I,
)

# Explicit entry-level signal, required for sources that list all seniority levels.
ENTRY_TITLE = re.compile(
    r"new ?grad|entry[- ]?level|junior|\bjr\.?\b|university grad|early career"
    r"|recent grad|campus|engineer i\b|\bassociate\b|20(25|26|27) grad|grad(uate)? (software|engineer|program)",
    re.I,
)

NON_US = re.compile(
    r"\b(canada|toronto|vancouver|montreal|ottawa|uk\b|united kingdom|london|ireland"
    r"|dublin|germany|berlin|munich|france|paris|netherlands|amsterdam|poland|warsaw"
    r"|spain|madrid|barcelona|portugal|lisbon|italy|milan|sweden|stockholm|switzerland"
    r"|zurich|india|bangalore|bengaluru|hyderabad|mumbai|delhi|pune|chennai|japan|tokyo"
    r"|singapore|australia|sydney|melbourne|brazil|s[aã]o paulo|mexico city|israel"
    r"|tel aviv|china|beijing|shanghai|hong kong|taiwan|taipei|korea|seoul|dubai|uae"
    r"|philippines|manila|vietnam|colombia|argentina|chile|nigeria|kenya|egypt"
    r"|south africa|emea|apac|latam)\b",
    re.I,
)

US_POSITIVE = re.compile(
    r"\b(united states|usa?|u\.s\.?a?\.?)\b|,\s?(AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID"
    r"|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR"
    r"|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC)\b|new york|san francisco|seattle"
    r"|austin|boston|chicago|denver|atlanta|los angeles|san jose|palo alto"
    r"|mountain view|sunnyvale|menlo park|redmond|bellevue|washington,? d\.?c\.?",
    re.I,
)

REMOTE = re.compile(r"\bremote\b", re.I)

SPONSOR_NO = re.compile(
    r"(not|unable to|cannot|will not|won'?t|no)\s+(be able to\s+)?(currently\s+)?"
    r"(provide|offer|sponsor|support)[^.]{0,40}(visa|sponsorship|immigration)"
    r"|no (visa )?sponsorship|without (the need for )?(visa )?sponsorship"
    r"|us citizen(ship)?\s+(is\s+)?required|must be (a )?u\.?s\.? citizen"
    r"|security clearance",
    re.I,
)

SPONSOR_YES = re.compile(
    r"(visa\s+)?sponsorship\s+(is\s+)?(available|provided|offered)"
    r"|will\s+sponsor|h-?1b\s+sponsorship|offers?\s+(visa\s+)?sponsorship",
    re.I,
)


def is_relevant_title(title, require_entry_signal=True):
    """True if this looks like an entry-level SWE role."""
    if not title or EXCLUDE_TITLE.search(title):
        return False
    if not SWE_TITLE.search(title):
        return False
    if require_entry_signal and not ENTRY_TITLE.search(title):
        return False
    return True


def is_us_location(location):
    """True if the job appears to be in the US (or US remote)."""
    if not location:
        return False
    if NON_US.search(location):
        return False
    return bool(US_POSITIVE.search(location) or REMOTE.search(location))


def classify_sponsorship(text):
    """'yes' / 'no' / 'unknown' from a job description."""
    if not text:
        return "unknown"
    if SPONSOR_NO.search(text):
        return "no"
    if SPONSOR_YES.search(text):
        return "yes"
    return "unknown"


def simplify_sponsorship(tag):
    """Map SimplifyJobs' sponsorship field to yes/no/unknown."""
    tag = (tag or "").lower()
    if "does not offer" in tag or "citizenship" in tag:
        return "no"
    if "offers" in tag:
        return "yes"
    return "unknown"
