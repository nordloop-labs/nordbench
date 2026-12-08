from subject import overlay

assert overlay({"logging": {"on": True}}, {"logging": {"on": False}}) == {"logging": {"on": False}}
