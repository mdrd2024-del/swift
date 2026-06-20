def get_card_brand(card_number: str) -> str:
    """
    تحديد نوع البطاقة بناءً على BIN (أول أرقام)
    """
    card = card_number.replace(" ", "").replace("-", "")
    if not card.isdigit():
        return "UNKNOWN"
    if card.startswith("4"):
        return "VISA"
    if card.startswith(("51", "52", "53", "54", "55")):
        return "MASTERCARD"
    if card.startswith(("34", "37")):
        return "AMERICAN EXPRESS"
    if card.startswith("6011") or card.startswith("65") or card.startswith(("644", "645", "646", "647", "648", "649")):
        return "DISCOVER"
    if card.startswith(("3528", "3529", "353", "354", "355", "356", "357", "358", "359")):
        return "JCB"
    if card.startswith("62"):
        return "UNIONPAY"
    if card.startswith(("2200", "2201", "2202", "2203", "2204")):
        return "MIR"
    return "UNKNOWN"
