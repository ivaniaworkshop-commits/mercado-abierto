"""Reproducible deterministic checks; no external services or real transactions."""
from guest_review_r004 import review

A = 'a' * 32
B = 'b' * 32
p = {A: dict(name='A', unit='piece', stock_milli=2000, price_minor=1296),
     B: dict(name='B', unit='kg', stock_milli=2000, price_minor=101)}


def item(id=A, q=1000):
    return dict(id=id, quantity_milli=q)


def reject(items, products, code):
    try:
        review(items, products)
    except ValueError as error:
        return str(error) == code
    return False


def main():
    r = review([item(), item(B, 500)], p)
    cases = {
        'subtotal': r['subtotal_minor'] == 1347,
        'no payment or order': not any(r[k] for k in ('order_created', 'stock_reserved', 'payment_authorized')),
        'unknown delivery': r['total_minor'] is None and r['delivery_minor'] is None,
        'empty': reject([], p, 'CART_SIZE'),
        'duplicate': reject([item(), item()], p, 'CART_ID'),
        'bad id': reject([item('bad')], p, 'CART_ID'),
        'zero': reject([item(q=0)], p, 'QUANTITY'),
        'bool': reject([item(q=True)], p, 'QUANTITY'),
        'fraction piece': reject([item(q=500)], p, 'UNIT'),
        'stock': reject([item(q=3000)], p, 'STOCK'),
        'withdrawn': reject([item()], {}, 'UNAVAILABLE'),
        'zero round': reject([item(B, 1)], p, 'AMOUNT'),
        'limit': reject([item(q=2000)], {A: {**p[A], 'price_minor': 100000000}}, 'AMOUNT'),
        'bad price': reject([item()], {A: {**p[A], 'price_minor': 0}}, 'PRODUCT_INVALID'),
        'line count': reject([item()] * 51, p, 'CART_SIZE'),
        'qty max': reject([item(q=1000000001)], p, 'QUANTITY'),
    }
    for name, passed in cases.items():
        print(name, 'PASS' if passed else 'FAIL')
    assert all(cases.values())
    print('PASS', len(cases), '/', len(cases))


if __name__ == '__main__':
    main()
