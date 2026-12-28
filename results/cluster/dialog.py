"""The self-organizing map under the name that saved projects know.

A project keeps the trained map of its clustering, and Python reads it back by
the name of its class. Projects of every version so far name it
``results.cluster.dialog._SOM``, and older versions look for it there too, so
this name has to stay. Everything else of the clustering window is in
:mod:`results.cluster.window`.
"""

from results.cluster.som import SelfOrganizingMap as _SOM

__all__ = ['_SOM']
