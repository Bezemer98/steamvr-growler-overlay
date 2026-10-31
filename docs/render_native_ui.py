"""Render layout previews from the actual Lua widget tree and skins.

Uses a simulated server state and Qt to approximate DCS text rendering. These
images are layout previews, not screenshots of the native DCS renderer.
Run from the project root with PySide6 and lupa available.
"""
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
        if not widget['_mapLayer']:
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
    app=QGuiApplication([])
    for filename in ('segoeui.ttf','segoeuib.ttf'):
        fontfile=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/filename
        if fontfile.exists():
            assert QFontDatabase.addApplicationFont(str(fontfile))>=0
    spec=importlib.util.spec_from_file_location('native_ui_fixture',Path('tests/test_native_panel_lua.py'))
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    fixture=module.NativePanelLuaTests(); fixture.setUp()
    status=dict(player='Viper 1-1',unit='[EA-18G] Growler',xmit=True,power='NORM',
                preset='BALANCED',heat=38,offPods=2,defPods=1,loadout='3xALQ99',
                band='BOTH',offensiveBias='AUTO',defensiveSector='ANY',rwr=True,
                rwrMode='NORMAL',displayMode='COMPACT',messages='NORM',f10Available=True,f10Markers=True,transmitterLocations=True,transmitterFilters=True)
    status['jammedSams']=fixture.lua.table_from(['SA-10 Battery 031\u00b0 23nm JAMMED 8s','SA-6 Battery 111\u00b0 28nm REACQ 3s'])
    tactical={'version':1,'available':True,'unit':'[EA-18G] Growler',
              'ownship':{'northM':0,'eastM':0,'headingDeg':35},'total':3,'omitted':0,
              'contacts':[{'name':'SA-10 Battery','displayName':'SA-10','northM':20*1852,'eastM':12*1852,'selected':True,'category':'SAM','heightFt':120},
                          {'name':'SA-6 Battery','displayName':'SA-6','northM':-10*1852,'eastM':26*1852,'selected':True,'category':'SAM','heightFt':160},
                          {'name':'Early warning radar','displayName':'1L13 EWR','northM':55*1852,'eastM':-20*1852,'selected':False,'category':'EWR','heightFt':85}]}
    fixture.update(status=status,tactical=tactical,message='',locations={**tactical,'page':1,'filter':'ALL'},targets=[
        {'name':'SA-10 Battery','displayName':'SA-10','selected':True,'rangeNm':23.4,'category':'SAM','harmCodes':'103/104/110'},
        {'name':'SA-6 Battery','displayName':'SA-6','selected':True,'rangeNm':28.0,'category':'SAM','harmCodes':'108'},
        {'name':'Early warning radar','displayName':'1L13 EWR','selected':False,'rangeNm':58.5,'category':'EWR','harmCodes':'101'},
    ])
    fixture.lua.execute('window.hotkey()')
    qa=Path('build/native-ui-preview'); qa.mkdir(parents=True,exist_ok=True)
    for page in ('OPERATE','EMITTERS','MAP','CONFIGURE','DISPLAY'):
        folder=Path('docs') if page in ('OPERATE','EMITTERS','MAP') else qa
        render(fixture,page,folder/('ui-preview-'+page.lower()+'.png'))
    cluster={'available':True,'unit':'[EA-18G] Growler','total':3,
             'ownship':{'northM':0,'eastM':0,'headingDeg':35},
             'contacts':[{'name':'SA-10 STR','northM':25*1852,'eastM':-15*1852,'selected':True},
                         {'name':'SA-10 SR','northM':25*1852+400,'eastM':-15*1852+450,'selected':False},
                         {'name':'SA-15 TELAR','northM':25*1852-600,'eastM':-15*1852-200,'selected':True}]}
    fixture.lua.execute('now=now+.3; hook.onSimulationFrame()')
    for contact,designation in zip(cluster['contacts'],('SA-10','SA-10','SA-15')):
        contact['displayName']=designation
    status['jammedSams']=fixture.lua.table_from(['SA-10 STR 329\u00b0 29nm JAMMED 8s','SA-15 TELAR 329\u00b0 29nm BURNTHROUGH','SA-10 SR 329\u00b0 29nm REACQ 3s'])
    fixture.update(status=status,tactical=cluster,message='',targets=[{'name':c['name'],'displayName':c['displayName'],'selected':c['selected']} for c in cluster['contacts']])
    fixture.lua.execute("findButton('HSD').click(); findButton('EXPAND x4').click()")
    render(fixture,'MAP',Path('docs/ui-preview-hsd-expanded.png'))
    fixture.lua.execute("findButton('RETURN').click(); window:setSize(396,window.height)")
    render(fixture,'MAP',qa/'ui-preview-hsd-small.png')
    fixture.lua.execute("findButton('EXPAND x4').click()")
    render(fixture,'MAP',qa/'ui-preview-hsd-expanded-small.png')
    fixture.lua.execute("findButton('RETURN').click()")
    fixture.lua.execute('window:setSize(396,720)')
    render(fixture,'OPERATE',qa/'ui-preview-small.png')
    fixture.lua.execute('window:setSize(660,432); now=now+.3; hook.onSimulationFrame()')
    fixture.update(ready=False,targets=[])
    render(fixture,'OPERATE',qa/'ui-preview-offline.png')
    print('PASS: all five pages, minimum size, and offline preview fit; tactical drawing layers may overlap intentionally')


if __name__=='__main__':
    main()
