"""Render layout previews from the actual Lua widget tree and skins.

Uses a simulated server state and Qt to approximate DCS text rendering. These
images are layout previews, not screenshots of the native DCS renderer.
Run from the project root with PySide6 and lupa available.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter


def color(value):
    value=str(value or '0x101820ff')
    result=QColor('#'+value[2:8])
    result.setAlpha(int(value[8:10] or 'ff',16))
    return result


def render(fixture, page, output, select_page=True):
    tab="HSD" if page=="MAP" else page
    if select_page:
        fixture.lua.execute(f"findButton('{tab}').click()")
    width,height=fixture.lua.eval('window.width'),fixture.lua.eval('window.height')
    header=round(20*width/660)
    image=QImage(width,height,QImage.Format.Format_ARGB32)
    image.fill(QColor('#101820'))
    painter=QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setPen(QColor('#344654'))
    painter.drawRect(0,0,width-1,height-1)
    font=QFont('Segoe UI'); font.setPixelSize(11); painter.setFont(font)
    painter.setPen(QColor('#9aafbd'))
    # The native dialog keeps a blank draggable title strip.
    visible=[]
    transfer=any(w['visible'] and w['text']=='DATA TRANSFER IN PROGRESS'
                 for _,w in fixture.lua.globals().widgets.items())
    for _,widget in fixture.lua.globals().widgets.items():
        if not widget['visible']: continue
        b=widget['bounds']
        rect=QRect(b['x'],b['y']+header,b['w'],b['h'])
        assert 0<=b['x'] and 0<=b['y'] and rect.right()<width and rect.bottom()<height, f'Outside window: {widget["text"]} {rect} ({width}x{height})'
        if widget['_mapLine']:
            # Preview the actual Static picture transform, not ideal scene endpoints.
            picture=widget['skin']['skinData']['states']['released'][1]['picture']
            painter.save()
            painter.translate(b['x'],b['y']+header)
            painter.rotate(-widget['angle'])
            painter.fillRect(QRect(0,0,int(picture['size']['horz']),int(picture['size']['vert'])),color(picture['color']))
            painter.restore()
            continue
        # The full-panel transfer surface intentionally sits behind its text.
        transfer_background=transfer and widget['kind']=='Button' and widget['text']==''
        if not widget['_mapLayer'] and not widget['_esmLayer'] and not transfer_background:
            for previous in visible:
                assert not previous.intersects(rect),f'Overlapping widgets on {page}: {widget["text"]} {rect} with {previous}'
            visible.append(rect)
        state='released' if widget['enabled'] else 'disabled'
        skin=widget['skin']['skinData']['states'][state][1]
        background=skin['bkg']
        if background:
            painter.fillRect(rect,color(background['center_center']))
            painter.setPen(color(background['center_top']))
            painter.drawRect(rect.adjusted(0,0,-1,-1))
        text=skin['text']
        font=QFont('Segoe UI'); font.setBold(True); font.setStretch(85)
        font.setPixelSize(int(text['fontSize']))
        painter.setFont(font); painter.setPen(color(text['color']))
        is_button=widget['kind']=='Button'
        flags=Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignHCenter if is_button else Qt.AlignmentFlag.AlignLeft)
        if widget['skin']['skinData']['params']['textWrapping']:
            flags |= Qt.TextFlag.TextWordWrap
        else:
            flags |= Qt.TextFlag.TextSingleLine
        padding=0 if widget['_mapLayer'] else 8
        painter.drawText(rect.adjusted(padding,1,-padding,-1),flags,str(widget['text']))
    painter.end()
    assert image.save(str(output))


def render_track_views(fixture, status, output):
    """Layout samples for the passive tracker, including unbounded bearings."""
    import copy
    status = {**status, 'xmit': False, 'esmTrackVersion': 1}
    status['jammedSams'] = fixture.lua.table_from([])
    snapshot = dict(version=2, trackVersion=1, available=True, unit=status['unit'],
        ownship=dict(northM=0, eastM=0, headingDeg=35), time=100, total=3, omitted=0,
        contacts=[
            dict(name='SA10-1', displayName='Flap Lid', selected=True, northM=20*1852, eastM=12*1852,
                 track=dict(id='T1', quality=2, age=0, state='FRESH', looks=4, geometry=18,
                            ellipse=dict(majorM=9000, minorM=1000, headingDeg=25))),
            dict(name='SA10-4', displayName='Big Bird', selected=False, northM=32*1852, eastM=-12*1852,
                 track=dict(id='T2', quality=3, age=2, state='FRESH', looks=10, geometry=40,
                            ellipse=dict(majorM=2800, minorM=650, headingDeg=-35))),
            dict(name='Early warning radar', displayName='Box Spring', selected=False,
                 track=dict(id='T3', quality=1, age=0, state='FRESH', looks=1,
                            bearing=dict(northM=-2000, eastM=3000, deg=290))),
        ])
    targets = [dict(name=c['name'], displayName=c['displayName'], selected=c['selected']) for c in snapshot['contacts']]

    def update(data):
        fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
        fixture.update(status=status, tactical=data, targets=targets, message='')

    update(snapshot)
    render(fixture, 'MAP', output/'01-tracks.png')
    fixture.lua.execute("findButton('EXPAND x4').click(); findMapTarget('SA10-1').click()")
    render(fixture, 'MAP', output/'02-track-expanded.png')
    fixture.lua.execute("findButton('RETURN').click(); findButton('N UP').click()")
    render(fixture, 'MAP', output/'03-tracks-heading-up.png')
    fixture.lua.execute("findButton('DCNTR').click()")
    stale = copy.deepcopy(snapshot)
    for contact in stale['contacts']:
        contact['track'].update(state='STALE', age=75, quality=1)
        if 'ellipse' in contact['track']:
            contact['track']['ellipse']['majorM'] *= 1.5
    update(stale)
    render(fixture, 'MAP', output/'04-stale-tracks.png')
    dense = copy.deepcopy(snapshot)
    dense['contacts'] = []
    for i in range(12):
        contact = copy.deepcopy(snapshot['contacts'][i % 2])
        contact.update(name=f'Radar {i:02}', displayName='Experimental long emitter label' if i % 3 == 0 else 'Big Bird',
                       northM=(12+i//4*9)*1852, eastM=(-24+i%4*16)*1852, selected=i<2)
        contact['track']['id'] = f'T{i+1}'
        dense['contacts'].append(contact)
    dense['total'] = 12
    targets = [dict(name=c['name'], displayName=c['displayName'], selected=c['selected']) for c in dense['contacts']]
    update(dense)
    render(fixture, 'MAP', output/'05-dense-tracks.png')
    fixture.lua.execute('window:setSize(396,720)')
    render(fixture, 'MAP', output/'06-dense-small.png')
    fixture.lua.execute('window:setSize(990,1080)')
    render(fixture, 'MAP', output/'07-dense-large.png')
    fixture.lua.execute('window:setSize(660,720)')
    targets = [dict(name=c['name'], displayName=c['displayName'], selected=c['selected']) for c in snapshot['contacts']]
    bearing = copy.deepcopy(snapshot)
    bearing['contacts'] = [snapshot['contacts'][2]]
    bearing['total'] = 1
    update(bearing)
    render(fixture, 'MAP', output/'08-bearing-only.png')
    targets = []
    update({**snapshot, 'contacts': [], 'total': 0})
    render(fixture, 'MAP', output/'09-empty-tracks.png')
    update(dict(available=False, message='Relay unavailable; tracks hidden'))
    render(fixture, 'MAP', output/'10-disconnected.png')
    links='\n'.join(f'- [{name.stem}]({name.name})' for name in sorted(output.glob('*.png')))
    (output/'README.md').write_text('# ESM track previews\n\n'
        'Generated Qt layout previews from the native Lua widgets using fictional track snapshots. '
        'Amber outlines show simulated 95% uncertainty. Dimensions are full major/minor diameters. '
        'A question mark identifies a bearing-only contact with unknown range. '
        'These images cover normal, expanded, heading-up, stale, dense, resized, bearing-only, empty and disconnected views. '
        'Live DCS terrain and headset checks are pending.\n\n'+links+'\n\n'
        'Regenerate with `python docs/render_native_ui.py --tracks --output-dir screenshots/tracks`.\n', encoding='utf-8')
    print(f'PASS: ten ESM track layout previews saved to {output}')


def render_track_progress(fixture, status, output):
    """Show actual estimator output along the generated mission's route."""
    import math
    from lupa.lua51 import LuaRuntime, lua_type

    source=Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
    start=source.index('-- Passive local AoA tracker.')
    end=source.index('local function vrCommand(',start)
    sensor=LuaRuntime(unpack_returned_tuples=True)
    sensor.execute('timer={}\n'+source[start:end]+'\ntracker=vrTracks')
    tracker=sensor.globals().tracker
    tuning=tracker.tuning
    bias=math.radians(tuning.biasDeg)*(tracker.noise()+tracker.noise())
    track=sensor.table_from(dict(id='T1',category='SAM',firstSeen=0,looks=[]),recursive=True)
    status={**status,'xmit':False,'jammedSams':fixture.lua.table_from([])}

    def plain(value):
        return {key:plain(item) for key,item in value.items()} if lua_type(value)=='table' else value

    for elapsed in range(0,241,2):
        north,east=473447.77737524+220.97222222222*elapsed,202514.26340074
        noise,sigma=tracker.measurementSigma(track)
        angle=math.atan2(107388.74066074-east,512377.24042164-north)+bias+math.radians(noise)*tracker.noise()
        tracker.observe(track,sensor.table_from(dict(n=north,e=east,time=elapsed,angle=angle,
                                                     sigma=math.radians(sigma))))
        if elapsed not in (0,6,20,90,240):
            continue
        summary=plain(tracker.summary(track,elapsed))
        contact=dict(name='SA10-4',displayName='Big Bird',selected=True,track=summary)
        for key in ('northM','eastM'):
            if key in summary:
                contact[key]=summary.pop(key)
        snapshot=dict(version=2,trackVersion=1,available=True,unit=status['unit'],time=elapsed,
                      ownship=dict(northM=north,eastM=east,headingDeg=0),contacts=[contact],total=1,omitted=0)
        fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
        fixture.update(status=status,tactical=snapshot,targets=[dict(name='SA10-4',displayName='Big Bird',selected=True)],message='')
        render(fixture,'MAP',output/f'track-{elapsed:03}s.png')
    fixture.lua.execute("findButton('EXPAND x4').click(); findMapTarget('SA10-4').click()")
    render(fixture,'MAP',output/'track-240s-expanded.png')
    fixture.lua.execute("findButton('RETURN').click()")
    spec=importlib.util.spec_from_file_location('radar_fixture',Path('tests/test_radar_jamming.py'))
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    receivers=module.RadarJammingTests(); receivers.setUp()
    receivers.lua.execute("state.xmit=false; peer.xmit=false; jet.z=-20000; wing.z=20000; pick(state,'Flap Lid')")
    import json
    for elapsed in range(0,151,2):
        receivers.lua.execute(f'jet.x={elapsed*220}; wing.x={elapsed*220}; sampleTracks({100+elapsed})')
        if elapsed not in (0,8,24,76,150):
            continue
        snapshot=json.loads(receivers.lua.globals().snapshot())
        fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
        fixture.update(status={**status,'unit':snapshot['unit']},tactical=snapshot,
                       targets=json.loads(receivers.lua.globals().targets()),message='')
        render(fixture,'MAP',output/f'cooperative-{elapsed:03}s.png')
    links='\n'.join(f'- [{name.stem}]({name.name})' for name in sorted(output.glob('*.png')))
    (output/'README.md').write_text('# Faster track progression\n\n'
        'Generated Qt layout previews using actual Lua estimator output for a continuously emitting '
        'stationary radar and the test mission northbound flight at 220.97 m/s, followed by two cooperating '
        'receivers separated by 40 km and using synthetic TDOA. Times are simulation '
        'seconds since the first observation. These are synthetic inputs and Qt rendering. '
        'Live DCS and headset timing remains pending.\n\n'+links+'\n\n'
        'Regenerate with `python docs/render_native_ui.py --track-progress --output-dir screenshots/track-speed`.\n',encoding='utf-8')
    print(f'PASS: eleven local/cooperative track previews saved to {output}')


def render_guide_views(fixture,status,output):
    import copy
    status={**status,'xmit':False,'jammedSams':fixture.lua.table_from([])}
    snapshot=dict(version=2,trackVersion=1,available=True,unit=status['unit'],
        ownship=dict(northM=0,eastM=0,headingDeg=35),total=1,omitted=0,
        contacts=[dict(name='SA10-4',displayName='Big Bird',northM=25*1852,eastM=8*1852,selected=True,
            track=dict(id='T1',quality=2,state='FRESH',age=0,
                       ellipse=dict(majorM=9000,minorM=1800,headingDeg=20)))])
    def update(data):
        fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
        fixture.update(status=status,tactical=data,targets=[dict(name=c['name'],displayName=c.get('displayName'),
            selected=c.get('selected',False)) for c in data.get('contacts',[])],message='')
    update(snapshot)
    render(fixture,'MAP',output/'01-guide-off.png')
    fixture.lua.execute("findButton('GUIDE OFF').click()")
    render(fixture,'MAP',output/'02-guide-on.png')
    fixture.lua.execute("findButton('N UP').click()")
    render(fixture,'MAP',output/'03-heading-up.png')
    fixture.lua.execute("findButton('DCNTR').click(); findButton('EXPAND x4').click(); findMapTarget('SA10-4').click()")
    render(fixture,'MAP',output/'04-expanded-own-outside.png')
    fixture.lua.execute("findButton('RETURN').click()")
    bearing=copy.deepcopy(snapshot)
    contact=bearing['contacts'][0]
    contact.pop('northM'); contact.pop('eastM'); contact['track'].pop('ellipse')
    contact['track'].update(quality=1,bearing=dict(northM=0,eastM=0,deg=20))
    update(bearing)
    render(fixture,'MAP',output/'05-bearing-only.png')
    stale=copy.deepcopy(snapshot); stale['contacts'][0]['track'].update(state='STALE',age=45)
    update(stale)
    render(fixture,'MAP',output/'06-stale-guide-hidden.png')
    dense=copy.deepcopy(snapshot)
    dense['contacts']=[]; dense['total']=12
    for i in range(12):
        c=copy.deepcopy(snapshot['contacts'][0]); c.update(name=f'Radar {i:02}',
            displayName='Experimental long emitter label' if i%3==0 else 'Big Bird',
            northM=(12+i//4*9)*1852,eastM=(-24+i%4*16)*1852,selected=i<2)
        c['track']['id']=f'T{i+1}'; dense['contacts'].append(c)
    update(dense)
    render(fixture,'MAP',output/'07-dense-guide.png')
    fixture.lua.execute('window:setSize(396,720)')
    render(fixture,'MAP',output/'08-small.png')
    fixture.lua.execute('window:setSize(990,1080)')
    render(fixture,'MAP',output/'09-large.png')
    fixture.lua.execute('window:setSize(660,720)')
    update({**snapshot,'contacts':[],'total':0})
    render(fixture,'MAP',output/'10-empty.png')
    update(dict(available=False,message='Waiting for fresh tracks',contacts=[]))
    render(fixture,'MAP',output/'11-disconnected.png')
    links='\n'.join(f'- [{p.stem}]({p.name})' for p in sorted(output.glob('*.png')))
    (output/'README.md').write_text('# ESM flight guide previews\n\n'
        'Generated Qt layout previews from the native Lua widgets and synthetic track data. '
        'The purple dashed arrow shows a lateral baseline for the focused fresh track. '
        'Guide OFF is the default. Native DCS terrain and headset checks remain pending.\n\n'+links+'\n\n'
        'Regenerate with `python docs/render_native_ui.py --esm-guide --output-dir screenshots/esm-guide`.\n',encoding='utf-8')
    print(f'PASS: eleven flight guide previews saved to {output}')


def render_esm_settings(fixture, status, output):
    """Native popup layouts with actual mission reports and simulated DCS."""
    spec=importlib.util.spec_from_file_location('esm_fixture',Path('tests/test_radar_jamming.py'))
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    server=module.RadarJammingTests(); server.setUp()
    fixture.lua.execute("window:setSize(660,720)")
    server.lua.execute("state.xmit=false; peer.xmit=false; jet.getCallsign=function() return 'Enfield11' end; wing.getCallsign=function() return 'Springfield12' end; jet.z=-20000; wing.z=20000; sampleTracks(100)")
    api=server.lua.globals().GROWLER_AEA_VR_API
    target=server.lua.eval('state.esm.tracks["Flap Lid"].id')
    other=server.lua.eval('state.esm.tracks["Clam Shell"].id')
    bearing_targets=json.loads(api.targets('Alpha'))
    def command(action,value):
        reply=json.loads(api.command('Alpha',action,value)); assert reply['ok'],reply
    command('esm_focus',target)
    command('esm_focus1',target); command('esm_focus2',other)
    command('esm_tdoa1',target); command('esm_tdoa2',other)
    server.lua.execute('for t=2,90,2 do jet.x=t*220; wing.x=t*220; sampleTracks(100+t) end')
    def update(overrides=None,pilot='Alpha'):
        current={**status,**json.loads(api.status(pilot)),'esmSettingsTransportVersion':4}
        if overrides: current.update(overrides)
        fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
        fixture.update(status=current,targets=json.loads(api.targets(pilot)),message='',jet=dict(available=True,busy=False,message=''),tactical=json.loads(api.map(pilot)))
    def view(section,name):
        fixture.lua.execute("findButton('ESM').click()")
        fixture.lua.execute(f"findButton('{section}').click()")
        save(name)
    def open_drop(action):
        fixture.lua.execute(f"for _,w in ipairs(widgets) do if w._growlerDropdownAction=='{action}' then w.click(); break end end")
    names=[]
    def save(name):
        render(fixture,'ESM',output/name); names.append(name)
    update(); render(fixture,'EMITTERS',output/'45-emitter-tracks.png'); names.append('45-emitter-tracks.png')
    fixture.lua.execute("findButton('SEND TO JET').click()")
    render(fixture,'EMITTERS',output/'46-emitter-estimate-transfer.png'); names.append('46-emitter-estimate-transfer.png')
    fixture.lua.execute("findButton('Cancel jet').click()")
    current={**status,**json.loads(api.status('Alpha')),'esmSettingsTransportVersion':4}
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    fixture.update(status=current,targets=bearing_targets,message='',jet=dict(available=True,busy=False,message=''),tactical=json.loads(api.map('Alpha')))
    fixture.lua.execute("findButton('SEND TO JET').click()")
    render(fixture,'EMITTERS',output/'47-bearing-only-transfer-disabled.png'); names.append('47-bearing-only-transfer-disabled.png')
    render(fixture,'MAP',output/'48-hsd-after-unresolved-transfer.png'); names.append('48-hsd-after-unresolved-transfer.png')
    fixture.lua.execute("findButton('EMITTERS').click(); findButton('Cancel jet').click()")
    update()
    view('SETUP','16-esm-setup.png'); view('STATUS','17-esm-status.png')
    command('esm_task','FOCUS'); server.lua.execute('sampleTracks(192)'); update(); view('SETUP','18-esm-focus.png')
    open_drop('esm_focus1'); save('19-esm-track-dropdown.png')
    fixture.lua.execute("findButton('CANCEL').click()")
    open_drop('esm_plan'); fixture.lua.execute("findButton('CUSTOM WATCHLIST').click()")
    save('20-esm-watchlist-modal.png')
    fixture.lua.execute("findButton('CANCEL').click()")
    fixture.lua.execute('window:setSize(396,720)'); save('21-esm-small.png')
    fixture.lua.execute('window:setSize(990,1080)'); save('22-esm-large.png')
    fixture.lua.execute('window:setSize(660,720)')
    command('esm_memory','HOLD'); server.lua.execute('a.radar=false; b.radar=false; c.radar=false; sampleTracks(232)')
    update(); view('STATUS','23-esm-held-silent.png')
    update({'esmSettingsVersion':0,'esm':{}}); view('SETUP','24-esm-update-required.png')
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    fixture.update(ready=False,status={},targets=[],message='Relay unavailable')
    view('SETUP','25-esm-offline.png')
    server.lua.execute('a.radar=true; b.radar=true; c.radar=true; for t=234,266,2 do jet.x=(90+t-232)*220; wing.x=jet.x; sampleTracks(t) end')
    update(pilot='Bravo'); view('SETUP','26-esm-shared-by.png')
    fixture.lua.execute("findButton('HSD').click()")
    render(fixture,'MAP',output/'27-hsd-tdoa-shared.png'); names.append('27-hsd-tdoa-shared.png')
    server.lua.execute('wing.z=jet.z+1000; sampleTracks(274)')
    update(pilot='Bravo'); render(fixture,'MAP',output/'28-hsd-tdoa-waiting.png'); names.append('28-hsd-tdoa-waiting.png')
    fixture.lua.execute('window:setSize(396,720)')
    render(fixture,'MAP',output/'29-hsd-tdoa-small.png'); names.append('29-hsd-tdoa-small.png')
    fixture.lua.execute('window:setSize(660,720)')
    view('SETUP','30-esm-threat-categories.png'); open_drop('esm_plan'); save('31-esm-threat-dropdown.png')
    fixture.lua.execute("findButton('CANCEL').click()")
    # Exercise completion and alerts through actual mission requests and samples.
    command('esm_task','BALANCED'); command('esm_goal','Q4'); command('esm_events','0')
    update(pilot='Alpha')
    command('esm_tdoa1',target)
    server.lua.execute('jet.z=-20000; wing.z=20000')
    for t in range(276,400,2):
        server.lua.execute(f'jet.x={(t-276)*220}; wing.x=jet.x; sampleTracks({t})')
        if server.lua.eval('state.esm.jobs[1] and state.esm.jobs[1].completed~=nil'): break
    assert server.lua.eval('state.esm.jobs[1].completed~=nil'),'Completion preview never reached Q4'
    update(); view('TDOA','32-esm-tdoa-complete.png')
    save('35-esm-fix-ready.png')
    update(pilot='Bravo'); view('TDOA','41-esm-shared-completion.png')
    request=server.lua.eval('state.esm.jobs[1].id')
    command('esm_tdoa_finish',request+':HOLD')
    update(); view('TDOA','42-esm-holding-tdoa.png')
    command('esm_events','1'); update(); view('EVENTS','33-esm-events.png')
    fixture.lua.execute('window:setSize(396,720)'); save('37-esm-events-small.png')
    fixture.lua.execute('window:setSize(660,720)')
    command('esm_events','0'); update(); view('OPTIONS','34-esm-options.png')
    fixture.lua.execute("findButton('TDOA').click()")
    fixture.lua.execute('window:setSize(396,720)'); save('38-esm-tdoa-small.png')
    fixture.lua.execute('window:setSize(660,720)')
    fixture.lua.execute("findButton('HSD').click()")
    if fixture.lua.eval("findButton('GUIDE OFF')~=nil"):
        fixture.lua.execute("findButton('GUIDE OFF').click()")
    render(fixture,'MAP',output/'36-hsd-cooperative-guide.png'); names.append('36-hsd-cooperative-guide.png')
    command('esm_tdoa_finish',server.lua.eval('state.esm.jobs[1].id')+':RELEASE')
    update(); view('TDOA','39-esm-released-fix.png')
    server.lua.execute('wing.z=jet.z+1000; for t=now+2,now+6,2 do sampleTracks(t) end')
    update(); render(fixture,'MAP',output/'44-hsd-increase-separation.png'); names.append('44-hsd-increase-separation.png')
    empty={**json.loads(api.status('Alpha'))['esm'],'events':[],'eventPage':1,'eventTotal':0}
    update({'esm':empty}); view('EVENTS','40-esm-events-empty.png')
    server.lua.execute("wing.pilot=nil; GROWLER_ESM_TEST={version=1,enabled=true,busy=true,unitName=wing.name,ownerName=jet.name,lastAction='Partner slots BUSY (2 of 2)'}; sampleTracks(now+2)")
    update(); view('TDOA','49-sim-partner-busy.png')
    server.lua.execute("GROWLER_ESM_TEST.enabled=false; GROWLER_ESM_TEST.lastAction='Partner DISABLED'; sampleTracks(now+2)")
    update(); view('TDOA','50-sim-partner-disabled.png')
    server.lua.execute("GROWLER_ESM_TEST.enabled=true; GROWLER_ESM_TEST.busy=false; GROWLER_ESM_TEST.lastAction='Partner slots FREE'; sampleTracks(now+2)")
    update(); view('TDOA','51-sim-partner-free.png')
    links='\n'.join(f'- [{name}]({name})' for name in names)
    (output/'ESM-README.md').write_text('# ESM dropdown previews\n\n'
        'Qt-generated native layout previews using actual mission reports against DCS fixtures. '
        'These are not live DCS or headset captures. Dropdowns use bounded native-button popup surfaces.\n\n'
        +links+'\n\nRegenerate with `python docs/render_native_ui.py --esm-settings '
        f'--output-dir {output.as_posix()}`.\n',encoding='utf-8')
    print('PASS: ESM/HSD TDOA layouts rendered with bounds/overlap checks.')


def render_jamming_views(fixture, status, output):
    """Exercise the actual pod controls with bounded fictional server reports."""
    import copy
    base={**status,**fixture.jamming_status(), 'missionVersion':'1.19',
          'loadout':'2xALQ249_1xALQ99','offPods':2,'defPods':1,'preset':'BALANCED','heat':42,
          'loadoutMessage':'Installed CJS pods: 2x ALQ-249 MID + 1x ALQ-99 LOW'}
    base['jammedSams']=[]
    base['jammingPods'][0]['used']=0
    base['jammingPods'][2].update(type='ALQ249_MID',capacity=2)
    names=[]

    def snapshot(filename, report=None, page='OPERATE', select=None, ready=True, width=660, message=''):
        fixture.lua.execute(f'window:setSize({width},{round(width*720/660)}); now=now+.3; hook.onSimulationFrame()')
        fixture.update(ready=ready,status=report or base,targets=[],message=message)
        fixture.lua.execute(f"findButton('{page}').click()")
        if select:
            fixture.lua.execute(f"findButton('{select}').click()")
        render(fixture,page,output/filename)
        names.append(filename)

    snapshot('01-barrage-midband.png')
    deception=copy.deepcopy(base)
    deception['jammingPods'][0].update(mode='DECEPTION',used=2,state='ACTIVE',analysis=0)
    snapshot('02-deception-analysis.png',deception)
    protect=copy.deepcopy(base)
    protect.update(loadout='3xALQ99',loadoutMessage='Installed CJS pods: 2x ALQ-99 HIGH + 1x ALQ-99 LOW')
    protect['jammingPods'][0].update(type='ALQ99_HIGH')
    protect['jammingPods'][2].update(type='ALQ99_HIGH',capacity=1,state='READY',analysis=100)
    snapshot('03-protect-highband.png',protect,select='P9 | ALQ-99 HIGH')
    snapshot('04-barrage-lowband.png',select='P6 | ALQ-99 LOW')
    manual=copy.deepcopy(base)
    manual.update(loadoutSource='MANUAL',loadoutAuto=False,
                  loadoutMessage='No CJS telemetry: select simulated pods manually.')
    snapshot('05-configure-manual.png',manual,page='CONFIGURE',select='P6 | ALQ-99 LOW')
    snapshot('06-configure-detected.png',base,page='CONFIGURE',select='P3 | ALQ-249 MID')
    empty=copy.deepcopy(base)
    empty.update(jammingPods=[],loadout='NONE',offPods=0,defPods=0,xmit=False,heat=0,
                 loadoutMessage='No CJS jammer pods installed.')
    snapshot('07-no-pods.png',empty)
    snapshot('08-stale-disabled.png',base,ready=False,message='EW state unavailable; refresh required')
    incompatible=copy.deepcopy(base)
    incompatible['jammingTransportVersion']=0
    snapshot('09-update-required.png',incompatible)
    snapshot('10-small-barrage.png',base,select='P3 | ALQ-249 MID',width=396)
    snapshot('11-small-deception.png',deception,select='P3 | ALQ-249 MID',width=396)
    snapshot('12-small-configure.png',manual,page='CONFIGURE',select='P6 | ALQ-99 LOW',width=396)
    omitted=copy.deepcopy(base)
    omitted['jamReportsOmitted']=4
    snapshot('13-omitted-reports.png',omitted,select='P3 | ALQ-249 MID')
    missing_detail={**base,**fixture.esm_status(detailOmitted=True)}
    missing_detail['esm'].pop('focus',None)
    snapshot('14-esm-detail-capacity.png',missing_detail,page='ESM')
    links='\n'.join(f'- [{name}]({name})' for name in names)
    (output/'README.md').write_text('# Per-pod jamming previews\n\n'
        'Generated from the current Lua widget tree and native skins using fictional, bounded server snapshots. '
        'These are Qt layout previews, not live DCS or headset captures. '
        'Normal views are 660 × 720; small views are 396 × 432 after proportional resizing. '
        'Pod state, channel use, analysis and heat remain server-authoritative.\n\n'
        +links+'\n\nRegenerate from the repository root with '
        '`python docs/render_native_ui.py --jamming --output-dir screenshots/new-jamming`.\n',encoding='utf-8')
    print('PASS: pod-control layouts rendered with bounds/overlap checks.')


def render_pod_card_views(fixture, status, output):
    """Render the production two/three-card layout, including channel popovers."""
    import copy
    base={**status, **fixture.jamming_status(), 'missionVersion':'1.23','f10Debug':True,
          'missionGeneration':'preview', 'slotId':'21', 'heat':10, 'offPods':1, 'defPods':1,
          'loadout':'2xALQ249', 'jammedSams':[], 'loadoutMessage':'Installed CJS pods: 2xALQ249'}
    p3=dict(id='P3',type='ALQ249_MID',mode='BARRAGE',role='ATTACK',band='X',power='NORM',
        heat=10,capacity=2,used=2,state='ACTIVE',analysis=0,
        channels=[['T11','Flap Lid','JAMMED',4,0,24],['T12','Clam Shell','REACQ',4,0,31]])
    p6=dict(id='P6',type='ALQ99_LOW',mode='BARRAGE',role='ATTACK',band='L_S',power='NORM',
        heat=12,capacity=2,used=2,state='ACTIVE',analysis=0,
        channels=[['T17','Big Bird','JAMMED',4,0,35],['T19','Dog Ear','SUPPRESSING',3,0,20]])
    p9=dict(id='P9',type='ALQ249_MID',mode='DECEPTION',role='PROTECT',band='X',power='NORM',
        heat=9,capacity=2,used=1,state='READY',analysis=0,
        channels=[['','','RECHARGE 7s'],['','','READY']])
    base['jammingPods']=[p3,p9]
    targets=[]
    for tid,label,band,quality,age,distance in [('T13','Hawk TR','X',4,0,28),('T12','Clam Shell','X',4,0,31),
            ('T17','Big Bird','L_S',5,0,35),('T28','Tor','X',4,18,19),('T31','Flap Lid','X',4,0,42)]:
        targets.append(dict(name='Radar '+tid,displayName=label,band=band,jamSupported=True,
            track=dict(id=tid,quality=quality,age=age,state='STALE' if age>6 else 'FRESH',rangeNm=distance)))
    names=[]
    def snapshot(name, report, ready=True, width=660, picker=False, page='OPERATE'):
        fixture.lua.execute(f"findButton('HSD').click(); window:setSize({width},window.height); now=now+.3; hook.onSimulationFrame()")
        fixture.update(ready=ready,status=report,targets=targets,message='')
        fixture.lua.execute(f"findButton('{page}').click()")
        if picker:
            fixture.lua.execute("for _,w in ipairs(widgets) do if w._growlerPodChannel=='P3:2' then w.click(); break end end")
        render(fixture,page,output/name,select_page=not picker); names.append(name)
    snapshot('01-two-pods.png',base)
    three=copy.deepcopy(base); three.update(jammingPods=[p3,p6,p9],heat=12,offPods=2,loadout='2xALQ249_1xALQ99')
    snapshot('02-three-pods.png',three)
    snapshot('03-channel-picker.png',base,picker=True)
    snapshot('04-three-pod-picker.png',three,picker=True)
    snapshot('05-small-two-pods.png',base,width=396)
    snapshot('06-small-three-pods.png',three,width=396)
    snapshot('07-unavailable.png',base,ready=False)
    empty=copy.deepcopy(base); empty['jammingPods']=[]; empty.update(offPods=0,defPods=0,xmit=False)
    snapshot('08-no-pods.png',empty)
    one=copy.deepcopy(base); one['jammingPods']=[copy.deepcopy(p3)]; one['jammingPods'][0]['channels']=[[''],['']]
    one['jammingPods'][0]['used']=0; one.update(xmit=False,defPods=0)
    snapshot('09-one-pod-empty.png',one)
    blocked=copy.deepcopy(base); blocked['podAssignmentTransportVersion']=0
    snapshot('10-update-required.png',blocked)
    long=copy.deepcopy(three)
    long['jammingPods'][0].update(mode='DECEPTION',state='ACTIVE')
    long['jammingPods'][0]['channels'][0]=['T1111','Experimental radar long name','READY',4,0,41]
    long['jammingPods'][1]['channels'][1]=['T2222','Replacement emitter','TARGET LOST',0,0,False]
    snapshot('11-long-labels-and-lost.png',long)
    snapshot('12-configure.png',three,page='CONFIGURE')
    snapshot('13-small-configure.png',dict(three,f10Debug=False),page='CONFIGURE',width=396)
    data=dict(available=True,version=2,trackVersion=1,unit=three['unit'],
              ownship=dict(northM=0,eastM=0,headingDeg=35),contacts=[],total=3)
    for target,n,e in zip(targets[:3],[25,15,32],[-12,26,13]):
        track=target['track']
        track.update(ellipse=dict(majorM=190,minorM=60,headingDeg=25),contributors=1,
                     northM=n*1852,eastM=e*1852,latitude=41+n/60,longitude=33+e/48,
                     bearing=dict(northM=0,eastM=0,deg=22))
        target.update(selected=track['id']!='T13',harmCodes='110',category='SAM')
        data['contacts'].append(dict(target,northM=n*1852,eastM=e*1852))
    report={**three,**fixture.esm_status(), 'jammedSams':['Radar T17 022° 35nm JAMMED 6s']}
    for width in (660,396):
        fixture.lua.execute(f"window:setSize({width},window.height); now=now+.3; hook.onSimulationFrame()")
        fixture.update(status=report,tactical=data,targets=targets[:3],message='')
        fixture.lua.execute("findButton('HSD').click(); findMapTarget('Radar T17').click()")
        for tab,filename in [('MAP','hsd'),('EMITTERS','emitters'),('ESM','esm')]:
            if tab=='EMITTERS': fixture.lua.execute("findButton('EMITTERS').click(); findButton('Radar T17').click()")
            name=f'{filename}-{width}.png'
            render(fixture,tab,output/name)
            names.append(name)
    links='\n'.join(f'- [{name}]({name})' for name in names)
    (output/'README.md').write_text('# Pod channel card previews\n\n'
        'Generated from the production Lua widget tree and native skins with fictional server reports. '
        'Qt layout previews; not live DCS or headset captures. Two-pod OPERATE is 660 x 556, '
        'three-pod OPERATE is 660 x 666. Other pages are 660 x 694. Minimum width is 396. '
        'The blank title strip is retained for native window dragging.\n\n'+links+'\n\n'
        'Regenerate: `python docs/render_native_ui.py --pod-cards --output-dir screenshots/pod-channel-cards`.\n',encoding='utf-8')
    print('PASS: production pod and inspection views rendered with bounds/overlap assertions.')


def mfd_frames():
    """Exercise the actual panel projection, local datagram and device with a synthetic flight."""
    from lupa.lua51 import LuaRuntime

    source = Path(__file__).resolve().parents[1] / 'dcs'
    lua = LuaRuntime()
    lua.globals().tactical = lua.execute((source/'Growler_TacticalMap.lua').read_bytes())
    lua.execute("""
        now=1800000000; ready=true; running=true; uiReady=true; lastReply=now
        state={esm={task="FOCUS",goal="Q4",available=1,sharing="FLIGHT",plan="SAM",sector="FORWARD",
            focusSlots={"T11","NONE"},tdoaSlots={{id="NONE"},{id="NONE"}},watchIds={"T11","T12"}},
            xmit=false,unit="EA-18G",commandContext="preview",waypointExport=true,waypointEstimateVersion=1,
            esmSettingsVersion=4,esmSettingsTransportVersion=4,jammedSams={"b 047° 43nm JAMMED 6s"}}
        jamming={}
        state.jammingVersion=1; state.jammingTransportVersion=1
        state.jammingPods={{id="P3",type="ALQ249_MID",mode="BARRAGE",role="ATTACK",band="X",
            power="NORM",heat=12,capacity=2,state="IDLE",channels={}},
            {id="P6",type="ALQ99_LOW",mode="DECEPTION",role="PROTECT",band="L_S",
            power="HIGH",heat=18,capacity=1,state="READY",channels={{"","","READY"}}}}
        hsd={rangeIndex=4,declutter="MIN",dlinkScope="FLIGHT",jetAvailable=true}
        hook={onSimulationFrame=function()end,onSimulationStop=function()end}
        log={write=function()end}
        socket={gettime=function()return now end,udp=function()
            return {settimeout=function()return true end,close=function()end,
                setpeername=function()return true end,setsockname=function()return true end,
                send=function(_,v)request=v;return #v end,
                receivefrom=function()local v=request; request=nil; return v,"127.0.0.1",32123 end,
                sendto=function(_,v)reply=v;return #v end,
                receive=function()local v=reply; reply=nil; return v end}
        end}
        package.loaded.socket=socket
        params={LMDI_INDICATOR_INDEX=1,RMDI_INDICATOR_INDEX=2}
        function get_param_handle(name)
            return {get=function()return params[name] end,set=function(_,v)params[name]=v end}
        end
        function make_default_activity() end
        function get_aircraft_type()return "EA-18G" end
        function list_indication(id)
            if id==2 then return "GRW_R_READY GRW_MAP_HEADER"..(right and " GRW_R_PRIORITY" or "") end
            return "GRW_HSI_READY GRW_ESM_ENTRY"..(right and "" or " GRW_HSI_PRIORITY")
        end
        function tap(n) SetCommand(n,1); SetCommand(n,0) end
        targets={{name="a",displayName="Big Bird",track={id="T08",quality=1,state="FRESH",
            bearing={deg=312,northM=0,eastM=0}}},
            {name="b",displayName="Clam Shell",band="X",northM=29*1852,eastM=31*1852,
                track={id="T11",quality=3,state="FRESH",bearing={deg=47},age=1,northM=29*1852,
                       latitude=35,longitude=40,rangeNm=42.4}},
            {name="c",displayName="Flap Lid",northM=21*1852,eastM=24*1852,track={id="T12",quality=3}},
            {name="d",northM=3*1852,eastM=-24*1852,track={id="T14",quality=2}},
            {name="e",northM=-28*1852,eastM=7*1852,track={id="T16",quality=3}}}
        mapData={available=true,version=2,trackVersion=1,ownship={northM=0,eastM=0,headingDeg=30},contacts=targets}
    """)
    for name in ('device.lua','ew_panel.lua'):
        lua.execute((source/'mfd'/name).read_text().replace('0, "GRW_EW_CONFIG"', '55555, "'+'a'*64+'"'))
    lua.execute("""
        sequence=0; lastAccepted=0
        function send(kind,_,names)
            assert(kind=="jet_send" and names[1]=="b")
            sequence=sequence+1
        end
        function render() end
        post_initialize(); tap(3201); tap(3206)
        hsd.dlink={available=true,scope="FLIGHT",targets={},associations={},wingmen={
            {id="wing",label="1-2",northM=17*1852,eastM=-13*1852,headingDeg=70,tx=true}}}
        hsd.focus="b"; hsd.emitter="b"; pod=state.jammingPods[1]
        function snapshot()
            now=now+.25; lastReply=now
            for i=1,4 do update() end
            hook.onSimulationFrame(); update()
            assert(params.GRW_MAP_LIVE==1 or (hsd.jetBusy and params.GRW_R_MAP_OPEN==0))
        end
    """)
    # Capture both DDIs from the same panel reply. Only the test fixture
    # supplies state transitions, without dispatching a mission command.
    for change in (
        'right=true',
        'right=false; targets[2].track.quality=4; tap(3208); tap(3105); tap(3105); '
        'pod.channels={{"T11","Radar","STANDBY",4}}; hsd.decentered=true',
        'state.xmit=true; pod.state="ACTIVE"; pod.heat=42; pod.channels[1][3]="JAMMED"; '
        'pod.channels[2]={"T12","Radar","REACQ",3}; tap(3209); hsd.decentered=false; hsd.expandName="b"',
        'pod.channels[1][3]="Q3 REQUIRED"; pod.channels[1][4]=2; targets[2].track.quality=2; hsd.expandName=nil',
        'tap(3207)',
        'tap(3208); tap(3204)',
        'tap(3210)',
        'state.xmit=false; tap(3216); tap(3216); tap(3105); tap(3105)',
        'tap(3215)',
    ):
        lua.execute(change+'; snapshot()')
        yield dict(lua.globals().params.items())
    # Consume the confirmation request before another cockpit poll can replace it.
    lua.execute('tap(3215); now=now+.25; hook.onSimulationFrame(); update()')
    lua.execute('assert(sequence==1 and hsd.jetBusy and params.GRW_R_MAP_OPEN==0)')
    yield dict(lua.globals().params.items())


def render_mfd_probe(output):
    """Draw the DDI Lua using the simulated device snapshots from mfd_frames."""
    import math
    from lupa.lua51 import LuaRuntime
    from PySide6.QtGui import QPen

    fontfile = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts/consola.ttf'
    if fontfile.exists():
        QFontDatabase.addApplicationFont(str(fontfile))
    lua = LuaRuntime()
    lua.execute("""
        MDG_init_specifics='MDI_left_specifics.lua'
        STROKE_FNT_DFLT_120=24; STROKE_FNT_DFLT_100=20; STROKE_FNT_DFLT_150=30
        STROKE_FNT_DFLT_200=40
        PB_positions={}
        for i=0,4 do
            PB_positions[5-i]={-500,307-i*167}
            PB_positions[11+i]={500,307-i*167}
            PB_positions[6+i]={-336+169*i,500}
            PB_positions[20-i]={-336+169*i,-500}
        end
        -- Use a non-unit synthetic indicator scale to exercise the controller
        -- gains, then convert the result back to DDI space for the painter.
        function GetScale() return 0.000125 end
        function addPlaceholderParam(n,p,parent,c,h)
            shown[n]=not parent or shown[parent]
            if not shown[n] then return end
            if c[1][1]=="move_left_right_using_parameter" then
                if h[3] and params[h[3]]<=c[3][3] then shown[n]=false; return end
                offsets[n]={params[h[1]]*c[1][3]/GetScale(),params[h[2]]*c[2][3]/GetScale(),
                            math.deg(h[4] and params[h[4]]*c[4][3] or 0)}
            else
                local v=params[h[1]]
                shown[n]=v>c[1][3] and v<c[1][4]
                offsets[n]=offsets[parent]
            end
        end
        function place(p,parent)
            local o=offsets[parent] or {0,0,0}
            local rad=math.rad(o[3])
            return {o[1]+p[1]*math.cos(rad)-p[2]*math.sin(rad),o[2]+p[1]*math.sin(rad)+p[2]*math.cos(rad)},o[3]
        end
        function addPlaceholder(n,p,parent,c)
            if c[1][1]=="MPD_HSI_PB_Label_Main_PB_6_10" then shown[n]=shown[parent]; return end
            assert(c[1][1]=="TDC_assignedDisplay")
            shown[n]=shown[parent] and priority
        end
        function addStrokeText(n,v,s,a,p,parent)
            if shown[parent] then textAt(v,p[1],p[2],s) end
        end
        function addStrokeTextParam(n,v,s,a,p,parent,c,h,f)
            if shown[parent] then p=place(p,parent); textAt(params[h[1]],p[1],p[2],s) end
        end
        function addStrokeBox(n,w,h,a,p,parent)
            if shown[parent] then p=place(p,parent); boxAt(p[1],p[2],w,h,false) end
            return {}
        end
        function addStrokeLine(n,l,p,r,parent,c)
            if shown[parent] then local q,a=place(p,parent); lineAt(q[1],q[2],l,r+a,c~=nil) end
        end
    """)
    page = (Path(__file__).resolve().parents[1]/'dcs/mfd/page.lua').read_text()
    radar = (Path(__file__).resolve().parents[1]/'dcs/mfd/radar.lua').read_text()
    def label(value, x, y, size, color):
        font = QFont('Consolas')
        font.setPixelSize(round(size))
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(QPointF(x-painter.fontMetrics().horizontalAdvance(value)/2,y+size*.32),value)

    green = '#95ffb9'
    frames = list(mfd_frames())
    def sheet(filename, title, columns, views):
        nonlocal image, painter
        rows = len(views)//columns
        width,height = 24+512*columns, 100+574*rows
        image = QImage(width, height, QImage.Format_RGB32)
        image.fill(QColor('#111c25'))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        try:
            label('EA-18G   /   '+title+'   /   REV 24',width/2,34,25,'#eef6fa')
            for n,(index,right,caption) in enumerate(views):
                frame(frames[index],right,caption,268+512*(n%columns),360+574*(n//columns))
            label('Generated preview   /   Simulated aircraft and emitter data   /   CJS rendering and VR checks pending',
                  width/2,height-22,15,'#9bbed0')
        finally:
            painter.end()
        assert image.save(str(output/filename))

    image = painter = None
    def frame(params,right,title,cx,cy):
        label(title,cx,cy-277,21,'#cff3e1')
        painter.fillRect(cx-250,cy-248,500,500,QColor('#030b08'))

        def text_at(value,u,v,size):
            label(value,cx+u*.48,cy-v*.48,size*.64,green)

        def box(u,v,w,h,diamond):
            painter.save()
            painter.translate(cx+u*.48,cy-v*.48)
            painter.rotate(45 if diamond else 0)
            painter.setPen(QPen(QColor(green),1.5))
            painter.drawRect(round(-w*.24),round(-h*.24),round(w*.48),round(h*.48))
            painter.restore()

        def line(u,v,length,rotation,yellow):
            painter.setPen(QPen(QColor('#fff196' if yellow else green),1.8 if yellow else 1.0))
            x,y = cx+u*.48,cy-v*.48
            painter.drawLine(QPointF(x,y),QPointF(x-math.sin(math.radians(rotation))*length*.48,y-math.cos(math.radians(rotation))*length*.48))

        g = lua.globals()
        g.textAt, g.boxAt, g.lineAt = text_at, box, line
        g.priority = not params["GRW_ESM_PRIORITY"] if right else bool(params["GRW_ESM_PRIORITY"])
        if g.priority:
            box(448,455,18,18,True)
        text_at('1248',2,-481,24)
        g.MDG_init_specifics = "MDI_right_specifics.lua" if right else "MDI_left_specifics.lua"
        main = not params['GRW_ESM_OPEN']
        g.shown = lua.table(HSI_Main_Root_PB_1_5=main)
        if main:
            text_at('POS/INS',-336,475,20)
            text_at('SCL/40',2,475,20)
            text_at('HSI MAIN',0,0,24)
            if params['GRW_HSI_ACL']:
                text_at('ACL',-462,-361,20)
                box(-462,-361,72,42,False)
        if main and params['GRW_HSI_UPDATE']:
            text_at('UPDT',-167,475,20)
        g.params = lua.table_from(params)
        g.offsets = lua.table()
        lua.execute(radar if right else page)
    for acl,updt in ((0,0),(1,0),(1,1)):
        frames.append(dict(frames[0], GRW_ESM_OPEN=0, GRW_HSI_ACL=acl, GRW_HSI_UPDATE=updt))
    sheet('hsi-entry.png', 'HSI ENTRY MARKERS', 3, [
        (-3,False,'PB1   /   ACL ABSENT'), (-2,False,'PB7   /   ACL VISIBLE'),
        (-1,False,'HOLD PB7   /   ACL AND UPDT')])
    sheet('mfd-test.png', 'LEFT HSI   +   RIGHT RDR ATTK', 2, [
        (0,False,'01   BUILD THE TRACK'), (0,True,'HSD   /   INSPECT'),
        (1,False,'02   ASSIGN A CHANNEL'), (1,True,'HSD   /   HEADING UP'),
        (2,False,'03   MONITOR TRANSMISSION'), (2,True,'HSD   /   EXPAND')])
    sheet('mfd-detail.png', 'CHANNELS AND COLLECTION', 2, [
        (3,False,'01   QUALITY ALERT'), (4,False,'02   REBUILD WITH CHANNEL HELD'),
        (5,False,'03   AUTOMATIC PROTECTION'), (6,False,'04   DATA SETTINGS')])
    sheet('emit-waypoint.png', 'EMIT   /   SEND TO F-18', 3, [
        (7,False,'01   SELECT DESTINATION'), (8,False,'02   CONFIRM OVERWRITE'),
        (9,False,'03   ENTER WAYPOINT')])


def render_hsd_demo(output):
    """Render the offline example using its own SVG and page transitions."""
    from PySide6.QtQml import QJSEngine
    from PySide6.QtSvg import QSvgRenderer
    QFontDatabase.addApplicationFont(str(Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts/consola.ttf'))
    engine = QJSEngine()
    html = Path(__file__).with_name('hsd-demo.html').read_text(encoding='utf-8')
    source = html.split('<script>', 1)[1].split('</script>', 1)[0]
    script = source + """
        render(); action('step'); action('step');
        const views = [render()];
        action('select'); action('expand');
        if (!expanded || selected!==1) throw Error('cursor selection');
        action('back'); press(5); views.push(render());
        press(2); press(11); press(6); press(11);
        if (page!=='MAP' || scale!==80 || listRange!==80 || selected!==2) throw Error('list');
        press(7); views.push(render()); press(2);
        press(8); press(3); views.push(render());
        press(9); views.push(render());
        press(10); views.push(render()); press(4);
        action('hsd'); action('hsd');
        if (page!=='CFG' || messages || section!==3 || pod!==1) throw Error('memory');
        action('back'); render(); slew(-230,-96); action('select');
        if (page!=='STAT' || historyView) throw Error('slew');
        action('focus'); action('step');
        if (cursor || focused) throw Error('focus');
        views
    """
    views = engine.evaluate(script)
    if views.isError():
        raise ValueError(views.toString())
    image = QImage(1040, 1560, QImage.Format_RGB32)
    image.fill(QColor('#10151a'))
    painter = QPainter(image)
    try:
        for i in range(6):
            svg = QSvgRenderer(views.property(i).toString().encode())
            assert svg.isValid()
            painter.save()
            painter.translate(10 + 520*(i%2), 10 + 520*(i//2))
            painter.scale(500/640, 500/640)
            svg.render(painter, QRect(0, 0, 640, 640).toRectF())
            painter.restore()
    finally:
        painter.end()
    assert image.save(str(output/'hsd-demo.png'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=Path('screenshots/current'))
    track_views=parser.add_mutually_exclusive_group()
    track_views.add_argument('--hsd-demo',action='store_true',help='Render offline HSD example pages')
    track_views.add_argument('--mfd-test',action='store_true',help='Render HSI, ESM, JAM, MON and HSD cockpit previews')
    track_views.add_argument('--tracks',action='store_true',help='Render passive ESM track views')
    track_views.add_argument('--track-progress',action='store_true',help='Render actual timed estimator snapshots')
    track_views.add_argument('--esm-guide',action='store_true',help='Render the toggleable ESM flight guide')
    track_views.add_argument('--esm-settings',action='store_true',help='Render the separate ESM settings tab')
    track_views.add_argument('--jamming',action='store_true',help='Render per-pod jamming controls and disabled states')
    track_views.add_argument('--pod-cards',action='store_true',help='Render two/three pod cards and channel target selection')
    args=parser.parse_args()
    output=args.output_dir
    output.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    if args.hsd_demo:
        return render_hsd_demo(output)
    if args.mfd_test:
        return render_mfd_probe(output)
    for filename in ('segoeui.ttf','segoeuib.ttf'):
        fontfile=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/filename
        if fontfile.exists():
            assert QFontDatabase.addApplicationFont(str(fontfile))>=0
    spec=importlib.util.spec_from_file_location('native_ui_fixture',Path('tests/test_native_panel_lua.py'))
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    fixture=module.NativePanelLuaTests(); fixture.setUp()
    status=dict(player='Demo pilot',unit='[EA-18G] Growler',xmit=True,power='NORM',
                preset='BALANCED',heat=38,offPods=2,defPods=1,loadout='3xALQ99',
                band='BOTH',offensiveBias='AUTO',defensiveSector='ANY',rwr=True,
                rwrMode='NORMAL',displayMode='COMPACT',messages='NORM',f10Available=True,f10Markers=True,
                transmitterLocations=True,transmitterFilters=True,transmitterRange=True,
                waypointExport=True,missionVersion='1.18',targetScope='RADAR')
    status['jammedSams']=fixture.lua.table_from(['SA10-1 031\u00b0 23nm JAMMED 8s','SA10-4 032\u00b0 24nm REACQ 3s'])
    base_reports=status['jammedSams']
    tactical={'version':1,'available':True,'unit':'[EA-18G] Growler',
              'ownship':{'northM':0,'eastM':0,'headingDeg':35},'total':3,'omitted':0,
              'contacts':[{'name':'SA10-1','displayName':'Flap Lid','parentGroup':'SA-10 Battery','northM':20*1852,'eastM':12*1852,'selected':True,'category':'SAM','heightFt':120},
                          {'name':'SA10-4','displayName':'Big Bird','parentGroup':'SA-10 Battery','northM':20*1852+400,'eastM':12*1852+450,'selected':True,'category':'SAM','heightFt':160},
                          {'name':'Early warning radar','displayName':'Box Spring','northM':55*1852,'eastM':-20*1852,'selected':False,'category':'EWR','heightFt':85}]}
    targets=[
        {'name':'SA10-1','displayName':'Flap Lid','parentGroup':'SA-10 Battery','selected':True,'rangeNm':23.4,'category':'SAM','harmCodes':'110'},
        {'name':'SA10-4','displayName':'Big Bird','parentGroup':'SA-10 Battery','selected':True,'rangeNm':23.9,'category':'SAM','harmCodes':'104'},
        {'name':'Early warning radar','displayName':'Box Spring','selected':False,'rangeNm':58.5,'category':'EWR','harmCodes':'101'},
    ]
    connected=dict(available=True,busy=False,message='Waypoint export connected')
    fixture.update(status=status,tactical=tactical,message='',locations={**tactical,'page':1,'filter':'ALL'},targets=targets,jet=connected)
    fixture.lua.execute('window.hotkey()')
    if args.pod_cards:
        render_pod_card_views(fixture,status,output)
        return
    if args.jamming:
        render_jamming_views(fixture,status,output)
        return
    if args.esm_settings:
        render_esm_settings(fixture,status,output)
        return
    if args.esm_guide:
        render_guide_views(fixture,status,output)
        return
    if args.track_progress:
        render_track_progress(fixture,status,output)
        return
    if args.tracks:
        render_track_views(fixture,status,output)
        return
    qa=Path('build/native-ui-preview'); qa.mkdir(parents=True,exist_ok=True)
    views=[('01-operate.png','OPERATE'),('02-emitters.png','EMITTERS'),('03-hsd.png','HSD'),
           ('04-hsd-expanded.png','HSD expanded'),('05-configure.png','CONFIGURE'),('06-configure-small.png','CONFIGURE at minimum size'),
           ('07-hsd-expand-select.png','Choose entity to expand'),('08-send-to-jet.png','Choose emitters for jet'),
           ('09-transfer-overlay.png','Transfer in progress')]
    for page,name in [('OPERATE','01-operate.png'),('EMITTERS','02-emitters.png'),('MAP','03-hsd.png'),
                      ('CONFIGURE','05-configure.png')]:
        render(fixture,page,output/name)
    fixture.lua.execute("window:setSize(396,432)")
    render(fixture,'CONFIGURE',output/'06-configure-small.png')
    fixture.lua.execute("window:setSize(660,720); findButton('HSD').click(); findButton('EXPAND x4').click()")
    render(fixture,'MAP',output/'07-hsd-expand-select.png')
    fixture.lua.execute("findButton('CANCEL EXPAND').click()")
    cluster={'available':True,'unit':'[EA-18G] Growler','total':3,
             'ownship':{'northM':0,'eastM':0,'headingDeg':35},
             'contacts':[{'name':'SA10-1','northM':25*1852,'eastM':-15*1852,'selected':True},
                         {'name':'SA10-2','northM':25*1852+400,'eastM':-15*1852+450,'selected':False},
                         {'name':'SA10-4','northM':25*1852-600,'eastM':-15*1852-200,'selected':True}]}
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    for contact,designation in zip(cluster['contacts'],('Flap Lid','Clam Shell','Big Bird')):
        contact['displayName']=designation
    status['jammedSams']=fixture.lua.table_from(['SA10-1 329\u00b0 29nm JAMMED 8s','SA10-4 329\u00b0 29nm BURNTHROUGH','SA10-2 329\u00b0 29nm REACQ 3s'])
    fixture.update(status=status,tactical=cluster,message='',targets=[{'name':c['name'],'displayName':c['displayName'],'selected':c['selected']} for c in cluster['contacts']])
    fixture.lua.execute("findButton('HSD').click(); findButton('EXPAND x4').click(); findMapTarget('SA10-1').click()")
    render(fixture,'MAP',output/'04-hsd-expanded.png')
    fixture.lua.execute("findButton('RETURN').click(); window:setSize(396,window.height)")
    render(fixture,'MAP',qa/'ui-preview-hsd-small.png')
    fixture.lua.execute("findButton('EXPAND x4').click(); findMapTarget('SA10-1').click()")
    render(fixture,'MAP',qa/'ui-preview-hsd-expanded-small.png')
    fixture.lua.execute("findButton('RETURN').click()")
    fixture.lua.execute('window:setSize(660,window.height); now=now+.3; hook.onSimulationFrame()')
    status['jammedSams']=base_reports
    fixture.update(status=status,tactical=tactical,targets=targets,message='',locations={**tactical,'page':1,'filter':'ALL'},jet=connected)
    fixture.lua.execute("findButton('EMITTERS').click(); findButton('SEND TO JET').click(); findButton('SA10-1').click(); findButton('SA10-4').click()")
    render(fixture,'EMITTERS',output/'08-send-to-jet.png')
    fixture.lua.execute("findButton('SEND 1 TO JET').click(); now=now+.3; hook.onSimulationFrame()")
    fixture.update(status=status,targets=targets,tactical=tactical,message='',jet=dict(available=True,busy=True,message='Entering WPT 51 - Big Bird'))
    render(fixture,'EMITTERS',output/'09-transfer-overlay.png')
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    fixture.update(status=status,targets=targets,tactical=tactical,message='',jet=connected)
    fixture.lua.execute('window:setSize(396,720)')
    render(fixture,'OPERATE',qa/'ui-preview-small.png')
    fixture.lua.execute('window:setSize(660,432); now=now+.3; hook.onSimulationFrame()')
    fixture.update(ready=False,targets=[])
    render(fixture,'OPERATE',qa/'ui-preview-offline.png')
    # Additional radar-control states, kept beside the normal affected views.
    fixture.lua.execute('window:setSize(660,720); now=now+.3; hook.onSimulationFrame()')
    status['jammedSams']=fixture.lua.table_from(['SA10-1 031\u00b0 23nm SUPPRESSING',
        'SA10-4 032\u00b0 24nm UNAVAILABLE'])
    fixture.update(status=status,tactical=tactical,targets=targets,message='',jet=connected)
    render(fixture,'OPERATE',output/'10-emission-pending.png')
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    dense={'available':True,'unit':'[EA-18G] Growler','total':12,'omitted':0,
           'ownship':{'northM':0,'eastM':0,'headingDeg':35},'contacts':[]}
    dense_targets=[]
    for i in range(12):
        name=f'Battery Alpha radar {i+1:02}'
        designation=('Big Bird','Big Bird','Clam Shell','Flap Lid','Straight Flush',
                     'Experimental search radar for long label preview')[i%6]
        dense['contacts'].append(dict(name=name,displayName=designation,
            northM=20*1852+(i%4)*200,eastM=12*1852+(i//4)*200,
            category='SAM',selected=i<2))
        dense_targets.append(dict(name=name,displayName=designation,parentGroup='SA-10 Battery Alpha',
            category='SAM',harmCodes={'Big Bird':'104','Clam Shell':'103','Flap Lid':'110',
                                     'Straight Flush':'108'}.get(designation,''),selected=i<2,rangeNm=23.5))
    status['jammedSams']=fixture.lua.table_from([])
    fixture.update(status=status,tactical=dense,targets=dense_targets,message='')
    render(fixture,'MAP',output/'11-dense-radars.png')
    render(fixture,'EMITTERS',output/'12-radar-labels.png')
    fixture.lua.execute('window:setSize(396,720); now=now+.3; hook.onSimulationFrame()')
    fixture.update(status=status,tactical=dense,targets=dense_targets,message='')
    render(fixture,'EMITTERS',output/'13-radar-labels-small.png')
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    fixture.update(ready=False,status={},tactical={'available':False,'contacts':[]},targets=[],message='Relay unavailable')
    render(fixture,'MAP',output/'14-stale-radars.png')
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    fixture.update(ready=True,status=status,tactical={'available':True,'ownship':{'northM':0,'eastM':0},'contacts':[]},targets=[],message='')
    render(fixture,'EMITTERS',output/'15-empty-radars.png')
    overview=QImage(1416,1720,QImage.Format.Format_ARGB32)
    overview.fill(QColor('#101820'))
    painter=QPainter(overview)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.setPen(QColor('#e7eef4'))
    font=QFont('Segoe UI'); font.setBold(True); font.setPixelSize(28); painter.setFont(font)
    painter.drawText(QRect(24,12,1368,40),'GROWLER / EW — CURRENT UI')
    font.setPixelSize(16); painter.setFont(font); painter.setPen(QColor('#9aafbd'))
    painter.drawText(QRect(24,52,1368,26),'Rendered from current Lua widgets with sample data; not live DCS captures.')
    for index,(filename,label) in enumerate(views):
        x=24+(index%3)*464; y=96+(index//3)*536
        painter.setPen(QColor('#50dfb0'))
        painter.drawText(QRect(x,y,440,30),label)
        painter.drawImage(QRect(x,y+32,440,480),QImage(str(output/filename)))
    painter.end()
    assert overview.save(str(output/'overview.png'))
    additional=[('10-emission-pending.png','Pending and unavailable emission control'),
                ('11-dense-radars.png','Dense radar cluster'),('12-radar-labels.png','Radar names and selection'),
                ('13-radar-labels-small.png','Radar names at small width'),('14-stale-radars.png','Stale data'),
                ('15-empty-radars.png','Empty discovery list')]
    links='\n'.join(f'- [{label}]({filename})' for filename,label in views+additional)
    (output/'README.md').write_text('# Current UI previews\n\n'
        'Generated from the current native Lua widget tree and skins using fictional sample data. '
        'These are Qt-rendered layout previews, not live DCS or headset captures. Normal panels are 660 × 720 pixels; '
        'the small, stale and empty cases use 396 × 720. The harness disables native terrain; any '
        'MAP unavailable line is a fixture limitation, not live terrain evidence.\n\n'
        '![Overview](overview.png)\n\n'+links+'\n\n'
        'Regenerate from the repository root with `python docs/render_native_ui.py` '
        '(requires PySide6 and lupa). Use `--output-dir` to choose another folder. '
        'The [ESM tab previews](ESM-README.md) include all three sections and request/retention states.\n',encoding='utf-8')
    render_esm_settings(fixture,status,output)
    print(f'PASS: fifteen UI views and overview saved to {output}; minimum-size and offline previews fit.')


if __name__=='__main__':
    main()
