"""AX-01 integration for AXIOM Studio (STUDIO-002): optional, local, supervised.

Nothing in this package imports MLX. The model runs in a separate worker process, started from a
separately installed *model pack* (``manifest``), supervised and bounded by ``client`` and ``resources``,
and reached through the allow-listed protocol ``axiom.ax01-worker/1``. ``provider`` joins it to the
Guard's request contexts. The Core, the Guard and the manual and Rules modes never depend on it.
"""

WORKER_PROTOCOL = "axiom.ax01-worker/1"
PACK_SCHEMA = "axiom.ax01-pack/1"
REGISTRY_SCHEMA = "axiom.ax01-registry/1"
INSTALLED_SCHEMA = "axiom.ax01-installed/1"
