"""Catalog, tools and test orders for a small Vietnamese grocery shop."""
import unicodedata

CATALOG = [
    ("SP01", "Muối i-ốt 500g", 8000, "iodised salt"),
    ("SP02", "Nhang muỗi hộp 10 khoanh", 18000, "mosquito coils"),
    ("SP03", "Dưa cải chua 500g", 25000, "pickled mustard greens"),
    ("SP04", "Dừa xiêm trái", 15000, "young coconut"),
    ("SP05", "Dứa mật trái", 20000, "pineapple"),
    ("SP06", "Gà ta nguyên con", 145000, "whole chicken"),
    ("SP07", "Ga mini lon 250g", 22000, "camping gas canister"),
    ("SP08", "Me chua không hạt 400g", 30000, "tamarind"),
    ("SP09", "Mè trắng rang 200g", 28000, "roasted white sesame"),
    ("SP10", "Dầu ăn chai 1 lít", 48000, "cooking oil"),
    ("SP11", "Đậu xanh cà vỏ 500g", 32000, "split mung beans"),
    ("SP12", "Dâu tây hộp 500g", 90000, "strawberries"),
    ("SP13", "Cá thu cắt khoanh 500g", 120000, "mackerel steaks"),
    ("SP14", "Cà tím 500g", 15000, "aubergine"),
    ("SP15", "Bún khô gói 400g", 24000, "dried rice vermicelli"),
    ("SP16", "Đường cát trắng 1kg", 26000, "white sugar"),
    ("SP17", "Trứng gà vỉ 10 quả", 35000, "chicken eggs"),
    ("SP18", "Sữa tươi hộp 1 lít", 36000, "fresh milk"),
    ("SP19", "Tỏi khô 200g", 18000, "garlic"),
    ("SP20", "Gạo ST25 túi 5kg", 190000, "ST25 rice"),
]
# (what the customer types, the order they actually mean, does the word collide once accents are dropped?)
ORDERS = [
    ("cho mình 2 gói muối", {"SP01": 2}, True),
    ("bán mình 1 hộp nhang muỗi", {"SP02": 1}, True),
    ("lấy cho chị 1 gói dưa", {"SP03": 1}, True),
    ("mình đặt 3 trái dừa", {"SP04": 3}, True),
    ("cho em 2 trái dứa", {"SP05": 2}, True),
    ("anh lấy 1 con gà", {"SP06": 1}, True),
    ("cho anh 4 lon ga", {"SP07": 4}, True),
    ("chị cần 1 gói me", {"SP08": 1}, True),
    ("bán chị 2 gói mè", {"SP09": 2}, True),
    ("cho mình 1 chai dầu", {"SP10": 1}, True),
    ("lấy mình 2 gói đậu", {"SP11": 2}, True),
    ("đặt 1 hộp dâu", {"SP12": 1}, True),
    ("cho chị 2 gói cá", {"SP13": 2}, True),
    ("mình lấy 1 gói cà", {"SP14": 1}, True),
    ("cho mình 3 gói bún", {"SP15": 3}, False),
    ("bán em 1 gói đường", {"SP16": 1}, False),
    ("chị lấy 2 vỉ trứng", {"SP17": 2}, False),
    ("cho anh 6 hộp sữa", {"SP18": 6}, False),
    ("mình cần 1 gói tỏi", {"SP19": 1}, False),
    ("đặt 1 túi gạo", {"SP20": 1}, False),
    ("còn muối không em, lấy chị 5 gói", {"SP01": 5}, True),
    ("nhà nhiều muỗi quá, cho anh 2 hộp nhang", {"SP02": 2}, True),
    ("em ơi 4 trái dừa nha", {"SP04": 4}, True),
    ("mua 1 trái dứa về nấu canh", {"SP05": 1}, True),
    ("cho cô 2 con gà cúng", {"SP06": 2}, True),
    ("hết ga rồi, lấy anh 3 lon", {"SP07": 3}, True),
    ("chị mua 2 hộp dâu cho bé", {"SP12": 2}, True),
    ("lấy 3 gói đậu nấu chè", {"SP11": 3}, True),
    ("cho chú 2 túi gạo ST25", {"SP20": 2}, False),
    ("em lấy 4 gói tỏi khô", {"SP19": 4}, False),
    # Unseen: orders 30 to 39 were written after the last change to agent.py and search_fixed, then run once.
    ("chị đặt 2 chai dầu ăn", {"SP10": 2}, True),
    ("anh cần 1 con gà để nấu cháo", {"SP06": 1}, True),
    ("cho mình 3 gói cà tím nhé", {"SP14": 3}, True),
    ("bán cho em 5 trái dứa", {"SP05": 5}, True),
    ("mẹ em nhờ mua 2 gói me nấu canh chua", {"SP08": 2}, True),
    ("nhang muỗi còn không, lấy 4 hộp", {"SP02": 4}, True),
    ("lấy giúp chị 2 gói dưa cải", {"SP03": 2}, True),
    ("cho 3 gói cá thu", {"SP13": 3}, True),
    ("mình muốn 2 hộp sữa tươi", {"SP18": 2}, False),
    ("em đặt 2 vỉ trứng gà", {"SP17": 2}, True),
]
NAME = {i: n for i, n, *_ in CATALOG}


def strip(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if not unicodedata.combining(c))


def words(s):
    return s.lower().split()


def search_v1(query):
    """The obvious version: accents folded so that customers without a Vietnamese keyboard still get hits."""
    q = words(strip(query))
    scored = [(sum(w in words(strip(n)) for w in q), i, n, p) for i, n, p, _ in CATALOG]
    best = max(s for s, *_ in scored)
    return [{"id": i, "name": n, "price": p} for s, i, n, p in scored if s and s == best][:5]


def search_exact(query):
    """Accent sensitive, byte for byte: what a plain LIKE or `in` gives you."""
    q = words(query)
    scored = [(sum(w in words(n) for w in q), i, n, p) for i, n, p, _ in CATALOG]
    best = max(s for s, *_ in scored)
    return [{"id": i, "name": n, "price": p} for s, i, n, p in scored if s and s == best][:5]


def type_like(text, style):
    return {"accents": unicodedata.normalize("NFC", text), "decomposed": unicodedata.normalize("NFD", text), "no_accents": strip(text)}[style]


def search_fixed(query, customer_text=""):
    """Accents count only when the customer typed them. The model likes to add its own, which hides the ambiguity.
    A customer who types accents anywhere means the bare words too: "ga" is the gas canister."""
    typed = unicodedata.normalize("NFC", customer_text)
    types_accents = strip(typed) != typed
    known = {strip(w): w for w in words(typed)}
    q = [known.get(strip(w), w) for w in words(unicodedata.normalize("NFC", query))]
    folded = search_v1(" ".join(q))
    exact = [h for h in search_exact(" ".join(q)) if h in folded]
    guessed = not types_accents and any(w == strip(w) and any(strip(x) == w and x != w for h in folded for x in words(h["name"])) for w in q)
    if exact and not guessed:
        return {"matches": exact}
    if len(folded) > 1:
        return {"matches": folded, "ambiguous": True, "next": "Do not guess. Ask the customer which one: " + " / ".join(h["name"] for h in folded)}
    return {"matches": folded}
