def reorder_quantity(stock: int, min_stock: int, daily_usage: int, lead_days: int) -> int:
    """Javasolt rendelés: a szállítás alatti fogyás + minimumkészlet - készlet."""
    if min(stock, min_stock, daily_usage, lead_days) < 0:
        raise ValueError("Negatív érték nem megengedett")
    return max(0, daily_usage * lead_days + min_stock - stock)


def reorder_list(products: list[dict]) -> list[dict]:
    """A rendelendő termékek listája (tiszta függvény)."""
    result = []
    for p in products:
        quantity = reorder_quantity(p["stock"], p["min_stock"], p["daily_usage"], p["lead_days"])
        if quantity > 0:
            result.append({"name": p["name"], "quantity": quantity})
    return result
