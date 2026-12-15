from subject import overlay

a = {"nested": {"keep": [1], "clear": [2]}, "count": 10}
b = {"nested": {"clear": [], "added": [3]}, "count": 0, "name": "", "extra": None}
result = overlay(a, b)
assert result == {"nested": {"keep": [1], "clear": [], "added": [3]}, "count": 0, "name": "", "extra": None}
result["nested"]["keep"].append(4)
result["nested"]["added"].append(4)
assert a["nested"]["keep"] == [1] and b["nested"]["added"] == [3]
assert overlay({"x": 1}, {"x": {}}) == {"x": {}}
