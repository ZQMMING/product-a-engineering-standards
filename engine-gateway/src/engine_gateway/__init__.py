"""Shared engine gateway for Product A / Product B.

Single process that owns every dependency on the frozen metaphysics engines.
Products never import engines directly; they speak JSON to this service.
"""

__version__ = "0.1.0"
GATEWAY_VERSION = __version__
