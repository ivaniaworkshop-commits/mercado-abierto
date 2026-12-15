"""Read-only guest checkout review. No order, reservation, or payment side effects."""
import re

MAX_LINES = 50
MAX_QUANTITY = 1_000_000_000
MAX_MINOR = 100_000_000


def review(items, products):
    """Return current merchandise subtotal or reject the entire review."""
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINES:
        raise ValueError('CART_SIZE')
    seen = set()
    lines = []
    subtotal = 0
    for item in items:
        ident, quantity = item['id'], item['quantity_milli']
        if not isinstance(ident, str) or not re.fullmatch(r'[0-9a-f]{32}', ident) or ident in seen:
            raise ValueError('CART_ID')
        seen.add(ident)
        if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
            raise ValueError('QUANTITY')
        product = products.get(ident)
        if product is None:
            raise ValueError('UNAVAILABLE')
        unit, stock, price = product['unit'], product['stock_milli'], product['price_minor']
        if unit not in ('piece', 'service', 'kg', 'meter') or type(stock) is not int or type(price) is not int or not 1 <= price <= MAX_MINOR:
            raise ValueError('PRODUCT_INVALID')
        if unit in ('piece', 'service') and quantity % 1000:
            raise ValueError('UNIT')
        if quantity > stock:
            raise ValueError('STOCK')
        line_minor = (quantity * price + 500) // 1000
        if line_minor < 1 or subtotal + line_minor > MAX_MINOR:
            raise ValueError('AMOUNT')
        subtotal += line_minor
        lines.append({'id': ident, 'name': product['name'], 'unit': unit,
                      'quantity_milli': quantity, 'unit_price_minor': price, 'line_minor': line_minor})
    return {'status': 'REVIEW_ONLY', 'currency': 'MXN', 'lines': lines,
            'subtotal_minor': subtotal, 'delivery_minor': None, 'total_minor': None,
            'order_created': False, 'stock_reserved': False, 'payment_authorized': False}
