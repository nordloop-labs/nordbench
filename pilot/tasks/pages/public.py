from subject import collect

pages = {"a": {"items": [], "next": "b"}, "b": {"items": [7], "next": None}}
assert collect("a", pages.__getitem__) == [7]
