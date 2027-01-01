"""End-to-end profile rendering and transactional creation using a local test CA."""
import base64
import copy
import json
import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from test_engine import Fake, Invalid, Store
from engine import Core, profile, qr


def proxy_from_yaml(text):
    return json.loads(next(line[4:] for line in text.splitlines() if line.startswith('  - {')))


class Profiles(unittest.TestCase):
    domain='origin.example.test'
    alias='tls.example.test'

    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tls=Path(tmp.name)
        chain=cls.tls/'fullchain.pem'
        subprocess.run(['openssl','req','-new','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:prime256v1',
                        '-nodes','-days','1','-subj','/CN='+cls.domain,'-addext',
                        f'subjectAltName=DNS:{cls.domain},DNS:{cls.alias},DNS:*.edge.example.test',
                        '-keyout',str(cls.tls/'privkey.pem'),'-out',str(chain)],capture_output=True,check=True)
        env=patch.dict(os.environ,SSL_CERT_FILE=str(chain))
        env.start()
        cls.addClassCleanup(env.stop)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.core=Fake()
        self.store=Store(tmp.name,self.core,self.domain,self.tls,sub_port=9443,panel_port=54321)

    def change(self,action,**fields):
        return self.store.change(dict(action=action,revision=self.store.data['revision'],confirmed=True,**fields))

    def create(self,**fields):
        return self.change('quick-create',**dict({'name':'Personal','port':8443},**fields))

    def reject(self,**fields):
        before=copy.deepcopy(self.store.data)
        disk=self.store.path.read_bytes()
        with self.assertRaises(Invalid):
            self.create(**fields)
        self.assertEqual(self.store.data,before)
        self.assertEqual(self.store.path.read_bytes(),disk)

    def test_edit_to_low_port_and_refresh_link(self):
        result=self.create(port=8443)
        for port in (443,80):
            self.change('inbound',id=result['id'],name='Personal',port=port,protocol='vless',
                        network='tcp',vision=True,enabled=True,limit=0,expiry=0)
            self.assertEqual(self.core.applied['inbounds'][0]['port'],port)
            link=self.change('share',id=result['id'],client=result['client'])['link']
            self.assertEqual(urlsplit(link).port,port)
            self.assertEqual(parse_qs(urlsplit(link).query)['security'],['tls'])
            self.reject(name='Duplicate',port=port)
        self.assertEqual(self.create(protocol='vmess',name='Other',port=1)['port'],1)

    def test_session_tickets_opt_in_native_profile_only(self):
        for opts in [dict(protocol='vmess'),dict(network='ws'),dict(fingerprint='chrome')]:
            self.reject(sessionResumption=True,**opts)
        self.reject(sessionResumption='true')
        result=self.create(sessionResumption=True)
        row=self.store.data['items'][0]
        user=row['clients'][0]
        client=json.loads(self.store.subscription(user['token'],'xray'))['outbounds'][0]
        for side in [self.core.applied['inbounds'][0],client]:
            tls=side['streamSettings']['tlsSettings']
            self.assertTrue(tls['enableSessionResumption'])
            self.assertNotIn('allowInsecure',tls)
        self.assertEqual(client['streamSettings']['tlsSettings']['serverName'],self.domain)
        self.assertEqual(client['streamSettings']['tlsSettings']['fingerprint'],'unsafe')
        self.assertNotIn('fingerprint',self.core.applied['inbounds'][0]['streamSettings']['tlsSettings'])
        for fmt in ('uri','clash'):
            self.assertNotIn('sessionresumption',profile(row,user,self.domain,fmt).lower())
        for port,options in [(8444,{}),(8445,{'sessionResumption':False})]:
            self.change('clone-inbound',id=result['id'],name=str(port),port=port,**options)
        self.assertEqual([r.get('sessionResumption',False) for r in self.store.data['items']],[True,True,False])
        self.change('inbound',id=result['id'],name='Personal',port=8443,protocol='vless',network='tcp',
                    vision=True,enabled=True,limit=0,expiry=0,fingerprint='chrome')
        self.assertNotIn('sessionResumption',self.store.data['items'][0])
        self.assertNotIn('enableSessionResumption',self.core.applied['inbounds'][0]['streamSettings']['tlsSettings'])

    def test_certificate_suggestions(self):
        names=self.store.view()['tlsNames']
        self.assertEqual(names,[self.domain,self.alias,'*.edge.example.test'])
        self.assertNotIn('tlsNames',self.store.data)

    def test_default_creation_one_apply_one_revision_and_no_secret_response(self):
        with patch.object(self.core,'apply',wraps=self.core.apply) as apply:
            result=self.change('quick-create',name='First')
        self.assertEqual(apply.call_count,1)
        row=self.store.data['items'][0]
        user=row['clients'][0]
        self.assertEqual(result,dict(revision=2,id=row['id'],client=user['id'],port=row['port']))
        self.assertNotIn(result['port'],(8765,18765,54321,9443))
        with socket.socket() as available:
            available.bind(('127.0.0.1',result['port']))
        self.assertEqual(user['name'],'Client 1')
        self.assertEqual(row['protocol'],'vless')
        self.assertTrue(row['vision'])
        self.assertEqual(json.loads(self.store.path.read_text()),self.store.data)
        server=self.core.applied['inbounds'][0]
        self.assertEqual(server['settings']['clients'][0]['flow'],'xtls-rprx-vision')
        self.assertEqual(server['streamSettings']['security'],'tls')
        response=self.change('share',id=result['id'],client=result['client'])
        uri=urlsplit(response['link'])
        self.assertEqual((uri.hostname,uri.port),(self.domain,result['port']))
        self.assertEqual(parse_qs(uri.query)['sni'],[self.domain])
        self.assertEqual(response['qr'],qr(response['link']))
        self.assertNotIn(user['secret'],json.dumps(self.store.view()))

    def test_create_is_atomic_for_validation_activation_and_storage_failures(self):
        self.create()
        self.reject(port=8444)
        self.reject(name='Second')
        self.reject(port=8444,name='Second',clientName='')
        self.reject(port=8444,name='Second',client=dict(limit=-1))
        self.reject(port=8444,name='Second',client=dict(secret='reuse'))
        self.reject(port=8444,name='Second',client=dict(expiry=1))
        self.reject(port=8444,name='Second',enabled=False)
        self.reject(port=0,name='Second',clients=[])
        self.reject(port=False,name='Second')
        with self.assertRaises(Invalid):
            self.store.change(dict(action='quick-create',name='Second',revision=1,confirmed=True))
        with self.assertRaises(Invalid):
            self.store.change(dict(action='quick-create',name='Second',revision=2))
        old=copy.deepcopy(self.core.applied)
        before=self.store.path.read_bytes()
        with patch.object(self.core,'apply',side_effect=Invalid('busy',503)):
            self.reject(name='Second',port=0)
        with patch('engine.atomic',side_effect=OSError), self.assertRaises(OSError):
            self.create(name='Second',port=0)
        self.assertEqual(self.core.applied,old)
        self.assertEqual(self.store.path.read_bytes(),before)
        self.assertEqual(self.store.data['revision'],2)
        self.change('pause')
        self.reject(name='Second',port=8444)
        self.change('resume')
        self.store.domain=''
        self.reject(name='Second',port=8444)

    def test_busy_grpc_listener_is_detected_before_starting_core(self):
        core=Core('unused',self.store.path.parent,api_port=0)
        with socket.socket() as busy,patch('engine.subprocess.Popen',side_effect=AssertionError):
            busy.bind(('127.0.0.1',0))
            busy.listen()
            listener=dict(listen='127.0.0.1',port=busy.getsockname()[1],streamSettings=dict(network='grpc'))
            with self.assertRaises(OSError):
                core.launch(dict(inbounds=[listener]))

    def test_custom_host_and_certificate_names_across_all_outputs(self):
        args=dict(address='192.0.2.44',sni=self.alias,network='ws',host='edge.example.org',path='/wire',
                  fingerprint='firefox',tlsMin='1.3',rejectUnknownSni=True,clientName='Phone',
                  client=dict(limit=9000,startDays=7,comment='Work',resetInterval='daily'))
        result=self.create(**args)
        row=self.store.data['items'][0]
        user=row['clients'][0]
        self.assertEqual((user['name'],user['limit'],user['startDays'],user['comment']),('Phone',9000,7,'Work'))
        self.assertFalse(row['vision'])
        server=self.core.applied['inbounds'][0]
        self.assertEqual(server['listen'],'127.0.0.1')
        self.assertEqual(server['streamSettings']['wsSettings'],dict(host=args['host'],path='/wire'))
        self.assertNotIn('fingerprint',server['streamSettings']['tlsSettings'])
        self.assertTrue(server['streamSettings']['tlsSettings']['rejectUnknownSni'])
        self.assertEqual(self.store.view()['items'][0]['sni'],self.alias)
        outputs={}
        for fmt in ('uri','xray','clash'):
            opts=dict(id=result['id'],client=result['client'],format=fmt)
            shared=self.change('share',**opts)
            outputs[fmt]=link=shared['link']
            self.assertEqual(shared['qr'],qr(link))
            payload=self.store.subscription(user['token'],fmt)
            self.assertEqual(link,(base64.b64decode(payload) if fmt=='uri' else payload).decode())
            self.assertEqual(self.change('export-links',format=fmt)['links'],[link])
            url=self.change('share',subscription=True,**opts)['link']
            self.assertEqual(urlsplit(url).hostname,self.domain)
            self.assertNotIn(user['token'],link)
        uri=urlsplit(outputs['uri'])
        self.assertEqual(uri.hostname,args['address'])
        self.assertEqual(parse_qs(uri.query),dict(type=['ws'],host=[args['host']],path=['/wire'],security=['tls'],
                        encryption=['none'],sni=[self.alias],alpn=['http/1.1'],fp=['firefox']))
        outbound=json.loads(outputs['xray'])['outbounds'][0]
        self.assertEqual(outbound['settings']['address'],args['address'])
        stream=outbound['streamSettings']
        self.assertEqual(stream['wsSettings'],server['streamSettings']['wsSettings'])
        self.assertEqual(stream['tlsSettings'],dict(serverName=self.alias,minVersion='1.3',alpn=['http/1.1'],
                                                    fingerprint='firefox'))
        yaml=proxy_from_yaml(outputs['clash'])
        self.assertEqual((yaml['server'],yaml['servername'],yaml['client-fingerprint']),
                         (args['address'],self.alias,'firefox'))
        self.assertFalse(yaml['skip-cert-verify'])
        self.assertEqual(yaml['ws-opts'],dict(path='/wire',headers=dict(Host=args['host'])))
        template=self.change('export-inbound',id=result['id'])['inbound']
        self.change('clone-inbound',id=result['id'],name='Copy',port=8444,withClients=True)
        self.change('import-inbound',inbound=dict(template,name='Import',port=8445))
        recovered=Store(self.store.path.parent,Fake(),self.domain,self.tls)
        self.assertEqual(recovered.data,self.store.data)
        for duplicate in recovered.data['items'][1:]:
            self.assertNotEqual(duplicate['clients'][0]['secret'],user['secret'])
            for field in ('address','sni','host','path','fingerprint','tlsMin','rejectUnknownSni'):
                self.assertEqual(duplicate[field],args[field])
        with self.assertRaises(Invalid):
            Store(self.store.path.parent,Fake(),self.domain,self.store.path.parent)

    def test_grpc_service_authority_mode_and_format_compatibility(self):
        for index,proto in enumerate(('vless','vmess','trojan','shadowsocks')):
            result=self.create(name=proto,port=9000+index,protocol=proto,network='grpc',path='demo.Tunnel',
                               address='2001:db8::10',sni='rpc.edge.example.test',authority='api.example.test',
                               multiMode=True,fingerprint='safari')
            row=self.store.data['items'][-1]
            user=row['clients'][0]
            uri=profile(row,user,self.domain)
            if proto=='vmess':
                vmess=json.loads(base64.b64decode(uri.split('://')[1]))
                self.assertEqual((vmess['path'],vmess['authority'],vmess['type'],vmess['fp']),
                                 ('demo.Tunnel','api.example.test','multi','safari'))
                self.assertEqual(vmess['add'],'2001:db8::10')
                self.assertEqual(vmess['alpn'],'h2')
            else:
                remote=urlsplit(uri)
                self.assertEqual((remote.hostname,remote.port),('2001:db8::10',9000+index))
                args=parse_qs(remote.query)
                self.assertEqual((args['serviceName'],args['authority'],args['mode'],args['fp']),
                                 (['demo.Tunnel'],['api.example.test'],['multi'],['safari']))
                self.assertNotIn('host',args)
            outbound=json.loads(self.store.subscription(user['token'],'xray'))['outbounds'][0]
            stream=outbound['streamSettings']
            self.assertEqual(stream['tlsSettings']['serverName'],'rpc.edge.example.test')
            self.assertEqual(stream['grpcSettings'],dict(serviceName='demo.Tunnel',multiMode=True,
                                                         authority='api.example.test'))
            self.assertEqual(self.core.applied['inbounds'][-1]['streamSettings']['grpcSettings'],
                             dict(serviceName='demo.Tunnel',multiMode=True))
            self.assertFalse(self.store.view()['items'][-1]['clash'])
            self.assertIsNone(self.store.subscription(user['token'],'clash'))
            with self.assertRaises(Invalid):
                self.change('share',id=result['id'],client=result['client'],format='clash',subscription=True)

    def test_transport_specific_fields_and_fallbacks(self):
        for index,proto in enumerate(('vless','vmess','trojan','shadowsocks')):
            self.create(name=proto,port=9100+index,protocol=proto,network='tcp',address='edge.example.org',
                        alpn='h2,http/1.1',fingerprint='ios')
            row=self.store.data['items'][-1]
            user=row['clients'][0]
            raw=profile(row,user,self.domain)
            if proto=='vmess':
                args=json.loads(base64.b64decode(raw.split('://')[1]))
            else:
                args={k:v[0] for k,v in parse_qs(urlsplit(raw).query).items()}
            self.assertEqual((args['sni'],args['alpn'],args['fp']),(self.domain,'h2,http/1.1','ios'))
            for stream in (self.core.applied['inbounds'][-1]['streamSettings'],
                           json.loads(self.store.subscription(user['token'],'xray'))['outbounds'][0]['streamSettings']):
                self.assertEqual(stream['tlsSettings']['alpn'],['h2','http/1.1'])
            if proto!='shadowsocks':
                yaml=proxy_from_yaml(profile(row,user,self.domain,'clash'))
                self.assertEqual(yaml['alpn'],['h2','http/1.1'])
                self.assertEqual(yaml['client-fingerprint'],'iOS')
        for index,net in enumerate(('ws','httpupgrade','xhttp')):
            self.create(name=net,port=9200+index,network=net,sni=self.alias,path='/path')
            row=self.store.data['items'][-1]
            user=row['clients'][0]
            uri=urlsplit(profile(row,user,self.domain))
            self.assertEqual(uri.hostname,self.domain)
            self.assertEqual(parse_qs(uri.query)['host'],[self.alias])
            stream=json.loads(profile(row,user,self.domain,'xray'))['outbounds'][0]['streamSettings']
            self.assertEqual(stream[net+'Settings']['host'],self.alias)
            self.assertNotIn('host',self.core.applied['inbounds'][-1]['streamSettings'][net+'Settings'])
            yaml=proxy_from_yaml(profile(row,user,self.domain,'clash'))
            self.assertEqual(yaml['xhttp-opts']['host'] if net=='xhttp' else yaml['ws-opts']['headers']['Host'],
                             self.alias)

    def test_https_and_hysteria(self):
        for index,proto in enumerate(('http','mixed','hysteria')):
            address='2001:db8::21' if proto=='hysteria' else ''
            self.create(name=proto,port=9300+index,protocol=proto,sni=self.alias,address=address)
            row=self.store.data['items'][-1]
            user=row['clients'][0]
            uri=urlsplit(profile(row,user,self.domain))
            self.assertEqual(uri.hostname,address or self.alias)
            yaml=proxy_from_yaml(profile(row,user,self.domain,'clash'))
            self.assertEqual((yaml['server'],yaml['sni']),(uri.hostname,self.alias))
            outbound=json.loads(profile(row,user,self.domain,'xray'))['outbounds'][0]
            self.assertEqual(outbound['settings']['address'],uri.hostname)
            self.assertEqual(outbound['streamSettings']['tlsSettings']['serverName'],self.alias)
            if proto=='hysteria':
                self.assertEqual(parse_qs(uri.query),dict(sni=[self.alias],alpn=['h3']))
                self.assertEqual(yaml['alpn'],['h3'])
            else:
                self.assertEqual(uri.scheme,'https')

    def test_reject_invalid_or_incompatible_fields(self):
        for field in ('host','address','sni','authority'):
            network='ws' if field=='host' else 'grpc' if field=='authority' else 'tcp'
            for bad in (None,1,[],{},'bad.example:443','https://bad.example','a.example\r\nHost:x',
                        'bad.example/@x','*.example.com','::1%en0','bad..example','999.8.9.1','\x00'):
                with self.subTest(field=field,value=bad):
                    self.reject(network=network,**{field:bad})
        for fields in (dict(sni='192.0.2.1'),dict(sni='wrong.example.test'),dict(sni='a.b.edge.example.test'),
                       dict(host='test.example'),dict(network='ws',authority='rpc.example'),
                       dict(authority='rpc.example'),dict(network='grpc',path='/invalid'),
                       dict(network='grpc',multiMode='true'),dict(multiMode=True),
                       dict(network='grpc',alpn='http/1.1'),dict(network='ws',alpn='h2'),
                       dict(network='ws',host='2001:db8::1'),dict(network='xhttp',alpn='h3'),
                       dict(network='kcp',fingerprint='chrome'),dict(protocol='http',fingerprint='chrome'),
                       dict(protocol='mixed',address='other.example'),dict(protocol='hysteria',alpn='h2'),
                       dict(protocol='hysteria',fingerprint='chrome'),dict(fingerprint='unsafe'),
                       dict(fingerprint=True),dict(alpn=None),dict(alpn=['h2']),dict(alpn='h3'),
                       dict(address='0.0.0.0'),dict(address='::'),dict(address='224.0.0.1')):
            with self.subTest(fields=fields):
                self.reject(**fields)
        with patch.dict(os.environ,SSL_CERT_FILE=str(self.tls/'missing.pem')):
            self.reject(sni=self.alias)

    def test_legacy_migration_backup_and_transport_change(self):
        result=self.create(network='ws',path='/old',host='front.example.test',fingerprint='edge')
        state=copy.deepcopy(self.store.data)
        legacy=state['items'][0]
        for key in ('address','sni','host','authority','multiMode','fingerprint','alpn'):
            del legacy[key]
        before=copy.deepcopy(state)
        Store.validate_state(state,self.domain,self.tls)
        self.assertEqual(state,before)
        self.store.path.write_text(json.dumps(state))
        loaded=Store(self.store.path.parent,Fake(),self.domain,self.tls)
        row=loaded.data['items'][0]
        self.assertEqual(row['sni'],'')
        self.assertFalse(row['multiMode'])
        uri=urlsplit(profile(row,row['clients'][0],self.domain))
        self.assertEqual((uri.hostname,parse_qs(uri.query)['host']),(self.domain,[self.domain]))
        for fields in (dict(host='https://invalid.example'),dict(multiMode=True),dict(alpn='h3'),
                       dict(sni='evil\n.example'),dict(fingerprint='invalid'),dict(address='a.example:443')):
            with self.assertRaises(Invalid):
                Store.validate_state(dict(state,items=[dict(legacy,**fields)]),self.domain,self.tls)
        self.change('inbound',id=result['id'],name='Changed',protocol='vless',network='tcp',port=8443,
                    enabled=True,limit=0,expiry=0)
        updated=self.store.data['items'][0]
        self.assertEqual((updated['host'],updated['path'],updated['fingerprint']),('','',''))
