"""Render layout previews from the actual Lua widget tree and skins.

Uses a simulated server state and Qt to approximate DCS text rendering. These
images are layout previews, not screenshots of the native DCS renderer.
Run from the project root with PySide6 and lupa available.
"""
import argparse
import importlib.util
import os
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter


def color(value):
    value=str(value or '0x101820ff')
    return QColor('#'+value[2:8])


def render(fixture, page, output):
    tab="HSD" if page=="MAP" else page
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
    painter.drawText(QRect(12,0,width-24,header),Qt.AlignmentFlag.AlignVCenter,'GROWLER | EW CONTROL')
    visible=[]
    transfer=any(w['visible'] and w['text']=='DATA TRANSFER IN PROGRESS'
                 for _,w in fixture.lua.globals().widgets.items())
    for _,widget in fixture.lua.globals().widgets.items():
        if not widget['visible']: continue
        b=widget['bounds']
        rect=QRect(b['x'],b['y']+header,b['w'],b['h'])
        assert 0<=b['x'] and 0<=b['y'] and rect.right()<width and rect.bottom()<height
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
        if not widget['_mapLayer'] and not transfer_background:
            for previous in visible:
                assert not previous.intersects(rect),f'Overlapping widgets on {page}: {widget["text"]}'
            visible.append(rect)
        state='released' if widget['enabled'] else 'disabled'
        skin=widget['skin']['skinData']['states'][state][1]
        background=skin['bkg']
        if background:
            painter.fillRect(rect,color(background['center_top']))
            painter.fillRect(rect.adjusted(1,1,-1,-1),color(background['center_center']))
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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=Path('screenshots/current'))
    args=parser.parse_args()
    output=args.output_dir
    output.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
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
                waypointExport=True,missionVersion='1.8',targetScope='RADAR')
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
    qa=Path('build/native-ui-preview'); qa.mkdir(parents=True,exist_ok=True)
    views=[('01-operate.png','OPERATE'),('02-emitters.png','EMITTERS'),('03-hsd.png','HSD'),
           ('04-hsd-expanded.png','HSD expanded'),('05-configure.png','CONFIGURE'),('06-display.png','DISPLAY'),
           ('07-hsd-expand-select.png','Choose entity to expand'),('08-send-to-jet.png','Choose emitters for jet'),
           ('09-transfer-overlay.png','Transfer in progress')]
    for page,name in [('OPERATE','01-operate.png'),('EMITTERS','02-emitters.png'),('MAP','03-hsd.png'),
                      ('CONFIGURE','05-configure.png'),('DISPLAY','06-display.png')]:
        render(fixture,page,output/name)
    fixture.lua.execute("findButton('HSD').click(); findButton('EXPAND x4').click()")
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
        '(requires PySide6 and lupa). Use `--output-dir` to choose another folder.\n',encoding='utf-8')
    print(f'PASS: fifteen UI views and overview saved to {output}; minimum-size and offline previews fit.')


if __name__=='__main__':
    main()
