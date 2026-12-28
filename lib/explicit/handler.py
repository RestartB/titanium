import json
import re
from typing import Literal


class ExplicitTerm:
    id: str
    pattern: re.Pattern
    exceptions: list[str]

    def __init__(self, id: str, pattern: re.Pattern, exceptions: list[str]):
        self.id = id
        self.pattern = pattern
        self.exceptions = exceptions

    def check_phrase(self, text: str) -> bool:
        # get each match
        for match in self.pattern.finditer(text):
            # get what's before and after the match
            before = text[: match.start()].casefold()
            after = text[match.end() :].casefold()

            for exception in self.exceptions:
                # get what's before and after the exception
                prefix, suffix = exception.casefold().split("*", 1)

                if before.endswith(prefix) and after.startswith(suffix):
                    break
            else:
                # no exceptions matched
                return True

        return False


categories_type = Literal["general", "lgbtq", "racial", "religious", "sexual", "shock"]
terms_type = dict[categories_type, dict[Literal[1, 2, 3, 4], list[ExplicitTerm]]]


def compile_regex() -> terms_type:
    # load normal english matches and emoji matches
    with open("./lib/explicit/data/en.json") as file:
        entries: list[dict] = json.load(file)

    with open("./lib/explicit/data/emoji.json") as file:
        entries.extend(json.load(file))

    terms: terms_type = {}

    for entry in entries:
        patterns = []

        # convert matches to regex, their syntax is * so change it to +
        for term in entry["match"].split("|"):
            pattern: str = re.escape(term)
            pattern = pattern.replace(r"\*", "+")
            patterns.append(pattern)

        # i don't think any of the entries actually have this on false
        # but it's in the syntax so i'll implement it anyway
        pattern = "(?:" + "|".join(patterns) + ")"

        if not entry.get("allow_partial", True):
            pattern = rf"(?<!\w){pattern}(?!\w)"

        # again apparently there can be mulitple tags for a single word
        # idk if there are any like that but implemented just in case
        term = ExplicitTerm(
            id=entry["id"],
            pattern=re.compile(pattern, re.IGNORECASE),
            exceptions=entry.get("exceptions", []),
        )

        for tag in entry["tags"]:
            terms.setdefault(tag, {}).setdefault(entry["severity"], []).append(term)

    return terms
