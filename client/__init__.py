"""
Client package for Evolution API WhatsApp gateway.
"""

from .whatsapp_client import WhatsAppClient, sanitize_brazilian_number

__all__ = ["WhatsAppClient", "sanitize_brazilian_number"]
