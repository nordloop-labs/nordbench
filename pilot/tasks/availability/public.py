from subject import free_slots

assert free_slots(0, 10, [(1, 8), (2, 3)]) == [(0, 1), (8, 10)]
