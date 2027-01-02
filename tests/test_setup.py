"""Onboarding permissions and isolated APT behavior, with no network access."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from test_engine import Fake, Store
from control import SetupServer, provision, set_warp_max


class Onboarding(unittest.TestCase):
    def test_only_root(self):
        with patch('control.peer_uid',return_value=1001):
            self.assertFalse(SetupServer.verify_request(None,None,None))
        with patch('control.peer_uid',return_value=0):
            self.assertTrue(SetupServer.verify_request(None,None,None))

    def test_warp_max_only_updates_the_adaptive_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(tmp,Fake())
            with self.assertRaises(ValueError):
                set_warp_max(store,1000)
            rules=[dict(network='tcp',outboundTag='warp')]
            routing=dict(outbounds=[dict(tag='warp',protocol='warp')],rules=rules,
                         warpSettings=dict(limit=32,privacy=True,recovery=False,burstLimit=48))
            store.change(dict(action='routing',confirmed=True,revision=1,routing=routing))
            for value in (True,31,1001):
                with self.assertRaises(ValueError):
                    set_warp_max(store,value)
            self.assertEqual(set_warp_max(store,1000),dict(limit=32,burstLimit=1000))
            updated=dict(routing,warpSettings=dict(routing['warpSettings'],burstLimit=1000))
            self.assertEqual(store.data['routing'],updated)
            self.assertEqual(store.core.applied['_nodalWarp'],updated['warpSettings'])
            set_warp_max(store,1000)
            self.assertEqual(store.data['revision'],3)
            self.assertEqual(Store(tmp,Fake()).data['routing'],updated)

    def test_no_duplicates_or_unconfigured_clients(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Store(tmp,Fake())
            store.tick()
            with self.assertRaises(ValueError):
                provision(store,8443)
            self.assertEqual(store.data['items'],[])
            store.domain='node.example.org'
            result=provision(store,8443)
            self.assertIn('@node.example.org:8443',result['link'])
            with self.assertRaises(ValueError):
                provision(store,8444)
            self.assertEqual(len(store.data['items']),1)


class Bootstrap(unittest.TestCase):
    def simulate(self, installed=False, candidate=False, fail=False):
        script=Path(__file__).resolve().parents[1]/'prerequisites.sh'
        fixture=r'''
source "$1"
command() {
  if [[ "$2" == certbot ]]; then
    [[ "$INSTALLED" == yes ]] || return 1
    echo /usr/bin/certbot
  elif [[ "$2" == add-apt-repository ]]; then
    return 1
  else
    return 0
  fi
}
apt-cache() { echo "Candidate: $CANDIDATE"; }
apt-get() {
  echo "APT $*"
  if [[ $FAIL == yes ]]; then return 42; fi
  if [[ "$*" == *" certbot" ]]; then INSTALLED=yes; fi
}
add-apt-repository() { echo "ADD $*"; }
certbot() { [[ $INSTALLED == yes ]] && echo "checked Certbot"; }
systemctl() { echo "SYSTEM $*"; }
openssl() { :; }
is_ubuntu() { return 0; }
has_trust_store() { return 0; }
check_python() { return 0; }
ensure_runtime
'''
        return subprocess.run(['bash','-c',fixture,'testing',str(script)],text=True,capture_output=True,env={
            'PATH':'/usr/bin:/bin','INSTALLED':'yes' if installed else 'no',
            'CANDIDATE':'2.9.0-1' if candidate else '(none)','FAIL':'yes' if fail else 'no'})

    def test_existing_certbot_skips_apt(self):
        result=self.simulate(installed=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotIn('APT ',result.stdout)
        self.assertIn('enable --now certbot.timer',result.stdout)

    def test_available_certbot_needs_no_repository_edit(self):
        result=self.simulate(candidate=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertNotIn('ADD ',result.stdout)
        self.assertIn('checked Certbot',result.stdout)

    def test_missing_candidate_enables_universe(self):
        result=self.simulate()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('software-properties-common',result.stdout)
        self.assertIn('ADD -y -n universe',result.stdout)
        self.assertIn('checked Certbot',result.stdout)

    def test_failed_update_stops_before_menu(self):
        result=self.simulate(fail=True)
        self.assertEqual(result.returncode,42,result.stderr)
        self.assertNotIn('checked Certbot',result.stdout)
