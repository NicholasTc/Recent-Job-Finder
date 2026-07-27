"""Filtering: role-type classification, seniority, US location, citizenship/
sponsorship, and experience requirements.

The user's target roles (see CLAUDE.md): full-stack/web dev, AI-LLM integration,
forward deployed engineer, mobile, and general software engineer/developer.
Hard requirements: no citizenship/clearance requirement, 0-2 years experience.
"""
import re

# ---------------------------------------------------------------- exclusions

# Seniority: anything above entry level. Roman/arabic level markers 2+ are out
# (Engineer II/III, Software Engineer 2, Level 3); I/1 and unmarked are fine.
SENIORITY_EXCLUDE = re.compile(
    r"\b(senior|staff|principal|sr\.?|lead|manager|director|head of|vp"
    r"|vice president|architect|distinguished|mid|expert|advanced"
    r"|ii|iii|iv|[23456])\b|level [23456]",
    re.I,
)

# Disciplines / job families outside the user's target roles. Runs before
# bucket matching so e.g. "Embedded Software Engineer" is rejected even though
# it contains "software engineer".
DISCIPLINE_EXCLUDE = re.compile(
    r"\b(hardware|electrical|asic|fpga|analog|rf\b|pcb|silicon|semiconductor"
    r"|verification|validation|firmware|embedded|mechanical|civil|aerospace"
    r"|nuclear|chemical|manufacturing|industrial|process|quality|reliability"
    r"|field service|field engineer|service engineer|install(ation)?|technician"
    r"|hvac|equipment|facilities|lab\b|clinical|imaging|optical|photonics"
    r"|physical design|design engineer|dram|ssd|gpu (architecture|physical|verification)"
    r"|systems? engineer|support engineer|support associate|test engineer"
    r"|qa engineer|sdet|data engineer|analytics engineer|business intelligence"
    r"|machine learning|ml engineer|data scientist|research(er)?\b|scientist"
    r"|professor|faculty|postdoc(toral)?|adjunct|fellow|academic|phd"
    r"|intern(ship)?|student|co-?op\b"
    r"|analyst|procurement|librarian|recruiter|sales|marketing|product manager"
    r"|program manager|specialist|technologist|operations|logistics|supply chain"
    r"|drafter|surveyor|gis\b|mapping|maintenance|mechanic)\b",
    re.I,
)

# Citizenship / clearance markers: hard reject wherever they appear.
CLEARANCE = re.compile(
    r"ts/sci|top secret|secret clearance|security clearance|clearance required"
    r"|polygraph|\bcleared\b|us citizen(ship)?|u\.s\. citizen|itar",
    re.I,
)

# Defense/ITAR companies: require US citizenship or US-person status
# essentially always, even when the posting doesn't say so.
DEFENSE_COMPANIES = re.compile(
    r"rtx|raytheon|northrop|l3harris|boeing|leidos|caci|general dynamics|gdit"
    r"|anduril|spacex|palantir|lockheed|bae systems|booz allen|peraton|saic\b"
    r"|mitre|mantech|sierra nevada corp|kbr\b|aerovironment|torch technologies"
    r"|draper|johns hopkins applied physics|wyetech|t-rex solutions"
    r"|tap engineering|integration innovation|altamira|ultra intelligence"
    r"|aerospace corporation|mission systems|dcs corp|radiance technologies"
    r"|parsons|amentum|jacobs engineering|huntington ingalls|textron"
    r"|elbit|rafael|kratos|epirus|shield ai|vannevar|govini|govcio",
    re.I,
)

# --------------------------------------------------------------- role buckets

ROLE_BUCKETS = [
    ("full-stack", re.compile(
        r"full[- ]?stack|mern|next\.?js|\breact\b|\bnode(\.js)?\b", re.I)),
    ("web", re.compile(
        r"web (developer|engineer|dev)|front[- ]?end|back[- ]?end|\bui engineer"
        r"|javascript|typescript", re.I)),
    ("ai-llm", re.compile(
        r"\bai\b|llm|gen(erative)? ?ai|agentic?\b|prompt engineer|applied ai"
        r"|ai integration", re.I)),
    ("forward-deployed", re.compile(
        r"forward[- ]deployed|\bfde\b|solutions engineer", re.I)),
    ("mobile", re.compile(
        r"\bmobile\b|\bios\b|android|swift developer|kotlin|flutter"
        r"|react native", re.I)),
    ("swe", re.compile(
        r"software (engineer|developer|development engineer)|\bswe\b"
        r"|application (developer|engineer)"
        r"|\b(java|python|c\+\+|c#|\.net|golang|go|ruby|php)\s+(developer|engineer)",
        re.I)),
]


def classify_role(title):
    """Return the role bucket for this title, or None if it doesn't match
    any target role or hits an exclusion."""
    if not title:
        return None
    if SENIORITY_EXCLUDE.search(title) or DISCIPLINE_EXCLUDE.search(title):
        return None
    if CLEARANCE.search(title):
        return None
    for bucket, rx in ROLE_BUCKETS:
        if rx.search(title):
            return bucket
    return None


ENTRY_TITLE = re.compile(
    r"new ?grad|entry[- ]?level|junior|\bjr\.?\b|university grad|early career"
    r"|recent grad|campus|\b(engineer|developer) (i|1|0)\b|\bassociate\b"
    r"|20(25|26|27) grad|grad(uate)? (software|developer|engineer|program)",
    re.I,
)


def has_entry_signal(title):
    return bool(ENTRY_TITLE.search(title or ""))


# Entry-level evidence inside a description (for sources that list all
# seniority levels but where the title itself carries no marker).
ENTRY_DESC = re.compile(
    r"new ?grad|entry[- ]?level|recent graduate|early career"
    r"|0\s*[-–to]+\s*[12]\s*years|no (prior )?experience (required|necessary)",
    re.I,
)


# ------------------------------------------------------------------- location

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
    r"|mountain view|sunnyvale|menlo park|redmond|bellevue|washington,? d\.?c\.?"
    r"|\bSF\b|\bNYC\b|\bLA\b",
    re.I,
)

REMOTE = re.compile(r"\bremote\b", re.I)


def is_us_location(location):
    if not location:
        return False
    if NON_US.search(location):
        return False
    return bool(US_POSITIVE.search(location) or REMOTE.search(location))


# --------------------------------------------------------------- sponsorship

SPONSOR_NO = re.compile(
    r"(not|unable to|cannot|will not|won'?t|no)\s+(be able to\s+)?(currently\s+)?"
    r"(provide|offer|sponsor|support)[^.]{0,40}(visa|sponsorship|immigration)"
    r"|no (visa )?sponsorship|without (the need for )?(visa )?sponsorship"
    r"|must be (a )?u\.?s\.? citizen|authorized to work[^.]{0,60}without[^.]{0,30}sponsorship",
    re.I,
)

SPONSOR_YES = re.compile(
    r"(visa\s+)?sponsorship\s+(is\s+)?(available|provided|offered)"
    r"|will\s+sponsor|h-?1b\s+sponsorship|offers?\s+(visa\s+)?sponsorship",
    re.I,
)


def classify_sponsorship(text):
    """'yes' / 'no' / 'unknown' from a job description."""
    if not text:
        return "unknown"
    if CLEARANCE.search(text) or SPONSOR_NO.search(text):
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


# ---------------------------------------------------------------- experience

YEARS_REQ = re.compile(
    r"(?:minimum|at least|requires?|must have)?\s*(\d{1,2})\s*(?:\+|or more|-\s*\d{1,2})?"
    r"\s*years?[^.\n]{0,40}experience",
    re.I,
)


def required_years_ok(description, max_years=2):
    """False only when the description clearly demands more than max_years.
    Missing/ambiguous descriptions pass."""
    if not description:
        return True
    matches = [int(m.group(1)) for m in YEARS_REQ.finditer(description)]
    matches = [m for m in matches if m <= 15]  # ignore "20 years of history" noise
    if not matches:
        return True
    return min(matches) <= max_years


# ----------------------------------------------------------------- main gate

def evaluate(title, company, location, description=None,
             sponsorship_tag=None, require_entry_signal=False):
    """Full pipeline for one posting.
    Returns (role_type, sponsorship) if the job passes, else None.
    `sponsorship_tag` is SimplifyJobs' tag when the source is Simplify;
    otherwise sponsorship is inferred from the description.
    `require_entry_signal=True` (ATS boards / aggregators, which list all
    seniority levels) additionally demands entry-level evidence in the title
    or description; SimplifyJobs is already new-grad-curated so it passes
    unmarked titles."""
    role = classify_role(title)
    if role is None:
        return None
    if company and DEFENSE_COMPANIES.search(company):
        return None
    if not is_us_location(location):
        return None
    if require_entry_signal and not (
            has_entry_signal(title) or ENTRY_DESC.search(description or "")):
        return None
    if sponsorship_tag is not None:
        sponsorship = simplify_sponsorship(sponsorship_tag)
    else:
        sponsorship = classify_sponsorship(description)
    if sponsorship == "no":  # citizenship/no-sponsorship is a hard requirement
        return None
    if not required_years_ok(description):
        return None
    return role, sponsorship
