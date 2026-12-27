"""Management API checks with an isolated store, clock and stats service."""
import base64
import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from test_engine import Fake, Store, Invalid, sample
from engine import DAY, PROTOCOLS, NETWORKS, next_reset, profile
from routing import redacted


def ms(year, month, day, hour=0, minute=0):
    return int(datetime(year,month,day,hour,minute,tzinfo=timezone.utc).timestamp()*1000)


class Management(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock=patch('engine.now_ms',return_value=ms(2024,2,29,23,59))
        self.clock=clock.start()
        self.addCleanup(clock.stop)
        self.core=Fake()
        self.store=Store(tmp.name,self.core,'test.invalid',sub_port=9443,panel_port=54321)
        self.rid=sample(self.store)
        self.common=dict(enabled=True,limit=0,expiry=0)

    def change(self,action,**fields):
        return self.store.change(dict(action=action,revision=self.store.data['revision'],
                                      confirmed=True,**fields))

    def row(self,index=0):
        return self.store.data['items'][index]

    def create(self,name='Test',**fields):
        self.change('new-client',**dict(self.common,id=self.rid,name=name,**fields))
        return self.row()['clients'][-1]

    def traffic(self,user,size):
        self.core.values=[
            dict(name='user>>>'+user['id']+'@nodal.local>>>traffic>>>uplink',value=str(size)),
            dict(name='inbound>>>'+self.rid+'>>>traffic>>>downlink',value=size)]
        self.store.tick()
        self.assertFalse(self.store.warning)

    def rejected(self,action,**fields):
        before=self.store.path.read_bytes()
        revision=self.store.data['revision']
        with self.assertRaises(Invalid):
            self.change(action,**fields)
        self.assertEqual(self.store.data['revision'],revision)
        self.assertEqual(self.store.path.read_bytes(),before)

    def test_batch_names_and_atomic_validation(self):
        methods={'random':'[a-f0-9]{8}','prefix-random':'a[a-f0-9]{8}',
                 'prefix-random-number':'a[a-f0-9]{8}0','prefix-random-number-postfix':'a[a-f0-9]{8}0z',
                 'number':'a0z'}
        for method,expected in methods.items():
            self.change('bulk-clients',id=self.rid,naming=method,count=1,prefix='a',start=0,postfix='z',
                        comment='Group',startDays=7,resetInterval='weekly',**self.common)
            user=self.row()['clients'][-1]
            self.assertRegex(user['name'],'^'+expected+'$')
            self.assertEqual(user['comment'],'Group')
            self.assertEqual(user['startDays'],7)
            self.assertEqual(user['nextReset'],ms(2024,3,4))
        self.create('B2')
        for fields in [dict(count=4,naming='number',prefix='b'),dict(count=0),dict(count=500),
                       dict(count=1,comment='x'*257),dict(count=1,naming='unknown'),
                       dict(count=1,postfix='a\n'),dict(count=True),dict(count=1,startDays=-1)]:
            self.rejected('bulk-clients',id=self.rid,**self.common,**fields)
        self.assertEqual(len(self.row()['clients']),6)

    def test_import_export_clone_and_copy_issue_new_keys(self):
        original=self.create(startDays=2,limit=12,comment='Account')
        self.traffic(original,2)
        self.create('Second',enabled=False)
        before=self.store.data['revision']
        export=self.change('export-inbound',id=self.rid)['inbound']
        self.assertEqual(self.store.data['revision'],before)
        self.assertEqual(export['clients'][0]['id'],original['id'])
        self.assertEqual(export['clients'][0]['expiry'],0)
        self.assertFalse({'secret','token','up','lastOnline','totalUp'} & export['clients'][0].keys())
        self.rejected('import-inbound',inbound=export)
        export.update(name='Import',port=8444)
        self.change('import-inbound',inbound=export)
        self.change('clone-inbound',id=self.rid,name='Clone',port=8445,withClients=True)
        self.change('clone-inbound',id=self.rid,name='Empty',port=8446)
        self.assertFalse(self.row(3)['clients'])
        dst=self.row(3)['id']
        self.change('copy-clients',id=dst,source=self.rid,clients=[original['id']])
        self.assertEqual(len(self.row(3)['clients']),1)
        self.rejected('copy-clients',id=dst,source=self.rid,
                      clients=[c['id'] for c in reversed(self.row()['clients'])])
        self.rejected('copy-clients',id=dst,source=self.rid,clients=[original['id']]*2)
        self.assertEqual(len(self.row(3)['clients']),1)
        for field in ('id','token','secret'):
            self.assertEqual(len({r['clients'][0][field] for r in self.store.data['items']}),4)
        for row in self.store.data['items'][1:]:
            first=row['clients'][0]
            self.assertEqual((first['limit'],first['startDays'],first['comment']),(12,2,'Account'))
            self.assertEqual((first['firstUsed'],first['expiry'],first['totalUp']),(0,0,0))
        export.update(name='Malformed',port=8447)
        export['clients'][0]['token']=original['token']
        self.rejected('import-inbound',inbound=export)
        self.rejected('import-inbound',inbound=dict(export,clients=[None]))
        self.rejected('import-inbound',inbound=dict(export,clients=[],streamSettings={}))

    def test_utc_boundaries_and_first_use(self):
        start=self.clock.return_value
        self.assertEqual(next_reset('never',start),0)
        for interval in ('hourly','daily','monthly'):
            self.assertEqual(next_reset(interval,start),ms(2024,3,1))
        self.assertEqual(next_reset('monthly',ms(2024,12,31)),ms(2025,1,1))
        self.assertEqual(next_reset('weekly',ms(2024,3,4)),ms(2024,3,11))
        self.change('inbound',id=self.rid,name='Quota',network='tcp',protocol='vless',port=8443,
                    enabled=True,expiry=0,limit=6,resetInterval='monthly')
        user=self.create(startDays=2,limit=5,resetInterval='hourly')
        self.assertFalse(user['expiry'])
        self.traffic(user,0)
        self.assertFalse(user['firstUsed'])
        self.traffic(user,6)
        self.assertEqual(user['firstUsed'],start)
        self.assertEqual(user['expiry'],start+2*DAY)
        self.assertFalse(self.core.applied['inbounds'])
        self.assertIsNone(self.store.subscription(user['token']))
        self.clock.return_value=ms(2024,3,1,4)
        self.store.tick()
        self.assertTrue(self.core.applied['inbounds'])
        self.assertEqual((user['up'],user['totalUp'],self.row()['down'],self.row()['totalDown']),(0,6,0,6))
        self.assertEqual(user['nextReset'],ms(2024,3,1,5))
        self.assertEqual(self.row()['nextReset'],ms(2024,4,1))
        self.traffic(user,2)
        view=self.store.view()['items'][0]
        self.assertTrue(view['online'] and view['clients'][0]['online'])
        self.assertEqual(view['clients'][0]['lastOnline'],self.clock.return_value)
        self.clock.return_value+=60000
        self.assertFalse(self.store.view()['items'][0]['online'])
        self.change('client',id=self.rid,client=user['id'],name='Edited',startDays=2,**self.common)
        self.assertEqual(self.row()['clients'][0]['expiry'],start+2*DAY)
        self.clock.return_value=start+2*DAY
        self.store.tick()
        self.assertFalse(self.core.applied['inbounds'])
        self.assertEqual(self.store.view()['items'][0]['clients'][0]['status'],'Expired')

    def test_explicit_scopes_reset_and_prune(self):
        first=self.create(limit=1)
        second=self.create('Other')
        self.create('Disabled',enabled=False)
        self.create('Expired',enabled=False,expiry=1)
        self.traffic(first,1)
        self.traffic(second,3)
        self.change('clone-inbound',id=self.rid,name='Clone',port=8444,withClients=True)
        self.rejected('reset-inbounds',id=None)
        self.rejected('delete-depleted',id='')
        self.rejected('reset-clients',client=second['id'])
        self.change('reset-clients',id=self.rid,client=second['id'])
        self.assertEqual([u['up'] for u in self.row()['clients']],[1,0,0,0])
        self.assertEqual(self.row()['down'],4)
        self.change('reset-inbounds')
        self.assertEqual((self.row()['down'],self.row()['totalDown']),(0,4))
        self.change('delete-depleted',id=self.rid)
        self.assertEqual([u['name'] for u in self.row()['clients']],['Other','Disabled'])
        self.assertEqual(len(self.row(1)['clients']),4)
        self.change('delete-depleted')
        self.assertEqual(len(self.row(1)['clients']),3)
        self.change('reset-clients')
        self.assertEqual(self.row()['clients'][0]['totalUp'],3)

    def test_feeds_and_export_omit_inactive_users(self):
        user=self.create(limit=500)
        self.create('Disabled',enabled=False)
        self.traffic(user,2)
        token=user['token']
        share=dict(id=self.rid,client=user['id'])
        uri=self.change('share',**share)['link']
        self.assertEqual(base64.b64decode(self.store.subscription(token)).decode(),uri)
        self.assertEqual(self.change('export-links')['links'],[uri])
        self.assertEqual(self.store.subscription_info(token),'upload=2; download=0; total=500; expire=0')
        raw=self.change('export-links',id=self.rid,format='xray')['links'][0]
        self.assertEqual(json.loads(raw),json.loads(self.store.subscription(token,'xray')))
        self.assertEqual(self.change('export-links',format='xray',subscription=True)['links'],
                         ['https://test.invalid:9443/s/'+token+'/xray'])
        self.assertNotIn('privkey.pem',raw)
        self.assertNotIn(self.row()['clients'][1]['secret'],raw)
        self.assertNotIn(token,raw)
        self.rejected('export-links',format='nope')
        self.change('rotate',**share)
        self.assertIsNone(self.store.subscription(token,'xray'))
        self.assertIsNone(self.store.subscription_info(token))

    def test_pause_persistence_and_failure_rollback(self):
        user=self.create()
        with patch('engine.atomic',side_effect=OSError), self.assertRaises(OSError):
            self.change('pause')
        self.assertTrue(self.core.running())
        self.change('pause')
        self.store.tick()
        self.assertFalse(self.core.running())
        self.assertIsNone(self.store.subscription(user['token']))
        self.rejected('restart')
        self.rejected('routing',routing=None)
        self.rejected('routing',routing={'unknown':1})
        self.create('While paused')
        recovered=Store(self.store.path.parent,Fake(),'test.invalid')
        recovered.tick()
        self.assertTrue(recovered.view()['paused'])
        self.assertFalse(recovered.core.running())
        with patch('engine.atomic',side_effect=OSError), self.assertRaises(OSError):
            self.change('resume')
        self.assertFalse(self.core.running())
        self.change('resume')
        self.assertEqual(len(self.core.applied['inbounds'][0]['settings']['clients']),2)
        self.assertTrue(self.store.subscription(user['token']))

    def test_backup_validation_and_legacy_data(self):
        user=self.create()
        self.traffic(user,42)
        state=copy.deepcopy(self.store.data)
        del state['paused']
        row=state['items'][0]
        for field in ('method','listen','tlsMin','rejectUnknownSni','udpIdleTimeout'):
            del row[field]
        del row['clients'][0]['comment'],row['clients'][0]['startDays']
        for record in (row,row['clients'][0]):
            for field in ('totalUp','totalDown','firstUsed','lastOnline','updatedAt','createdAt','resetInterval','nextReset'):
                del record[field]
        before=copy.deepcopy(state)
        with patch('engine.atomic',side_effect=AssertionError), patch('engine.subprocess.run',side_effect=AssertionError):
            cfg=Store.validate_state(state,domain='test.invalid')
        self.assertEqual(before,state)
        self.assertEqual(cfg['inbounds'][0]['settings']['clients'][0]['id'],user['secret'])
        self.store.path.write_text(json.dumps(state))
        recovered=Store(self.store.path.parent,Fake(),'test.invalid')
        self.assertEqual(recovered.view()['items'][0]['clients'][0]['totalUp'],42)
        self.assertEqual(recovered.data['items'][0]['clients'][0]['token'],user['token'])
        for value in (None,{},dict(state,paused=1),dict(state,prefs={}),dict(state,revision=True),
                      dict(state,routing=None),dict(state,schema=2),dict(state,items=[row,row])):
            with self.assertRaises(Invalid):
                Store.validate_state(value,domain='test.invalid')
        for fields in (dict(secret='bad'),dict(token='bad'),dict(id='bad'),dict(up=-1),dict(enabled=1),
                       dict(startDays=1,expiry=1),dict(up=42,totalUp=1),dict(comment='a\nb')):
            bad=dict(row,clients=[dict(row['clients'][0],**fields)])
            with self.assertRaises(Invalid):
                Store.validate_state(dict(state,items=[bad]),domain='test.invalid')
        with self.assertRaises(Invalid):
            Store.validate_state(state,domain='test.invalid',panel_port=8443)

    def test_listener_and_protocol_boundaries(self):
        entry=dict(name='Test',protocol='vless',network='tcp',port=8444,**self.common)
        for changes in [dict(listen='0.0.0.0'),dict(listen='192.0.2.123'),dict(listen='example.org'),
                        dict(port=54321),dict(tlsMin='1.0'),dict(rejectUnknownSni='yes'),dict(network='hysteria'),
                        dict(protocol='hysteria'),dict(protocol='mixed',network='ws',path='/test'),
                        dict(protocol='trojan',vision=True),dict(protocol='shadowsocks',method='none'),
                        dict(protocol='hysteria',network='hysteria',udpIdleTimeout=1),
                        dict(network='httpupgrade',path='bad'),dict(network='xhttp',path='//foo?bar')]:
            self.rejected('new-inbound',**dict(entry,**changes))
        self.change('new-inbound',**dict(entry,listen='127.0.0.2',tlsMin='1.3',rejectUnknownSni=True))
        self.change('new-client',id=self.row(1)['id'],name='Account',**self.common)
        active=self.core.applied['inbounds'][0]
        self.assertEqual(active['listen'],'127.0.0.2')
        tls=active['streamSettings']['tlsSettings']
        self.assertEqual(tls['minVersion'],'1.3')
        self.assertTrue(tls['rejectUnknownSni'])

    def test_protocol_profiles_and_redaction(self):
        count=0
        for protocol in PROTOCOLS:
            for net in NETWORKS:
                if (protocol=='hysteria')!=(net=='hysteria') or (protocol in ('http','mixed') and net!='tcp'):
                    continue
                count+=1
                name=protocol+'-'+net
                self.change('new-inbound',name=name,protocol=protocol,network=net,port=10000+count,
                            path='rpc' if net=='grpc' else '/path',**self.common)
                self.change('new-client',id=self.row(-1)['id'],name='Test',**self.common)
                row=self.row(-1)
                user=row['clients'][0]
                server=self.core.applied['inbounds'][-1]
                uri=profile(row,user,'test.invalid')
                outbound=json.loads(profile(row,user,'test.invalid','xray'))['outbounds'][0]
                self.assertEqual(outbound['streamSettings']['network'],net)
                self.assertEqual(outbound['streamSettings']['security'],'tls')
                self.assertEqual(outbound['settings']['port'],row['port'])
                self.assertIn(user['secret'],json.dumps(outbound))
                self.assertNotIn(user['secret'],json.dumps(redacted(server)))
                self.assertNotIn(user['secret'],json.dumps(self.store.view()))
                if protocol in ('http','mixed'):
                    self.assertTrue(uri.startswith('https://'))
                    self.assertEqual(server['settings']['accounts'][0]['user'],user['id']+'@nodal.local')
                    self.assertEqual(server['settings']['accounts'][0]['pass'],user['secret'])
                elif protocol=='hysteria':
                    self.assertTrue(uri.startswith('hysteria2://'))
                    self.assertEqual(server['settings']['clients'][0]['auth'],user['secret'])
                    self.assertEqual(server['streamSettings']['tlsSettings']['minVersion'],'1.3')
                elif protocol=='shadowsocks':
                    self.assertTrue(uri.startswith('ss://'))
                    self.assertEqual(server['settings']['clients'][0]['method'],'aes-256-gcm')
                else:
                    self.assertTrue(uri.startswith(protocol+'://'))
        self.assertEqual(count,27)
        Store.validate_state(self.store.data,domain='test.invalid')

    def test_mihomo_profiles_and_unsupported_combinations(self):
        user=self.create('Client, "example": [1] # ?')
        opts=dict(id=self.rid,client=user['id'],format='clash')
        result=self.change('share',**opts)
        self.assertTrue(result['qr'])
        token=user['token']
        self.assertEqual(self.store.subscription(token,'clash').decode(),result['link'])
        self.assertTrue(self.change('share',subscription=True,**opts)['link'].endswith('/s/'+token+'/clash'))
        self.assertEqual(self.change('export-links',format='clash')['links'],[result['link']])
        self.assertNotIn(token,result['link'])
        supported=0
        for proto in PROTOCOLS:
            if proto=='hysteria':
                nets=['hysteria']
            elif proto in ('http','mixed'):
                nets=['tcp']
            else:
                nets=[n for n in NETWORKS if n!='hysteria']
            for net in nets:
                row=dict(self.row(),protocol=proto,network=net,path='rpc' if net=='grpc' else '/path',
                         vision=proto=='vless' and net=='tcp')
                if proto=='shadowsocks' or net=='kcp' or (net=='xhttp' and proto!='vless'):
                    with self.assertRaises(Invalid):
                        profile(row,user,'test.invalid','clash')
                    continue
                supported+=1
                yaml=profile(row,user,'test.invalid','clash')
                self.assertIn('allow-lan: false',yaml)
                self.assertIn('"MATCH,Nodal"',yaml)
                proxy,group=[json.loads(line[4:]) for line in yaml.splitlines() if line.startswith('  - {')]
                self.assertEqual(group['proxies'],[proxy['name']])
                self.assertFalse(proxy['skip-cert-verify'])
                self.assertEqual(proxy.get('password',proxy.get('uuid')),user['secret'])
                if net=='grpc':
                    self.assertEqual(proxy['grpc-opts']['grpc-service-name'],'rpc')
                if net=='httpupgrade':
                    self.assertTrue(proxy['ws-opts']['v2ray-http-upgrade'])
                if net=='xhttp':
                    self.assertEqual(proxy['xhttp-opts']['path'],'/path')
                if row['vision']:
                    self.assertEqual(proxy['flow'],'xtls-rprx-vision')
        self.assertEqual(supported,16)
        self.change('new-inbound',name='Xray only',protocol='shadowsocks',network='tcp',port=8444,**self.common)
        row=self.row(1)
        self.change('new-client',id=row['id'],name='Other',**self.common)
        other=self.row(1)['clients'][0]
        self.assertFalse(self.store.view()['items'][1]['clash'])
        self.assertIsNone(self.store.subscription(other['token'],'clash'))
        self.rejected('share',id=row['id'],client=other['id'],format='clash',subscription=True)
        self.rejected('export-links',id=row['id'],format='clash')
        self.assertEqual(len(self.change('export-links',format='clash')['links']),1)

    def test_sniffing_selection_and_exclusions(self):
        entry=dict(name='Sniffing',id=self.rid,port=8443,protocol='vless',network='tcp',sniff=True,**self.common)
        self.create()
        self.change('inbound',**entry,sniffProtocols=['tls','quic'],sniffMetadata=True,sniffRouteOnly=False,
                    sniffExcludedDomains=['test.invalid'],sniffExcludedIps=['192.0.2.4','2001:db8::/64'])
        expected=dict(enabled=True,destOverride=['tls','quic'],metadataOnly=True,routeOnly=False,
                      domainsExcluded=['domain:test.invalid'],ipsExcluded=['192.0.2.4','2001:db8::/64'])
        self.assertEqual(self.core.applied['inbounds'][0]['sniffing'],expected)
        exported=self.change('export-inbound',id=self.rid)['inbound']
        exported.update(name='Copy',port=8444)
        self.change('import-inbound',inbound=exported)
        exported['sniffProtocols'].clear()
        self.assertEqual(self.core.applied['inbounds'][1]['sniffing'],expected)
        for bad in (dict(sniffProtocols=['email']),dict(sniffProtocols=[]),dict(sniffProtocols=['tls','tls']),
                    dict(sniffExcludedDomains=['geosite:test']),dict(sniffExcludedIps=['not-an-ip']),
                    dict(sniffExcludedIps=['::1%en0']),dict(sniffExcludedIps=['::1']*65),dict(sniffMetadata='true')):
            self.rejected('inbound',**entry,**bad)

    def test_custom_subscription_and_session_defaults_survive_updates(self):
        user=self.create()
        token=user['token']
        uri=self.change('export-links')['links'][0]
        original_json=self.store.subscription(token,'xray')
        original_yaml=self.store.subscription(token,'clash')
        original_path='https://test.invalid:9443/s/'+token
        self.assertEqual(self.change('export-links',subscription=True)['links'],[original_path])
        options=dict(sessionMinutes=60,subTitle='My Service · 🔒',subUpdateHours=168,
                     subPath='private-1_Feed',subEncode=False)
        self.change('prefs',**options)
        self.change('prefs',level='error',strategy='AsIs',pageSize=50,expireDiff=3,trafficDiff=4)
        current=self.store.view()['prefs']
        for key,value in options.items():
            self.assertEqual(current[key],value)
        updated='https://test.invalid:9443/private-1_Feed/'+token
        for fmt,suffix in [('uri',''),('xray','/xray'),('clash','/clash')]:
            self.assertEqual(self.change('export-links',subscription=True,format=fmt)['links'],[updated+suffix])
        self.assertEqual(self.store.subscription(token),uri.encode())
        self.assertEqual(self.store.subscription(token,'xray'),original_json)
        self.assertEqual(self.store.subscription(token,'clash'),original_yaml)
        restored=Store(self.store.path.parent,Fake(),'test.invalid',sub_port=9443)
        self.assertEqual(restored.view()['prefs'],current)
        self.change('prefs',sessionMinutes=5,subPath='s',subEncode=True,subUpdateHours=1)
        self.assertEqual(self.change('export-links',subscription=True)['links'],[original_path])
        self.assertEqual(base64.b64decode(self.store.subscription(token)).decode(),uri)

    def test_legacy_preferences_and_rejected_service_settings(self):
        state=copy.deepcopy(self.store.data)
        settings=dict(sessionMinutes=15,subTitle='Nodal',subUpdateHours=12,subPath='s',subEncode=True)
        for key,value in settings.items():
            self.assertEqual(state['prefs'].pop(key),value)
        Store.validate_state(state,domain='test.invalid')
        self.store.path.write_text(json.dumps(state))
        self.store=Store(self.store.path.parent,self.core,'test.invalid',sub_port=9443)
        self.assertEqual(self.store.view()['prefs'],dict(state['prefs'],**settings))
        for key,values in {
            'sessionMinutes':(True,4,61,7.5,'30'),
            'subTitle':('','   ','a'*65,'header\r\nvalue',None),
            'subPath':('',None,'/feed','api','Api','..','abc/feed','a'*33,'custom?','#test','é','test\n'),
            'subUpdateHours':(True,0,169,'1',1.5),
            'subEncode':(None,0,1,'false')
        }.items():
            for value in values:
                invalid={key:value}
                self.rejected('prefs',**invalid)
                with self.assertRaises(Invalid):
                    Store.validate_state(dict(state,prefs=dict(state['prefs'],**invalid)),domain='test.invalid')
        with self.assertRaises(Invalid):
            Store.validate_state(dict(state,prefs=dict(state['prefs'],unexpected=True)),domain='test.invalid')
