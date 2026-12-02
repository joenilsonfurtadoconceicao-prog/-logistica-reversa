import re
from decimal import Decimal, InvalidOperation


def normalize_key(text):
    return re.sub(r'\D', '', text or '')


def valid_key(key):
    if len(key) != 44 or not key.isdigit() or key[20:22] != '55':
        return False
    weight, total = 2, 0
    for digit in reversed(key[:43]):
        total += int(digit) * weight
        weight = 2 if weight == 9 else weight + 1
    remainder = total % 11
    check = 0 if remainder < 2 else 11 - remainder
    return check == int(key[-1])


def key_fields(key):
    if not valid_key(key):
        raise ValueError('Chave de NF-e inválida. Confira os 44 dígitos e tente novamente.')
    cnpj = key[6:20]
    return {
        'key': key,
        'number': str(int(key[25:34])),
        'series': str(int(key[22:25])),
        'issuer_cnpj': f'{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}'
    }


def money_cents(text):
    text = (text or '').strip().replace('R$', '').replace(' ', '')
    if not re.fullmatch(r'\d+(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:\.\d{1,2})?', text):
        raise ValueError('Informe um valor válido, por exemplo 1.250,50.')
    if ',' in text:
        text = text.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(?:\.\d{3})+', text):
        text = text.replace('.', '')
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise ValueError('Valor inválido.')
    if amount < 0 or amount > Decimal('999999999.99'):
        raise ValueError('Valor fora do limite permitido.')
    return int(amount.quantize(Decimal('0.01')) * 100)


def suggestions(text):
    # Sugestões conservadoras: não substituir a conferência humana.
    name, total, key = '', '', ''
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if re.search(r'VALOR\s+TOTAL\s+D[AO]\s+NOTA', line, re.I):
            segment = ' '.join(lines[i:i+3])
            amounts = re.findall(r'(?<!\d)\d{1,3}(?:\.\d{3})*,\d{2}(?!\d)', segment)
            if len(amounts) == 1:
                total = amounts[0]
        if re.search(r'NOME\s*/?\s*RAZ[ÃA]O\s+SOCIAL', line, re.I):
            preceding = ' '.join(lines[max(0, i-3):i+1])
            if re.search(r'DESTINAT[ÁA]RIO', preceding, re.I) and i+1 < len(lines):
                candidate = lines[i+1]
                if not re.search(r'ENDERE[ÇC]O|CNPJ|CPF|EMISS[ÃA]O|INSCRI', candidate, re.I):
                    name = candidate[:180]
        for match in re.finditer(r'(?<!\d)(?:\d[ \t]*){44}(?!\d)', line):
            candidate = normalize_key(match.group())
            if valid_key(candidate):
                key = candidate
    return {'customer': name, 'total': total, 'key': key}
