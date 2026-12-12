"""Compatibility aliases for provider-neutral task and host contracts."""

from satyrn_sandbox.contract import (
    FenceProviderConfig,
    HostProfile,
    NonoProviderConfig,
    ProviderConfigError,
    ProviderName,
    SandboxDeclaration,
    load_host_profile,
    load_sandbox_declaration,
)

__all__ = [
    "FenceProviderConfig",
    "HostProfile",
    "NonoProviderConfig",
    "ProviderConfigError",
    "ProviderName",
    "SandboxDeclaration",
    "load_host_profile",
    "load_sandbox_declaration",
]
