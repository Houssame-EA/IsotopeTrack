"""Insights: findings in the particle data, each with the plot that shows it.

The files, in the order of a search:

``canvas_nodes``, ``scope``, ``replicates``
    Which samples or clusters are searched, and which samples are replicates.
``context``
    Their particles as columns, shared by all searches.
``searches``
    One file for each kind of search. A search gets the context and returns
    findings (``suggestion``).
``search``
    The list of all searches, their order, and which findings are shown.
    ``worker`` runs it in the background.
``robustness``
    Whether a finding holds in each replicate and is more than chance.
``figures``
    The explained figure of a finding, with the numbers of ``evidence``;
    ``explain`` has the text behind "Show details".
``panel``
    What is seen beside the results canvas.
"""
