"""Build an isolated one-client TDOA mission with an actual AI receiver."""
import argparse
import copy
import importlib.util
import math
from pathlib import Path
from zipfile import ZipFile

from lupa.lua51 import LuaRuntime

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('tracks_builder',ROOT/'scripts/build-tracks-mission.py')
base=importlib.util.module_from_spec(spec); spec.loader.exec_module(base)


def configure(mission):
    if mission.get('theatre')!='MarianaIslands':
        raise ValueError('Use the Marianas Growler test template')
    countries=list(mission['coalition']['blue']['country'].values())
    owner=None
    for country in countries:
        for group in country.get('plane',{}).get('group',{}).values():
            for unit in group['units'].values():
                if unit.get('name')=='[EA-18G]1-1' and unit.get('skill')=='Client':
                    owner=(country,group,unit)
    if not owner: raise ValueError('Template must contain client [EA-18G]1-1')
    radars=[]
    for country in mission['coalition']['red']['country'].values():
        for group in country.get('vehicle',{}).get('group',{}).values():
            radars.extend(group['units'].values())
    radar=next((u for u in radars if u.get('type')=='S-300PS 64H6E sr'),None)
    if not radar or len(radars)<3: raise ValueError('Template must contain the three SA-10 radars')
    country,group,unit=owner
    north,east=radar['x']-55000,radar['y']-20000
    unit.update(x=north,y=east,alt=10000,speed=220,heading=0,psi=0)
    group.update(x=north,y=east,lateActivation=False,uncontrolled=False)
    point=copy.deepcopy(group['route']['points'][1])
    point.update(x=north,y=east,alt=10000,alt_type='BARO',speed=220,
        type='Turning Point',action='Turning Point',ETA=0,ETA_locked=False,speed_locked=True,
        task=dict(id='ComboTask',params=dict(tasks={})))
    finish=copy.deepcopy(point); finish.update(x=north+35000,name='END TEST LEG - TURN BACK')
    group['route']['points']={1:point,2:finish}
    ids=[]
    def scan(value):
        if isinstance(value,dict):
            for k,v in value.items():
                if k in ('unitId','groupId') and isinstance(v,(int,float)): ids.append(v)
                scan(v)
    scan(mission)
    next_id=int(max(ids,default=100))+1
    planes=country['plane']['group']
    partner_point=copy.deepcopy(point); partner_point['y']=east+40000
    partner_finish=copy.deepcopy(partner_point); partner_finish['x']=north+35000
    partner_return=copy.deepcopy(partner_point)
    planes[max(planes,default=0)+1]=dict(
        name='ESM TEST AI receiver',groupId=next_id,hidden=False,task='Nothing',
        lateActivation=False,uncontrolled=False,start_time=0,x=north,y=east+40000,
        route=dict(points={1:partner_point,2:partner_finish,3:partner_return}),
        units={1:dict(name='[EA-18G]1-4',unitId=next_id+1,type='F-16C_50',skill='High',
            x=north,y=east+40000,alt=10000,alt_type='BARO',speed=220,heading=0,psi=0,
            callsign={1:2,2:1,3:4,'name':'Springfield14'},onboard_num='014',
            payload=dict(pylons={},fuel=3104,chaff=60,flare=60,gun=0))})
    mission['start_time']=36000
    return dict(version=1,enabled=True,busy=False,unitName='[EA-18G]1-4',ownerName='[EA-18G]1-1')


def existing_pair(mission):
    """Use a named AI wingman without changing flight plans or loadouts."""
    owner, peer = '[EA-18G]1-1', '[EA-18G]1-2'
    units = {}
    for country in mission['coalition']['blue']['country'].values():
        for group in country.get('plane', {}).get('group', {}).values():
            for unit in group['units'].values():
                name = unit.get('name')
                if name in (owner, peer):
                    if name in units or unit.get('type') != 'EA-18G':
                        raise ValueError(f'Expected a unique EA-18G named {name}')
                    units[name] = unit
    if units.get(owner, {}).get('skill') not in ('Client', 'Player'):
        raise ValueError(f'Expected a player slot named {owner}')
    if units.get(peer, {}).get('skill') not in ('Average', 'Good', 'High', 'Excellent', 'Random'):
        raise ValueError(f'Expected an AI wingman named {peer}')
    return dict(version=1, enabled=True, busy=False, unitName=peer, ownerName=owner)


def build(template,output,*,existing_wingman=False):
    if template.resolve()==output.resolve() or output.exists():
        raise ValueError('Use a new, separate mission output filename')
    lua=LuaRuntime()
    load=lua.eval('''function(source,name) local sandbox={}; setfenv(assert(loadstring(source)),sandbox)(); return sandbox[name] end''')
    with ZipFile(template) as archive:
        if len(archive.namelist())!=len(set(archive.namelist())): raise ValueError('Duplicate mission members')
        script=[n for n in archive.namelist() if n.endswith('/Growler_AEA_Script.lua')]
        if len(script)!=1: raise ValueError('Expected one integrated adapter')
        mission=base.read_table(load(archive.read('mission').decode('utf-8-sig'),'mission'))
        config=existing_pair(mission) if existing_wingman else configure(mission)
        resource=base.read_table(load(archive.read('l10n/DEFAULT/mapResource').decode('utf-8-sig'),'mapResource'))
        key='ResKey_GrowlerSoloESMTest'
        if (key in resource or 'Growler_ESM_Test.lua' in resource.values()
                or 'l10n/DEFAULT/Growler_ESM_Test.lua' in archive.namelist()):
            raise ValueError('Template already contains the solo ESM helper')
        resource[key]='Growler_ESM_Test.lua'
        action='a_do_script_file(getValueResourceByKey("'+key+'")); '
        loaders=[(i,k) for k,v in resource.items() if v=='Growler_AEA_Script.lua'
                 for i,text in mission['trig']['actions'].items()
                 if f'a_do_script_file(getValueResourceByKey("{k}"))' in text]
        if len(loaders)!=1: raise ValueError('Expected one adapter startup action')
        loader,adapter_key=loaders[0]
        rule=mission['trigrules'][loader]
        if not any(a.get('file')==adapter_key for a in rule['actions'].values()):
            raise ValueError('Adapter trigger and editor rule differ')
        mission['trig']['actions'][loader]=action+mission['trig']['actions'][loader]
        actions=rule['actions']
        rule['actions']={1:dict(predicate='a_do_script_file',file=key),**{i+1:v for i,v in actions.items()}}
        dictionary=base.read_table(load(archive.read('l10n/DEFAULT/dictionary').decode('utf-8-sig'),'dictionary'))
        if existing_wingman:
            dictionary[mission['sortie']]=mission['theatre']+' Growler AI TDOA test'
            description=mission['descriptionText']
            dictionary[description]=(
                'AI TDOA TEST. Fly [EA-18G]1-1. AI [EA-18G]1-2 is a simulated receiver. '
                'Check F10 > ESM TEST for partner status. Use FLIGHT sharing and select '
                'a TDOA slot. Timing fixes depend on geometry.\n'+dictionary.get(description,''))
        else:
            dictionary[mission['sortie']]='Marianas Growler SOLO TDOA TEST'
            dictionary[mission['descriptionText']]=(
                'ONE-CLIENT TEST. Use [EA-18G]1-1. AI [EA-18G]1-4 is a SIMULATED receiver, not a client. '
                'Start airborne at 32800 ft, 428 KTAS, northbound. Maintain the 35 km route leg for the first 150 seconds. '
                'Partner starts 40 km (21.6 NM) to your right, at equal altitude and speed. '
                'Keep jammer TX OFF. ESM SETUP: BALANCED, ALL THREATS, ALL ROUND, FLIGHT. '
                'Without manual TDOA, expect cooperative AoA only. Select Big Bird in TDOA SLOT 1, '
                'then Clam Shell or Flap Lid in SLOT 2. STATUS should show TDOA ACTIVE when geometry permits. '
                'F10 ESM TEST provides partner slot usage, BUSY/FREE and ENABLED/DISABLED. '
                'No spare slot means no acceptance. Disabled receiver must stop contributing. '
                'This tests mission-side cooperation, not a second client network or VR headset.')
        adapter=(ROOT/'dcs/Growler_AEA_Script.lua').read_bytes()
        helper=('GROWLER_ESM_TEST = '+base.as_lua(config)+'\n').encode()+ (ROOT/'dcs/Growler_ESM_Test.lua').read_bytes()
        replacements={'mission':('mission = '+base.as_lua(mission)).encode(),
            'l10n/DEFAULT/dictionary':('dictionary = '+base.as_lua(dictionary)).encode(),
            'l10n/DEFAULT/mapResource':('mapResource = '+base.as_lua(resource)).encode(),
            script[0]:adapter,'l10n/DEFAULT/Growler_ESM_Test.lua':helper}
        for name in ('mission','l10n/DEFAULT/dictionary','l10n/DEFAULT/mapResource'):
            load(replacements[name].decode(),{'mission':'mission','l10n/DEFAULT/dictionary':'dictionary','l10n/DEFAULT/mapResource':'mapResource'}[name])
        lua.eval('function(s) return assert(loadstring(s)) end')(helper.decode())
        output.parent.mkdir(parents=True,exist_ok=True)
        with ZipFile(output,'x') as target:
            for entry in archive.infolist(): target.writestr(entry,replacements.pop(entry.filename,archive.read(entry.filename)))
            for name,data in replacements.items(): target.writestr(name,data)
    with ZipFile(output) as target:
        if target.testzip() is not None or target.read(script[0])!=adapter: raise ValueError('Mission verification failed')
    return config


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('template',type=Path); parser.add_argument('output',type=Path)
    parser.add_argument('--existing-wingman', action='store_true',
                        help='Use existing EA-18G player 1-1 and AI 1-2 on the original route')
    args=parser.parse_args()
    build(args.template,args.output,existing_wingman=args.existing_wingman)
    print(args.output.resolve())
