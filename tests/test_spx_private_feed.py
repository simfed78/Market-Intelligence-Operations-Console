"""Encryption regression with synthetic report and ephemeral test keys."""
from datetime import datetime, timezone
from io import BytesIO
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives import serialization
from src.intelligence.spx_private_feed import _encode, encrypt_report, decrypt_report, fetch_encrypted

NOW=datetime(2026,12,13,20,tzinfo=timezone.utc)

def keys():
    k=X25519PrivateKey.generate()
    private=k.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
    public=k.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
    return _encode(private),_encode(public)

def report():
    return {"instrument":"SPX","series":"PREMARKET_MAP","session_date":"2026-12-11",
            "source":"Synthetic test only","observed_at":None,"available_at":None,
            "acquired_at":"2026-12-11T22:16:00Z","quality":"UNVERIFIED",
            "expected_moves":[{"period":"DEM","low":5800,"high":6000,"anchor":5900}],
            "full_chain":[{"source":"Fixture","gamma_flip":5900,"net_gex_usd_billions":-2.0}],
            "volatility":{"vix":20,"observation_date":"2026-12-10"}}

def test_encrypted_unverified_report_roundtrip():
    unlock,pub=keys()
    doc=encrypt_report(report(),recipient=pub,now=NOW)
    assert "expected_moves" not in doc and "Synthetic test only" not in json.dumps(doc)
    assert unlock not in json.dumps(doc)
    result=decrypt_report(doc,unlock,recipient=pub,now=NOW)
    assert result["quality"]=="UNVERIFIED" and result["available"] is None
    assert {r["Livello"]:r["SPX"] for r in result["levels"]}["DEM HIGH"]==6000
    assert any(r["Indicatore"]=="VIX" for r in result["context"])

def test_wrong_key_and_tampered_header_fail_closed():
    unlock,pub=keys()
    doc=encrypt_report(report(),recipient=pub,now=NOW)
    wrong,_=keys()
    with pytest.raises(ValueError):
        decrypt_report(doc,wrong,recipient=pub,now=NOW)
    with pytest.raises(ValueError):
        decrypt_report(dict(doc,session_date="2026-12-10"),unlock,recipient=pub,now=NOW)
    with pytest.raises(ValueError):
        decrypt_report(dict(doc,ciphertext="abcd"),unlock,recipient=pub,now=NOW)

def test_reject_account_or_warehouse_and_future_reports():
    _,pub=keys()
    with pytest.raises(ValueError):
        encrypt_report(dict(report(),account="private"),recipient=pub,now=NOW)
    with pytest.raises(ValueError):
        encrypt_report([report()],recipient=pub,now=NOW)
    with pytest.raises(ValueError):
        encrypt_report(dict(report(),session_date="2026-12-14"),recipient=pub,now=NOW)

def test_fetch_encrypted_never_returns_plaintext():
    _,pub=keys()
    doc=encrypt_report(report(),recipient=pub,now=NOW)
    assert fetch_encrypted(opener=lambda req,timeout:BytesIO(json.dumps(doc).encode()))==doc
    assert fetch_encrypted(opener=lambda req,timeout:BytesIO(b"{}")) is None
    assert fetch_encrypted(opener=lambda req,timeout:BytesIO(b"x"*256001)) is None
