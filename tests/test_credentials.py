"""The credential is root-owned with an ACL or service-owned with mode 0400."""
import stat
import struct
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from test_nodal import server, unittest, Path

RUNTIME=Path('/run/credentials/nodal.service/pin')
DISK=Path('/etc/nodal/pin')
UID=982
NO_ID=0xffffffff

def access(uid=UID,group=0,other=0,extra=b''):
    # Fixtures for Linux system.posix_acl_access with a named user.
    entries=[(1,4,NO_ID),(2,4,uid),(4,group,NO_ID),(16,4,NO_ID),(32,other,NO_ID)]
    return b'\x02\x00\x00\x00'+b''.join(struct.pack('<HHI',*e) for e in entries)+extra

class Credentials(unittest.TestCase):
    def allowed(self,mode=0o440,path=RUNTIME,acl=None,owner=0):
        st=SimpleNamespace(st_mode=stat.S_IFREG|mode,st_uid=owner)
        with patch('server.os.geteuid',return_value=UID), patch('server.os.fstat',return_value=st), \
             patch('server.os.getxattr',create=True,return_value=acl,side_effect=OSError if acl is None else None):
            return server.private_pin(9,path)

    def test_credential_user_acl(self):
        self.assertTrue(self.allowed(acl=access()))
        self.assertTrue(self.allowed(mode=0o400,owner=UID))
        self.assertTrue(self.allowed(mode=0o600,path=DISK))
    def test_no_broad_access(self):
        for acl in (None,b'',access(uid=UID+1),access(group=4),access(other=4),access(extra=bytes(8))):
            self.assertFalse(self.allowed(acl=acl))
        for mode in (0o640,0o444,0o404,0o660,0o777):
            self.assertFalse(self.allowed(mode=mode,acl=access()))
        self.assertFalse(self.allowed(path=DISK,acl=access()))
        self.assertFalse(self.allowed(owner=UID+1,acl=access()))
    def test_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            pin=Path(tmp)/'pin'
            pin.write_bytes(b'a'*48)
            pin.chmod(0o600)
            self.assertEqual(server.load_verifier(pin),b'a'*48)
            pin.chmod(0o640)
            with self.assertRaises(SystemExit):
                server.load_verifier(pin)
            link=pin.with_name('link')
            link.symlink_to(pin)
            with self.assertRaises(OSError):
                server.load_verifier(link)
