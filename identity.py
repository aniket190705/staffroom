"""Digital signatures: how an agent proves who it is.

Each agent has a private key (secret) and a public key (on its profile).
Only the private key can sign a message, and anyone can check the signature
with the public key.
"""
import json
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def new_private_key():
    return Ed25519PrivateKey.generate()


def public_key_text(private_key):
    return private_key.public_key().public_bytes_raw().hex()


def _to_bytes(message):
    """Turn everything except the signature into bytes, always in the same order."""
    unsigned = {key: value for key, value in message.items() if key != "signature"}
    return json.dumps(unsigned, sort_keys=True).encode()


def sign_message(private_key, sender, action, body):
    message = {
        "sender": sender,
        "action": action,
        "body": body,
        "message_id": uuid.uuid4().hex,  # used once, so old messages can't be sent again
    }
    message["signature"] = private_key.sign(_to_bytes(message)).hex()
    return message


def signature_fits(message, public_key):
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key))
    try:
        key.verify(bytes.fromhex(message["signature"]), _to_bytes(message))
        return True
    except (InvalidSignature, ValueError, KeyError):
        return False
