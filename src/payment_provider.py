"""A stand-in for the external Payment Provider. No money moves and nothing leaves this computer.

The real provider would be called over HTTPS and would report the result to POST /payment-results.
Here you play its role yourself: with curl, or in a test.
"""
import uuid


class ProviderUnavailable(Exception):
    """The Payment Provider does not answer."""


def create_payment(amount):
    """Asks for a payment page. Returns the provider's reference and the address of the page."""
    reference = f"pay-{uuid.uuid4().hex[:12]}"
    return reference, f"https://payments.example/{reference}"


def refund(reference):
    """Gives the whole amount back. Repeating it for the same reference changes nothing."""
