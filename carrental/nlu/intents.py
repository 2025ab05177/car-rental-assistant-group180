"""Intent flags (keyword/regex classifier). Several flags can be true for one message."""
from __future__ import annotations

import re
from dataclasses import dataclass

YES = re.compile(r"^\s*(?:yes|yeah|yep|yup|sure|ok|okay|confirm(?:ed)?|go\s+ahead|proceed|book\s+it|do\s+it|"
                 r"please\s+do|correct|that'?s\s+(?:right|correct)|looks\s+good|y)\b", re.I)
NO = re.compile(r"^\s*(?:no|nope|nah|not\s+yet|wait|hold\s+on|n)\b", re.I)
RESET = re.compile(r"\b(?:start\s+over|restart|reset|never\s*mind|forget\s+(?:it|that|this)|cancel\s+(?:this|it|everything)|"
                   r"new\s+booking)\b", re.I)
RESET_SHORT = re.compile(r"^\s*(?:cancel|stop|quit|exit)\s*[.!]?\s*$", re.I)
GREET = re.compile(r"^\s*(?:hi|hello|hey|namaste|good\s+(?:morning|afternoon|evening))\b", re.I)
THANKS = re.compile(r"\b(?:thanks|thank\s+you|thx|bye|goodbye|that'?s\s+all)\b", re.I)
HELP = re.compile(r"\b(?:help|what\s+can\s+you\s+do|how\s+(?:does|do)\s+(?:this|it)\s+work)\b", re.I)
OOS = re.compile(r"\b(?:flights?|airlines?|hotels?|trains?|railways?|bus\s+ticket|weather|jokes?|movies?|recipes?|news|"
                 r"stocks?|cricket|loans?|visa|passport|restaurants?|cab|cabs|taxi|uber|ola|chauffeur)\b", re.I)
POLICY = re.compile(r"\b(?:deposit|grace|late|lateness|cancellation|cancel(?:ling|ing)?\s+(?:policy|charges?|fee|rules?)|"
                    r"refund(?:able)?|fuel|petrol|diesel|mileage|km|kilomet\w+|licen[cs]e|documents?|id\s+proof|policy|"
                    r"policies|rules?|charges?|fees?|penalty|insurance|damage|accident|overdue|delay(?:ed)?)\b"
                    r"|(?:minimum|maximum|min|max)\s+age|age\s+(?:limit|requirement)|how\s+old|hold\s+(?:valid|expir)\w*", re.I)
PRICE = re.compile(r"\b(?:price|prices|pricing|cost|costs|rates?|how\s+much|per\s+day|tariff|daily)\b", re.I)
LIST_CARS = re.compile(r"\b(?:(?:what|which)\s+(?:kind|kinds|types?|cars?|vehicles?|models?)|car\s+types?|types?\s+of\s+cars?|"
                       r"fleet|catalog(?:ue)?|what\s+do\s+you\s+(?:offer|have))\b", re.I)
LIST_CITIES = re.compile(r"\b(?:(?:what|which)\s+(?:cities|locations|places)|where\s+do\s+you\s+operate|cities)\b", re.I)
CAR_WORD = r"(?:cars?|vehicles?|hatchback|sedan|suv|mpv|minivan|luxury|innova|swift)"
BOOK = re.compile(r"\b(?:rent|rental|hire|reserve)\b|\bbook(?:ing)?\b.*\b" + CAR_WORD + r"\b|\b(?:need|want|looking\s+for)\b.*\b" + CAR_WORD + r"\b", re.I)
QUESTION = re.compile(r"\?|^\s*(?:what|how|why|when|can|could|do|does|is|are|will|would)\b", re.I)


@dataclass
class Flags:
    yes: bool = False
    no: bool = False
    reset: bool = False
    greet: bool = False
    thanks: bool = False
    help: bool = False
    oos: bool = False
    policy: bool = False
    price: bool = False
    list_cars: bool = False
    list_cities: bool = False
    book_cue: bool = False
    question_like: bool = False

    def any_non_slot(self) -> bool:
        return any([self.yes, self.no, self.reset, self.greet, self.thanks, self.help, self.oos,
                    self.policy, self.price, self.list_cars, self.list_cities])


def detect_flags(text: str) -> Flags:
    f = Flags()
    f.yes = bool(YES.search(text))
    f.no = bool(NO.search(text))
    question = bool(QUESTION.search(text))
    f.question_like = question
    f.reset = bool(RESET.search(text)) or bool(RESET_SHORT.search(text))
    f.greet = bool(GREET.search(text))
    f.thanks = bool(THANKS.search(text))
    f.oos = bool(OOS.search(text))
    f.policy = bool(POLICY.search(text))
    f.list_cars = bool(LIST_CARS.search(text))
    f.list_cities = bool(LIST_CITIES.search(text))
    f.price = bool(PRICE.search(text)) and not f.policy
    f.book_cue = bool(BOOK.search(text))
    f.help = bool(HELP.search(text)) and not f.book_cue
    return f
