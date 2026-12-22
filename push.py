"""Web Push for the home-screen app: VAPID (RFC 8292) and aes128gcm (RFC 8291)."""
import base64, json, os, struct, time, urllib.error, urllib.request
from urllib.parse import urlparse
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SUBJECT="https://github.com/Mel21-tech/Atlas"
# Only real browser push services: the server must never call an arbitrary address.
HOSTS=("push.apple.com","fcm.googleapis.com","push.services.mozilla.com","notify.windows.com")
def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def unb64(s): return base64.urlsafe_b64decode(s+"="*(-len(s)%4))
def point(key): return key.public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
def new_key(): return b64(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32,"big"))
def load(key): return ec.derive_private_key(int.from_bytes(unb64(key),"big"),ec.SECP256R1())
def public(key): return b64(point(load(key).public_key()))

def check(sub):
    """Validate a browser subscription and keep only the useful fields."""
    if not isinstance(sub,dict) or not isinstance(sub.get("keys"),dict): raise ValueError("Abonnement invalide")
    u=urlparse(str(sub.get("endpoint","")));host=u.hostname or ""
    if u.scheme!="https" or u.port not in (None,443) or u.username or not any(host==h or host.endswith("."+h) for h in HOSTS): raise ValueError("Service de notification inconnu")
    p256,auth=str(sub["keys"].get("p256dh","")),str(sub["keys"].get("auth",""))
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),unb64(p256))
        if len(unb64(auth))!=16: raise ValueError
    except Exception: raise ValueError("Clés d'abonnement invalides")
    return dict(endpoint=sub["endpoint"][:2000],keys=dict(p256dh=p256,auth=auth))

def _hkdf(salt,secret,info,n): return HKDF(algorithm=hashes.SHA256(),length=n,salt=salt,info=info).derive(secret)
def encrypt(data,p256dh,auth):
    ua=unb64(p256dh);eph=ec.generate_private_key(ec.SECP256R1());own=point(eph.public_key())
    shared=eph.exchange(ec.ECDH(),ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),ua))
    ikm=_hkdf(unb64(auth),shared,b"WebPush: info\0"+ua+own,32)
    salt=os.urandom(16)
    key=_hkdf(salt,ikm,b"Content-Encoding: aes128gcm\0",16);nonce=_hkdf(salt,ikm,b"Content-Encoding: nonce\0",12)
    return salt+struct.pack("!IB",4096,len(own))+own+AESGCM(key).encrypt(nonce,data+b"\x02",None)
def token(endpoint,key,now):
    u=urlparse(endpoint)
    head=b64(json.dumps({"typ":"JWT","alg":"ES256"}).encode());body=b64(json.dumps({"aud":u.scheme+"://"+u.netloc,"exp":int(now)+12*3600,"sub":SUBJECT}).encode())
    r,s=decode_dss_signature(load(key).sign((head+"."+body).encode(),ec.ECDSA(hashes.SHA256())))
    return head+"."+body+"."+b64(r.to_bytes(32,"big")+s.to_bytes(32,"big"))

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
_opener=urllib.request.build_opener(_NoRedirect)
def send(sub,payload,key):
    """Return 'ok', 'gone' (subscription no longer exists) or an error text."""
    body=encrypt(json.dumps(payload,ensure_ascii=False).encode()[:3000],sub["keys"]["p256dh"],sub["keys"]["auth"])
    req=urllib.request.Request(sub["endpoint"],data=body,method="POST",headers={"Content-Type":"application/octet-stream","Content-Encoding":"aes128gcm",
        "TTL":"86400","Urgency":"high","Authorization":"vapid t="+token(sub["endpoint"],key,time.time())+", k="+public(key)})
    try:
        with _opener.open(req,timeout=15) as r: return "ok" if r.status<300 else "HTTP "+str(r.status)
    except urllib.error.HTTPError as e: return "gone" if e.code in (404,410) else "HTTP "+str(e.code)
    except Exception as e: return str(e)[:120]
