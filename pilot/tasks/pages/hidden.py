from subject import collect

pages = {"s": {"items": [], "next": ""}, "": {"items": [2, 2], "next": 0},
         0: {"items": [1], "next": None}}
assert collect("s", pages.__getitem__) == [2, 2, 1]
assert collect(None, {}.__getitem__) == []
try:
    collect("loop", lambda key: {"items": [], "next": key})
except ValueError:
    pass
else:
    raise AssertionError("cycle accepted")
