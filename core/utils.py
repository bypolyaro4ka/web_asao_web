import re


def extract_test_tag(text: str):
    if not text:
        return None

    pattern = re.compile(
        r"(подготовить\s+авансовый\s+отч[её]т|выдать\s+в\s+подотчет\s+аванс)\s+на\s*[:-]?\s*(.+)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(text)
    if match:
        keywords = match.group(2)
        keywords = re.sub(r"\([^)]*\)", "", keywords)
        keywords = re.sub(r"\s+", " ", keywords)
        keywords = keywords.strip(" -:;,.\n\t")
        if keywords:
            return keywords

    match = re.search(r"\(([^)]*)\)", text)
    return match.group(0) if match else None
