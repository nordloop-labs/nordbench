def free_slots(start, stop, busy):
    """Return maximal free intervals in a half-open planning window."""
    slots = []
    cursor = start
    for left, right in sorted(busy):
        left, right = max(left, start), min(right, stop)
        if left >= right:
            continue
        if cursor < left:
            slots.append((cursor, left))
        cursor = right
    if cursor < stop:
        slots.append((cursor, stop))
    return slots
