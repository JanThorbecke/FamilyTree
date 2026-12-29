#!/usr/bin/env python3
import re
from pathlib import Path


SOURCE = Path("/Users/jan/src/FamilyTree/thorbecke.graph")
OUTPUT = Path("/Users/jan/src/FamilyTree/thorbecke.ged")


def strip_comments(text):
    lines = []
    for line in text.splitlines():
        line = re.sub(r"%.*$", "", line)
        if line.strip():
            lines.append(line)
    return "\n".join(lines)


def matching_brace(text, start):
    if start >= len(text) or text[start] != "{":
        return None
    depth = 0
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
    return None


def keyword_blocks(text):
    blocks = []
    i = 0
    while i < len(text):
        if text[i].isspace() or text[i] != text[i]:
            i += 1
            continue
        match = re.match(r"(child|union|c|g|p)\b", text[i:])
        if not match:
            i += 1
            continue
        keyword = match.group(1)
        j = i + match.end()
        while j < len(text) and text[j].isspace():
            j += 1
        if j < len(text) and text[j] == "[":
            end_bracket = text.find("]", j)
            if end_bracket != -1:
                j = end_bracket + 1
                while j < len(text) and text[j].isspace():
                    j += 1
        if j >= len(text) or text[j] != "{":
            i += match.end()
            continue
        end = matching_brace(text, j)
        if end is None:
            i += 1
            continue
        blocks.append((keyword, text[j + 1:end]))
        i = end + 1
    return blocks


def clean_text(text):
    if text is None:
        return ""
    text = re.sub(r"\\pref\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\surn\{([^{}]*)\}", r"\1", text)
    for old, new in (
        ('\\"a', "ä"), ('\\"o', "ö"), ('\\"u', "ü"),
        ('\\"A', "Ä"), ('\\"O', "Ö"), ('\\"U', "Ü"),
        ('\\"e', "ë"), ("\\'e", "é"), ("\\ss ", "ß "),
        ("\\ss", "ß"), ("~", " "), ("\\&", "&"),
    ):
        text = text.replace(old, new)
    text = re.sub(r"\\(?:flqq|frqq)", "", text)
    text = re.sub(r"\\[A-Za-z]+\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"\\[A-Za-z]+", "", text)
    text = re.sub(r"[{}]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_properties(body):
    props = {}
    pattern = re.compile(r"([A-Za-z][A-Za-z0-9+_-]*)\s*(?:\[[^\]]*\])?\s*=")
    matches = list(pattern.finditer(body))
    for index, match in enumerate(matches):
        key = match.group(1)
        pos = match.end()
        while pos < len(body) and body[pos].isspace():
            pos += 1
        values = []
        while pos < len(body) and body[pos] == "{":
            end = matching_brace(body, pos)
            if end is None:
                break
            values.append(clean_text(body[pos + 1:end]))
            pos = end + 1
            while pos < len(body) and body[pos].isspace():
                pos += 1
        if values:
            props[key.lower()] = values
    for sex in ("male", "female", "neuter"):
        if re.search(rf"\b{sex}\b", body):
            props["_sex"] = sex
            break
    return props


def normalize_name(raw):
    name = clean_text(raw)
    name = re.sub(r"^(?:\d+[a-z]*|[IVX]+[a-z]*)\s+", "", name, flags=re.I)
    name = re.sub(r"\s+", " ", name).strip()
    return name


def gedcom_name(raw):
    raw = raw or ""
    surname_match = re.search(r"\\surn\{([^{}]*)\}", raw)
    if surname_match:
        surname = clean_text(surname_match.group(1))
        name = clean_text(raw)
        name = re.sub(r"^(?:\d+[a-z]*|[IVX]+[a-z]*)\s+", "", name, flags=re.I)
        if name.lower().endswith(surname.lower()):
            given = name[:-(len(surname))].strip()
        else:
            given = name
        if given:
            return f"{given} /{surname}/"
        return f"/{surname}/"

    name = normalize_name(raw)
    for surname in ("Thor Becke", "ter Becke", "von der Becke", "Thorbecke"):
        if re.search(rf"\b{re.escape(surname)}\b", name, re.I):
            given = re.sub(rf"\b{re.escape(surname)}\b", "", name, flags=re.I).strip()
            canonical = surname
            if given:
                return f"{given} /{canonical}/"
            return f"/{canonical}/"
    if re.search(r"\bt\(h\)or becke\b", name, re.I):
            given = re.sub(r"\bt\(h\)or becke\b", "", name, flags=re.I).strip()
            if given:
                return f"{given} /Thor Becke/"
            return "/Thor Becke/"
    return name


MONTHS = {
    "01": "JAN", "02": "FEB", "03": "MAR", "04": "APR",
    "05": "MAY", "06": "JUN", "07": "JUL", "08": "AUG",
    "09": "SEP", "10": "OCT", "11": "NOV", "12": "DEC",
}


def normalize_date(value):
    if not value:
        return ""
    value = clean_text(value).strip()
    if not value or value == "?":
        return ""
    low = value.lower()
    if low.startswith("ca.") or low.startswith("circa"):
        remainder = re.sub(r"^(?:ca\.|circa)\s*", "", value, flags=re.I)
        remainder = re.sub(r"\D*(\d{3,4})\D*$", r"\1", remainder)
        return f"ABT {remainder}" if remainder else ""

    match = re.match(r"^(\d{4})-(\d{1,2})(?:-(\d{1,2}))?$", value)
    if match:
        year, month, day = match.groups()
        mon = MONTHS.get(month.zfill(2))
        if day:
            return f"{int(day)} {mon} {year}" if mon else f"{day} {year}"
        return f"{mon} {year}" if mon else year

    match = re.match(r"^(\d{1,2})[-.](\d{1,2})[-.](\d{4})$", value)
    if match:
        day, month, year = match.groups()
        mon = MONTHS.get(month.zfill(2))
        return f"{int(day)} {mon} {year}" if mon else f"{int(day)} {year}"

    match = re.match(r"^(\d{4})$", value)
    if match:
        return value
    return value


class GedcomBuilder:
    def __init__(self):
        self.individuals = {}
        self.families = {}
        self.family_children = {}
        self.family_spouses = {}
        self.next_person = 1
        self.next_family = 1

    def person(self, raw_body, default_sex=None):
        props = parse_properties(raw_body)
        sex = props.get("_sex", default_sex)
        name_raw = props.get("name", [""])[0]
        name = gedcom_name(name_raw)
        if not name:
            name = "(name unknown)"
        key = (name, tuple(props.get("birth", [""])), tuple(props.get("death", [""])))
        for person_id, person in self.individuals.items():
            if person["key"] == key:
                return person_id

        person_id = f"I{self.next_person:05d}"
        self.next_person += 1
        self.individuals[person_id] = {
            "key": key,
            "name": name,
            "sex": sex,
            "birth": props.get("birth", [""])[0],
            "death": props.get("death+", props.get("death", [""]))[0],
            "place_birth": props.get("birth", ["", ""])[1] if len(props.get("birth", [])) > 1 else "",
            "place_death": props.get("death+", props.get("death", ["", ""]))[1] if len(props.get("death+", props.get("death", []))) > 1 else "",
            "profession": props.get("profession", [""])[0],
            "comment": props.get("comment", [""])[0],
            "fams": [],
            "famc": [],
        }
        return person_id

    def family(self, spouse_a, spouse_b=None):
        spouses = tuple(sorted(x for x in (spouse_a, spouse_b) if x))
        if len(spouses) == 0:
            return None
        if spouses not in self.families:
            family_id = f"F{self.next_family:05d}"
            self.next_family += 1
            self.families[spouses] = family_id
            self.family_children[family_id] = []
            self.family_spouses[family_id] = spouses
        family_id = self.families[spouses]
        for person_id in spouses:
            if family_id not in self.individuals[person_id]["fams"]:
                self.individuals[person_id]["fams"].append(family_id)
        return family_id

    def add_child(self, family_id, child_id):
        if family_id is None:
            return
        if child_id not in self.family_children[family_id]:
            self.family_children[family_id].append(child_id)
        if family_id not in self.individuals[child_id]["famc"]:
            self.individuals[child_id]["famc"].append(family_id)

    def render(self):
        out = [
            "0 HEAD",
            "1 SOUR THORBECKE_GRAPH_CONVERTER",
            "1 GEDC",
            "2 VERS 5.5.1",
            "2 FORM LINEAGE-LINKED",
            "1 CHAR UTF-8",
        ]
        for person_id, person in self.individuals.items():
            out.append(f"0 @{person_id}@ INDI")
            out.append(f"1 NAME {person['name']}")
            if person["sex"] == "male":
                out.append("1 SEX M")
            elif person["sex"] == "female":
                out.append("1 SEX F")
            birth_date = normalize_date(person["birth"])
            if birth_date:
                out.append("1 BIRT")
                out.append(f"2 DATE {birth_date}")
                if person["place_birth"]:
                    out.append(f"2 PLAC {clean_text(person['place_birth'])}")
            elif person["place_birth"]:
                out.append("1 BIRT")
                out.append(f"2 PLAC {clean_text(person['place_birth'])}")
            death_date = normalize_date(person["death"])
            if death_date:
                out.append("1 DEAT")
                out.append(f"2 DATE {death_date}")
                if person["place_death"]:
                    out.append(f"2 PLAC {clean_text(person['place_death'])}")
            elif person["place_death"]:
                out.append("1 DEAT")
                out.append(f"2 PLAC {clean_text(person['place_death'])}")
            if person["profession"]:
                out.append(f"1 OCCU {person['profession']}")
            if person["comment"]:
                out.append(f"1 NOTE {person['comment']}")
            for fam_id in person["famc"]:
                out.append(f"1 FAMC @{fam_id}@")
            for fam_id in person["fams"]:
                out.append(f"1 FAMS @{fam_id}@")

        for (spouse_a, spouse_b), family_id in self.families.items():
            out.append(f"0 @{family_id}@ FAM")
            if spouse_a:
                sex = self.individuals[spouse_a]["sex"]
                tag = "HUSB" if sex == "male" else "WIFE"
                out.append(f"1 {tag} @{spouse_a}@")
            if spouse_b:
                sex = self.individuals[spouse_b]["sex"]
                tag = "HUSB" if sex == "male" else "WIFE"
                out.append(f"1 {tag} @{spouse_b}@")
            for child_id in self.family_children[family_id]:
                out.append(f"1 CHIL @{child_id}@")
            if family_id in self.marriages:
                date, place = self.marriages[family_id]
                out.append("1 MARR")
                date = normalize_date(date)
                if date:
                    out.append(f"2 DATE {date}")
                if place:
                    out.append(f"2 PLAC {clean_text(place)}")
        out.append("0 TRLR")
        return "\n".join(out) + "\n"


builder = GedcomBuilder()


def parse_person_from_body(body):
    return builder.person(body)


def process_union(union_body, main_person_id):
    union_blocks = keyword_blocks(union_body)
    for keyword, body in union_blocks:
        if keyword == "p":
            props = parse_properties(body)
            spouse_id = builder.person(body)
            family_id = builder.family(main_person_id, spouse_id)
            if "marriage" in props:
                date_place = props["marriage"]
                if family_id not in builder.marriages:
                    builder.marriages[family_id] = (
                        date_place[0],
                        date_place[1] if len(date_place) > 1 else "",
                    )
        elif keyword in ("child", "c"):
            process_child_or_c(keyword, body, union_family_id if "union_family_id" in locals() else None)


def process_child_or_c(keyword, body, family_id=None):
    if keyword == "c":
        child_blocks = keyword_blocks(body)
        g_bodies = [b for k, b in child_blocks if k == "g"]
        if g_bodies:
            child_id = builder.person(g_bodies[0])
        else:
            child_id = builder.person(body)
        if family_id:
            builder.add_child(family_id, child_id)
        return child_id

    blocks = keyword_blocks(body)
    g_bodies = [b for k, b in blocks if k == "g"]
    if not g_bodies:
        return None
    person_id = builder.person(g_bodies[0])
    direct_p = [(k, b) for k, b in blocks if k == "p"]
    direct_family_id = None

    if direct_p:
        p_keyword, p_body = direct_p[0]
        p_props = parse_properties(p_body)
        spouse_id = builder.person(p_body)
        direct_family_id = builder.family(person_id, spouse_id)
        if "marriage" in p_props:
            date_place = p_props["marriage"]
            if direct_family_id not in builder.marriages:
                builder.marriages[direct_family_id] = (
                    date_place[0],
                    date_place[1] if len(date_place) > 1 else "",
                )
    elif family_id is not None:
        direct_family_id = family_id

    if direct_family_id is None:
        direct_family_id = builder.family(person_id)

    for k, b in blocks:
        if k == "c":
            process_child_or_c("c", b, direct_family_id)
        elif k == "child":
            child_id = process_child_or_c("child", b, direct_family_id)
            if child_id and direct_family_id:
                builder.add_child(direct_family_id, child_id)
        elif k == "union":
            union_blocks = keyword_blocks(b)
            union_family_id = None
            union_spouse_id = None
            for uk, ub in union_blocks:
                if uk == "p":
                    uprops = parse_properties(ub)
                    union_spouse_id = builder.person(ub)
                    union_family_id = builder.family(person_id, union_spouse_id)
                    if "marriage" in uprops:
                        date_place = uprops["marriage"]
                        if union_family_id not in builder.marriages:
                            builder.marriages[union_family_id] = (
                                date_place[0],
                                date_place[1] if len(date_place) > 1 else "",
                            )
            if union_family_id:
                for uk, ub in union_blocks:
                    if uk == "c":
                        process_child_or_c("c", ub, union_family_id)
                    elif uk == "child":
                        process_child_or_c("child", ub, union_family_id)
    return person_id


builder.marriages = {}

text = strip_comments(SOURCE.read_text(encoding="utf-8"))
root_blocks = keyword_blocks(text)
for keyword, body in root_blocks:
    if keyword == "child":
        process_child_or_c("child", body, None)
    elif keyword == "c":
        process_child_or_c("c", body, None)

if not builder.individuals:
    raise SystemExit("No individuals found")

gedcom = builder.render()
OUTPUT.write_text(gedcom, encoding="utf-8")
print(f"Wrote {len(builder.individuals)} individuals and {len(builder.families)} families to {OUTPUT}")
