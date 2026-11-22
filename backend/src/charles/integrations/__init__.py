"""Clients of what lives outside Charles: provider CLIs (gh, glab, ntn), agent CLIs, git.

The provider adapter contract, its registry, the CLI runner and its rate limits sit at this level; each
provider, the agent CLIs and git have their own package. No DDD patterns: domain types come in, never
services, repositories or views (``lint-imports``).
"""
