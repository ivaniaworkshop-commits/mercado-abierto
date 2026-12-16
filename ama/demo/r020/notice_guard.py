"""Exact fixed notice oracle; no raw/normalized/partial echo can satisfy equality."""
FIELD_LABEL = {'title':'título','story':'historia','note_p1':'nota pública','note_p2':'nota pública'}
CATEGORY_LABEL = {'email':'correo electrónico','telephone':'teléfono','curp':'CURP'}
def expected_notice(field, category):
    return 'Publicación bloqueada: revisa '+FIELD_LABEL[field]+'; posible '+CATEGORY_LABEL[category]+'. El borrador se conserva.'
def valid_notice(msg, field, category):
    return msg == expected_notice(field, category)
