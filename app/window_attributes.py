"""Attributes of the main window whose values now belong to another object.

Code written before the split still reads and sets them on the window, and so
do the projects and the undo steps.
"""
from __future__ import annotations


def forward_attributes(owner, names, convert=None):
    """Class decorator: attributes that read and write those of an object the class holds.

    Args:
        owner (str): Attribute of the class that holds the object.
        names (dict[str, str]): Old name of each attribute, and its name in the object.
        convert (dict[str, callable] | None): By old name, what to do with a new
            value before it is stored.

    Returns:
        callable: The decorator.
    """
    def forwarded(name, field):
        change = (convert or {}).get(name)

        def fget(obj):
            return getattr(getattr(obj, owner), field)

        def fset(obj, value):
            setattr(getattr(obj, owner), field, value if change is None else change(value))

        return property(fget, fset, doc=f"``{owner}.{field}``.")

    def decorator(cls):
        for name, field in names.items():
            setattr(cls, name, forwarded(name, field))
        return cls

    return decorator
