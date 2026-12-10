# Types for handbacks.py, which is untyped, so that code under the strict
# check of .agents/pyrightconfig.json can import it. Declare a name here when
# such code imports it.

def forget_scripts(texts: list[str], scripts: set[str]) -> None: ...
