"""Tests for the code fingerprints that keep cached sounds fresh, even in built apps."""

import importlib.machinery
import types

from soundstage_games import cache, reverb, synth
from soundstage_games.cache import compiled_text, module_code, recipe_fingerprint
from soundstage_games.reverb_loader import _code_fingerprint


def compiled(source, filename="game.py"):
    return compile(source, filename, "exec")


def function_code(source, name="recipe", filename="game.py"):
    # The module's compiled code holds each function's code as a constant.
    for constant in compiled(source, filename).co_consts:
        if isinstance(constant, types.CodeType) and constant.co_name == name:
            return constant
    raise LookupError(name)


RECIPE = "def recipe(synth, seed):\n    return synth.tone(440, 0.5)\n"


class FakeLoader:
    """Stands in for a built app's loader, which has compiled code but no source."""

    def __init__(self, code):
        self.code = code

    def get_code(self, name):
        if isinstance(self.code, Exception):
            raise self.code
        return self.code


def sourceless_module(code):
    module = types.ModuleType("built_game_sounds")
    module.__spec__ = importlib.machinery.ModuleSpec(
        "built_game_sounds", FakeLoader(code)
    )
    return module


# ---------- compiled_text ----------


def test_the_same_code_gives_the_same_text():
    assert compiled_text(compiled(RECIPE)) == compiled_text(compiled(RECIPE))


def test_changing_a_number_changes_the_text():
    louder = RECIPE.replace("440", "880")
    assert compiled_text(compiled(RECIPE)) != compiled_text(compiled(louder))


def test_changing_a_name_changes_the_text():
    renamed = RECIPE.replace("tone", "sweep")
    assert compiled_text(compiled(RECIPE)) != compiled_text(compiled(renamed))


def test_changing_a_text_constant_changes_the_text():
    first = compiled('x = "rain"\n')
    second = compiled('x = "snow"\n')
    assert compiled_text(first) != compiled_text(second)


def test_the_file_path_is_left_out():
    # A one-file app unpacks to a new folder every launch.
    first = compiled(RECIPE, "/tmp/_MEI111/game.py")
    second = compiled(RECIPE, "/tmp/_MEI222/game.py")
    assert compiled_text(first) == compiled_text(second)


def test_line_numbers_are_left_out():
    moved = "\n\n\n" + RECIPE
    assert compiled_text(compiled(RECIPE)) == compiled_text(compiled(moved))


def test_functions_inside_functions_count():
    outer = "def outer():\n    def inner():\n        return {}\n    return inner\n"
    first = function_code(outer.format(1), "outer")
    second = function_code(outer.format(2), "outer")
    assert compiled_text(first) != compiled_text(second)


def test_sets_come_out_sorted():
    assert cache._constant_text(frozenset({"b", "c", "a"})) == "{'a','b','c'}"


def test_a_set_in_code_gives_the_same_text_every_time():
    source = "def check(x):\n    return x in {'rain', 'snow', 'wind', 'fog'}\n"
    first = function_code(source, "check")
    second = function_code(source, "check")
    assert compiled_text(first) == compiled_text(second)


def test_tuples_of_constants_are_written_out():
    assert cache._constant_text((1, "a", (2.5, None))) == "(1,'a',(2.5,None))"


def test_compiled_text_is_text():
    assert isinstance(compiled_text(compiled(RECIPE)), str)


# ---------- module_code ----------


def test_module_code_reads_source_when_there_is_some():
    assert module_code(synth) == cache._source_of(synth)


def test_module_code_falls_back_to_compiled_code():
    code = compiled(RECIPE)
    assert module_code(sourceless_module(code)) == compiled_text(code)


def test_module_code_changes_with_compiled_code():
    first = module_code(sourceless_module(compiled(RECIPE)))
    second = module_code(sourceless_module(compiled(RECIPE.replace("440", "220"))))
    assert first != second


def test_module_code_is_none_without_a_loader():
    module = types.ModuleType("nowhere")
    assert module_code(module) is None


def test_module_code_is_none_when_the_loader_has_no_code():
    assert module_code(sourceless_module(None)) is None


def test_module_code_is_none_when_the_loader_fails():
    assert module_code(sourceless_module(ImportError("gone"))) is None
    assert module_code(sourceless_module(OSError("unreadable"))) is None


# ---------- recipe_fingerprint ----------


def recipe_in_starting_script(number=440):
    # Like a recipe in a built app's starting script: no module code to read.
    code = function_code(RECIPE.replace("440", str(number)))
    return types.FunctionType(code, {"__name__": "__main__"})


def without_main_module_code(monkeypatch):
    real = cache.module_code

    def fake(module):
        if module.__name__ == "__main__":
            return None
        return real(module)

    monkeypatch.setattr(cache, "module_code", fake)


def test_a_starting_script_recipe_uses_its_own_compiled_code(monkeypatch):
    without_main_module_code(monkeypatch)
    recipe = recipe_in_starting_script()
    fingerprint = recipe_fingerprint(recipe)
    assert fingerprint is not None
    assert compiled_text(recipe.__code__) in fingerprint


def test_a_starting_script_recipe_changes_with_its_code(monkeypatch):
    without_main_module_code(monkeypatch)
    first = recipe_fingerprint(recipe_in_starting_script(440))
    second = recipe_fingerprint(recipe_in_starting_script(660))
    assert first != second


def test_no_fingerprint_without_the_synths_code(monkeypatch):
    real = cache.module_code

    def fake(module):
        return None if module is synth else real(module)

    monkeypatch.setattr(cache, "module_code", fake)
    assert recipe_fingerprint(recipe_in_starting_script()) is None


def test_no_fingerprint_without_the_reverbs_code(monkeypatch):
    real = cache.module_code

    def fake(module):
        return None if module is reverb else real(module)

    monkeypatch.setattr(cache, "module_code", fake)
    assert recipe_fingerprint(recipe_in_starting_script()) is None


# ---------- the reverb loader's fingerprint ----------


def test_the_echo_fingerprint_is_steady():
    assert _code_fingerprint() == _code_fingerprint()


def test_the_echo_fingerprint_follows_the_reverb_code(monkeypatch):
    before = _code_fingerprint()
    real = cache.module_code

    def changed(module):
        text = real(module)
        return text + "# changed" if module is reverb else text

    monkeypatch.setattr("soundstage_games.reverb_loader.module_code", changed)
    assert _code_fingerprint() != before
