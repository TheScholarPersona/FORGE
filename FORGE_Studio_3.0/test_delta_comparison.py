"""Compare exact patches against the original canonical-JSON diff algorithm."""
import copy
import random
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import delta_sync as delta


def legacy_diff(a, b, p=()):
    if delta.equal(a, b):
        return []
    if type(a) == type(b) == dict:
        return ([{'op':'del', 'path':[*p,k]} for k in sorted(a.keys()-b.keys())]
            + [{'op':'set', 'path':[*p,k], 'value':b[k]} for k in sorted(b.keys()-a.keys())]
            + [op for k in sorted(a.keys()&b.keys()) for op in legacy_diff(a[k], b[k], (*p,k))])
    if type(a) == type(b) == list:
        def identity(x, y):
            return delta.equal(x, y) or (isinstance(x, dict) and isinstance(y, dict)
                and isinstance(x.get('id'), str) and x.get('id') == y.get('id'))
        i = j = 0
        while i < min(len(a), len(b)) and identity(a[i], b[i]):
            i += 1
        while j < min(len(a), len(b))-i and identity(a[len(a)-1-j], b[len(b)-1-j]):
            j += 1
        out = [op for k in range(i) for op in legacy_diff(a[k], b[k], (*p,k))]
        if len(a)-i-j or len(b)-i-j:
            out.append(dict(op='splice', path=list(p), index=i, count=len(a)-i-j, items=b[i:len(b)-j]))
        for k in range(len(b)-j, len(b)):
            out += legacy_diff(a[len(a)-len(b)+k], b[k], (*p,k))
        return out
    return [dict(op='set', path=list(p), value=b)]


class DeltaComparisonTests(unittest.TestCase):
    def compare(self, a, b):
        before = delta.encode([a, b])
        actual = delta.diff(a, b)
        # Canonical strings also catch Python's True == 1 and 0.0 == -0.0 traps.
        self.assertEqual(delta.encode(actual), delta.encode(legacy_diff(a, b)))
        self.assertEqual(delta.encode(delta.apply(a, actual)), delta.encode(b))
        self.assertEqual(delta.encode([a, b]), before)

    def test_scalar_types_in_nested_cells(self):
        values = [None, False, True, 0, 1, -1, 0.0, -0.0, 1.0, 1e100, '', 'Ä😀', [], {}]
        for a in values:
            for b in values:
                self.compare({'cells':[{'id':'r', 'v':a}]}, {'cells':[{'id':'r', 'v':b}]})

    def test_reordering_insert_delete_and_duplicate_identities(self):
        base = [{'id':str(i), 'v':i} for i in range(12)]
        for i in range(12):
            for length in (0, 1, 3):
                target = copy.deepcopy(base)
                target[i:i+length] = [{'id':'new', 'v':False}]
                self.compare(base, target)
                self.compare(base, list(reversed(target)))
        self.compare([{'id':'same','v':1},{'id':'same','v':2}], [{'id':'same','v':True}])

    def test_key_order_and_prefixed_path(self):
        self.compare({'a':{'x':1,'y':2},'b':0}, {'b':1,'a':{'y':2,'x':1}})
        self.assertEqual(delta.diff({'v':1}, {'v':True}, ('prefix',)), legacy_diff({'v':1}, {'v':True}, ('prefix',)))

    def test_random_json_trees(self):
        rng = random.Random(20261129)
        def tree(depth=0):
            kind = rng.randrange(5 if depth < 3 else 3)
            if kind == 0:
                return rng.choice([None, True, False, 0, 1, 1.0, -0.0, 0.0])
            if kind == 1:
                return rng.choice(['', 'Äpfel', '😀', 'text'])
            if kind == 2:
                return rng.randint(-100, 100)
            if kind == 3:
                return [tree(depth+1) for _ in range(rng.randrange(5))]
            return {str(i):tree(depth+1) for i in range(rng.randrange(5))}
        for _ in range(500):
            a, b = tree(), tree()
            self.compare(a, b)
            self.compare(a, copy.deepcopy(a))

    def test_invalid_json_still_rejected(self):
        for invalid in (float('nan'), float('inf'), -float('inf'), object()):
            for a, b in (({'changed':0, 'nested':[invalid]}, {'changed':1}),
                         ({'changed':0}, {'changed':1, 'nested':[invalid]})):
                with self.assertRaises((ValueError, TypeError)):
                    delta.diff(a, b)
        cyclic = []
        cyclic.append(cyclic)
        with self.assertRaises(ValueError):
            delta.diff(cyclic, [])

    def test_only_root_validation_serializes(self):
        a = {'records':[{'id':str(i), 'v':'Ä'*100} for i in range(1000)]}
        b = copy.deepcopy(a)
        b['records'][-1]['v'] = 'changed'
        with patch.object(delta, 'encode', wraps=delta.encode) as encoding:
            result = delta.diff(a, b)
        self.assertEqual(encoding.call_count, 2)
        self.assertEqual(len(result), 1)

    def test_cache_is_not_retained_between_calls_or_threads(self):
        a = {'records':[{'id':'r', 'v':1}]}
        b = copy.deepcopy(a)
        self.assertEqual(delta.diff(a, b), [])
        b['records'][0]['v'] = True
        self.compare(a, b)
        b['records'][0]['v'] = 1
        self.assertEqual(delta.diff(a, b), [])
        with ThreadPoolExecutor(max_workers=4) as pool:
            actual = list(pool.map(lambda i:delta.diff(a, {'records':[{'id':'r','v':i}]}), range(40)))
        expected = [legacy_diff(a, {'records':[{'id':'r','v':i}]}) for i in range(40)]
        self.assertEqual(delta.encode(actual), delta.encode(expected))


if __name__ == '__main__':
    unittest.main()
