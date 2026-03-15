from __future__ import annotations

import base64
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("ascii"))


def encode_token(payload: dict[str, Any], private_key_pem: str) -> str:
    header = {"alg": "EdDSA", "typ": "DGL1"}
    signing_input = ".".join(
        [
            _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")),
            _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")),
        ]
    )
    private_key = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError("private key must be Ed25519")
    signature = private_key.sign(signing_input.encode("utf-8"))
    return f"{signing_input}.{_b64url_encode(signature)}"


def decode_token(token: str) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("invalid token format")
    header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    signature = _b64url_decode(parts[2])
    return header, payload, signature


def verify_token(token: str, public_key_pem: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("invalid token format")
    signing_input = ".".join(parts[:2]).encode("utf-8")
    header, payload, signature = decode_token(token)
    if header.get("alg") != "EdDSA":
        raise ValueError("unsupported token algorithm")
    public_key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    if not isinstance(public_key, Ed25519PublicKey):
        raise TypeError("public key must be Ed25519")
    try:
        public_key.verify(signature, signing_input)
    except InvalidSignature as exc:
        raise ValueError("invalid token signature") from exc
    return payload
