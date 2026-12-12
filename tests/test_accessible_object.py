"""Tests for AccessibleObject: its spoken description and its object tree."""

import pytest

from soundstage_games.accessible_object import AccessibleObject


def menu_with(*names):
    menu = AccessibleObject("Main", "menu")
    for name in names:
        menu.add_child(AccessibleObject(name, "menu item"))
    return menu


# ---------- spoken description ----------


def test_description_joins_the_parts_with_capitals():
    checkbox = AccessibleObject("play music", "checkbox", "checked")
    assert checkbox.spoken_description == "Play music. Checkbox. Checked"


def test_description_keeps_capitals_after_the_first_letter():
    button = AccessibleObject("OK", "button")
    assert button.spoken_description == "OK. Button"


def test_description_includes_the_position_in_the_parent():
    menu = menu_with("Start Game", "Options", "Quit")
    assert menu.children[1].spoken_description == "Options. Menu item. Two of three"


def test_traits_must_be_strings():
    with pytest.raises(TypeError, match="name must be str"):
        AccessibleObject(42, "button")


# ---------- the tree ----------


def test_new_objects_have_no_parent_or_children():
    button = AccessibleObject("OK", "button")
    assert button.parent is None
    assert button.children == ()
    assert button.descriptive_position == ""


def test_children_keep_the_order_they_were_added_in():
    menu = menu_with("Start Game", "Options", "Quit")
    assert [child.name for child in menu.children] == ["Start Game", "Options", "Quit"]


def test_add_child_sets_the_parent_and_returns_the_child():
    menu = AccessibleObject("Main", "menu")
    item = AccessibleObject("Quit", "menu item")
    assert menu.add_child(item) is item
    assert item.parent is menu


def test_positions_count_from_one():
    menu = menu_with("Start Game", "Options", "Quit")
    positions = [child.descriptive_position for child in menu.children]
    assert positions == ["one of three", "two of three", "three of three"]


def test_positions_update_when_children_change():
    menu = menu_with("Start Game", "Options", "Quit")
    _start, options, quit_item = menu.children
    menu.remove_child(options)
    assert quit_item.descriptive_position == "two of two"
    assert options.parent is None
    assert options.descriptive_position == ""


def test_children_cant_be_changed_directly():
    menu = menu_with("Start Game")
    with pytest.raises(AttributeError):
        menu.children.append(AccessibleObject("Quit", "menu item"))


def test_adding_a_child_moves_it_from_its_old_parent():
    first = menu_with("Start Game", "Quit")
    second = AccessibleObject("Other", "menu")
    quit_item = first.children[1]
    second.add_child(quit_item)
    assert quit_item.parent is second
    assert [child.name for child in first.children] == ["Start Game"]
    assert quit_item.descriptive_position == "one of one"


def test_only_accessible_objects_can_be_children():
    menu = AccessibleObject("Main", "menu")
    with pytest.raises(TypeError, match="not str"):
        menu.add_child("Quit")


def test_an_object_cant_be_its_own_child():
    menu = AccessibleObject("Main", "menu")
    with pytest.raises(ValueError, match="can't be inside itself"):
        menu.add_child(menu)


def test_an_object_cant_go_inside_its_own_child():
    menu = AccessibleObject("Main", "menu")
    submenu = menu.add_child(AccessibleObject("Options", "menu"))
    with pytest.raises(ValueError, match="can't be inside itself"):
        submenu.add_child(menu)


def test_removing_something_that_isnt_a_child_is_an_error():
    menu = AccessibleObject("Main", "menu")
    stranger = AccessibleObject("Stranger", "button")
    with pytest.raises(ValueError, match="isn't a child of Main"):
        menu.remove_child(stranger)


def test_ancestors_go_from_the_parent_up_to_the_top():
    dialog = AccessibleObject("Settings", "dialog")
    group = dialog.add_child(AccessibleObject("Audio", "group"))
    slider = group.add_child(AccessibleObject("Volume", "slider", "50 percent"))
    assert slider.ancestors == [group, dialog]
    assert dialog.ancestors == []
