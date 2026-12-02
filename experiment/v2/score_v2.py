"""v2 grading rules (fixed before any v2 model run). Pure standard library.

Math (direct)   : whole output must be one number; Decimal equality (unchanged from v1).
Math (reasoning): last non-empty line must be `FINAL: <number>` (ASCII or full-width colon,
                  optional surrounding ** bold). Nothing else is searched.
Choice          : whole output, stripped, upper-cased, must equal the letter (unchanged).
JSON            : layered metrics, see grade_json().
"""
from decimal import Decimal, InvalidOperation
import json
import re

NUMBER = r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)'
FINAL = re.compile(r'^\s*(?P<bold>\*\*)?\s*FINAL\s*[:：]\s*(?P<number>' + NUMBER
                   + r')\s*(?(bold)\*\*)\s*$', re.I)
FENCE = re.compile(r'^\s*```[A-Za-z]*[ \t]*\n(.*?)\n?```\s*$', re.S)


def _dup(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError('duplicate key')
        out[k] = v
    return out


def _const(v):
    raise ValueError('bad constant')


def parse_strict(text):
    return json.loads(text, object_pairs_hook=_dup, parse_float=Decimal, parse_constant=_const)


def num_equal(text, answer):
    try:
        return Decimal(text) == Decimal(answer)
    except InvalidOperation:
        return False


def grade_math_direct(output, answer):
    clean = output.strip()
    return int(bool(re.fullmatch(NUMBER, clean)) and num_equal(clean, answer))


def grade_math_reason(output, answer):
    lines = [l for l in output.strip().splitlines() if l.strip()]
    m = FINAL.match(lines[-1]) if lines else None
    return (int(bool(m) and num_equal(m.group('number'), answer)), int(bool(m)))


def grade_choice(output, answer):
    return int(output.strip().upper() == answer)


def is_number(v):
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)


def type_ok(value, spec):
    if isinstance(spec, dict):
        return isinstance(value, dict) and set(value) == set(spec) and all(type_ok(value[k], spec[k]) for k in spec)
    options = spec.split('|')
    for s in options:
        if s == 'null' and value is None: return True
        if s == 'string' and isinstance(value, str): return True
        if s == 'boolean' and isinstance(value, bool): return True
        if s == 'number' and is_number(value): return True
        # integer: an int, or a float with an integral value (e.g. 3.0); never a bool
        if s == 'integer' and is_number(value) and value == Decimal(str(value)).to_integral_value(): return True
        if s.startswith('array<') and isinstance(value, list):
            return all(type_ok(x, s[6:-1]) for x in value)
    return False


def value_equal(got, want):
    """Typed equality: numbers by value, bool never equals a number, recursive for containers."""
    if isinstance(want, bool) or isinstance(got, bool):
        return type(got) is type(want) and got == want
    if is_number(want):
        return is_number(got) and Decimal(str(got)) == Decimal(str(want))
    if isinstance(want, dict):
        return isinstance(got, dict) and set(got) == set(want) and all(value_equal(got[k], want[k]) for k in want)
    if isinstance(want, list):
        return isinstance(got, list) and len(got) == len(want) and all(value_equal(a, b) for a, b in zip(got, want))
    return got == want and type(got) is type(want)


def grade_json(output, answer, schema):
    """Return layered metrics. Denominator for every metric is all items (failures count as 0)."""
    res = dict(raw_parse=0, fenced=0, tolerant_parse=0, root_object=0, schema_ok=0,
               field_acc=0.0, exact_strict=0, exact_tolerant=0)
    text = output.strip()
    strict_ok = False
    try:
        parsed = parse_strict(text)
        strict_ok = True
        res['raw_parse'] = 1
    except ValueError:
        m = FENCE.match(text)
        if not m:
            return res
        res['fenced'] = 1
        try:
            parsed = parse_strict(m.group(1).strip())
        except ValueError:
            return res
    res['tolerant_parse'] = 1
    if not isinstance(parsed, dict):
        return res
    res['root_object'] = 1
    res['schema_ok'] = int(type_ok(parsed, schema))
    res['field_acc'] = sum(k in parsed and value_equal(parsed[k], v) for k, v in answer.items()) / len(answer)
    exact = int(value_equal(parsed, answer))
    res['exact_tolerant'] = exact
    res['exact_strict'] = exact if strict_ok else 0
    return res


if __name__ == '__main__':
    s = {'amount': 'number', 'paid': 'boolean', 'qty': 'integer'}
    a = {'amount': 125, 'paid': True, 'qty': 2}
    assert grade_json('{"amount":125.0,"paid":true,"qty":2.0}', a, s)['exact_strict'] == 1
    assert grade_json('{"amount":125,"paid":1,"qty":2}', a, s)['exact_strict'] == 0
    r = grade_json('```json\n{"amount":125,"paid":true,"qty":2}\n```', a, s)
    assert (r['raw_parse'], r['fenced'], r['exact_tolerant'], r['exact_strict']) == (0, 1, 1, 0)
    r = grade_json('```json\n[{"amount":125,"paid":true,"qty":2}]\n```', a, s)
    assert (r['tolerant_parse'], r['root_object']) == (1, 0)
    assert grade_json('{"amount":125,"paid":true,"qty":2,"x":1}', a, s)['schema_ok'] == 0
    assert grade_json('{"amount":125,"paid":true,"qty":2.5}', a, s)['schema_ok'] == 0
    assert grade_math_reason('3x=45\nx=15\nFINAL: 15', '15') == (1, 1)
    assert grade_math_reason('**FINAL：15**', '15') == (1, 1)
    assert grade_math_reason('**FINAL: 15', '15') == (0, 0)
    assert grade_math_reason('FINAL: 15**', '15') == (0, 0)
    assert grade_json('```json\nnull\n```', a, s)['tolerant_parse'] == 1
    assert not grade_json('{"x":1.00000000000000000001}', {'x': 1}, {'x': 'integer'})['exact_strict']
    assert grade_math_reason('答案是 15', '15') == (0, 0)
    assert grade_math_reason('FINAL: 15\n所以是 15', '15') == (0, 0)
    assert grade_math_direct(' 0.375\n', '0.375') == 1
    print('score_v2 self-test OK')
