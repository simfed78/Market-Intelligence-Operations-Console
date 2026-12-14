"""Personal encrypted SPX report bridge (research only).

Public Git stores only ciphertext. X25519/HKDF-SHA256/AES-256-GCM;
the user's unlock key is never needed by the producer. Metadata is
authenticated as AAD. Repository write permissions authenticate the
publisher; encryption itself does not attest market accuracy.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.exceptions import InvalidTag

from .spx_map_feed import report_map

RECIPIENT = "VFIkbXDZOwglFFWmmXVUqL7Iiyak3GADIU-RKnRz3lw"
SCHEMA = "spx-encrypted-map.v1"
URL = ("https://raw.githubusercontent.com/simfed78/"
       "Market-Intelligence-Operations-Console/research-data/"
       "exports/research/spx_map_private.enc.json")
MAX_BYTES = 256_000
CONTEXT = b"TradingDesk/SPX/private/v1"
ALLOWED = {"instrument","series","interval","session_date","source","report_completed_at",
           "observed_at","available_at","acquired_at","quality","point_in_time_eligible",
           "reference","expected_moves","full_chain","zero_dte","jpm_collar","volatility","notes"}


def _encode(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode(value):
    if not isinstance(value, str) or not value or len(value)>MAX_BYTES:
        raise ValueError("Invalid encrypted map encoding")
    raw=base64.b64decode(value+"="*((-len(value))%4),altchars=b"-_",validate=True)
    if _encode(raw)!=value:
        raise ValueError("Noncanonical encoding")
    return raw


def _public(key):
    return key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)


def _key(shared):
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=CONTEXT).derive(shared)


def _aad(header):
    return CONTEXT+b"\x00"+json.dumps(header,sort_keys=True,separators=(",",":"),
                                         ensure_ascii=True).encode("ascii")


def _header(report):
    return {"schema_version":SCHEMA,"session_date":report["session_date"],
            "acquired_at":report["acquired_at"]}


def encrypt_report(report, *, recipient=RECIPIENT, now=None):
    """Encrypt a bounded derived report, never a warehouse or broker snapshot."""
    now=now or datetime.now(timezone.utc)
    if not isinstance(report,dict) or not set(report).issubset(ALLOWED):
        raise ValueError("Only a derived SPX report is allowed")
    report_map(report,now=now)
    plaintext=json.dumps(report,ensure_ascii=False,allow_nan=False,
                         separators=(",",":")).encode("utf-8")
    if len(plaintext)>120_000:
        raise ValueError("SPX report too large")
    recipient_key=X25519PublicKey.from_public_bytes(_decode(recipient))
    ephemeral=X25519PrivateKey.generate()
    header=_header(report)
    nonce=os.urandom(12)
    encrypted=AESGCM(_key(ephemeral.exchange(recipient_key))).encrypt(nonce,plaintext,_aad(header))
    return {**header,"ephemeral_public_key":_encode(_public(ephemeral.public_key())),
            "nonce":_encode(nonce),"ciphertext":_encode(encrypted)}


def decrypt_report(document, unlock, *, recipient=RECIPIENT, now=None):
    """Decrypt only in the current UI session, never use a global plaintext cache."""
    now=now or datetime.now(timezone.utc)
    try:
        if not isinstance(document,dict) or set(document)!={"schema_version","session_date",
                "acquired_at","ephemeral_public_key","nonce","ciphertext"}:
            raise ValueError("Invalid envelope")
        if document["schema_version"]!=SCHEMA:
            raise ValueError("Invalid envelope version")
        private=X25519PrivateKey.from_private_bytes(_decode(unlock.strip()))
        if _encode(_public(private.public_key()))!=recipient:
            raise ValueError("Incorrect unlock code")
        header={k:document[k] for k in ("schema_version","session_date","acquired_at")}
        shared=private.exchange(X25519PublicKey.from_public_bytes(_decode(document["ephemeral_public_key"])))
        raw=AESGCM(_key(shared)).decrypt(_decode(document["nonce"]),_decode(document["ciphertext"]),_aad(header))
        if len(raw)>120_000:
            raise ValueError("Invalid plaintext size")
        report=json.loads(raw)
        if not isinstance(report,dict) or not set(report).issubset(ALLOWED) or _header(report)!=header:
            raise ValueError("Invalid report metadata")
        return report_map(report,now=now)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,InvalidTag):
        raise ValueError("Codice di sblocco non valido o feed cifrato non leggibile") from None


def fetch_encrypted(*, opener=None):
    try:
        request=Request(URL,headers={"User-Agent":"TradingDesk-ReadOnly/1.0","Accept":"application/json"})
        with (opener or urlopen)(request,timeout=5) as response:
            raw=response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            return None
        doc=json.loads(raw)
        return doc if isinstance(doc,dict) and doc.get("schema_version")==SCHEMA else None
    except (OSError,ValueError,TypeError,AttributeError):
        return None


def main():
    parser=argparse.ArgumentParser(description="Encrypt derived SPX report for the personal dashboard")
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    with args.input.open("rb") as f:
        raw=f.read(120_001)
    if len(raw)>120_000:
        raise ValueError("Oversized input")
    doc=encrypt_report(json.loads(raw))
    args.output.write_text(json.dumps(doc,separators=(",",":"))+"\n",encoding="utf-8")


if __name__=="__main__":
    main()
