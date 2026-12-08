from itertools import product
from subject import free_slots

intervals = [(-3, 1), (1, 4), (0, 5), (3, 6), (2, 2), (5, 9), (8, 9)]
for busy in product(intervals, repeat=3):
    free = [x for x in range(6) if all(not (a <= x < b) for a, b in busy)]
    expected = []
    for x in free:
        if expected and expected[-1][1] == x:
            expected[-1] = (expected[-1][0], x + 1)
        else:
            expected.append((x, x + 1))
    assert free_slots(0, 6, busy) == expected
assert free_slots(1, 1, []) == []
