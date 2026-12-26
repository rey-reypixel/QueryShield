"""SHA-256 hashing and ECDSA P-256 signing, shared by every stage."""
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


def canonical(obj) -> bytes:
    """One byte string per value, so equal payloads always hash equally."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha256(obj) -> str:
    return hashlib.sha256(obj if isinstance(obj, bytes) else canonical(obj)).hexdigest()


class KeyHolder:
    """Holds a private key and only ever hands out signatures.

    SIMULATED: stands in for the secure enclave (117) and the TEE's sealed key
    (122). The signatures are real; the hardware isolation is not.
    """

    def __init__(self, name: str):
        self.name = name
        self.__key = ec.generate_private_key(ec.SECP256R1())
        self.public_key = self.__key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.CompressedPoint).hex()

    def sign(self, obj) -> str:
        return self.__key.sign(canonical(obj), ec.ECDSA(hashes.SHA256())).hex()


def verify(public_key: str, obj, signature: str) -> bool:
    try:
        key = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), bytes.fromhex(public_key))
        key.verify(bytes.fromhex(signature), canonical(obj), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
