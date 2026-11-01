"""Optional contract check against an installed DCS Lua GUI loader.

Only GPU widget construction and skins are stubbed. The dialog parsing and
parameter adapters are DCS's real files, not reimplementations. This is not a
live DCS or VR rendering test.
"""
import os
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime


class InstalledDcsDialogTests(unittest.TestCase):
    def test_actual_window_supports_map_child_enumeration_and_indexed_insertion(self):
        root=Path(os.environ.get('GROWLER_DCS_ROOT', r'C:\Program Files\Eagle Dynamics\DCS World Server'))
        binding=root/'dxgui/bind/Window.lua'
        if not binding.exists():
            self.skipTest('Set GROWLER_DCS_ROOT to check the installed DCS Window')
        lua=LuaRuntime(unpack_returned_tuples=True)
        lua.globals().windowPath=str(binding).replace('\\','/')
        lua.execute('''
          children={}; registry={}
          package.loaded.Factory={setBaseClass=function(m,b) setmetatable(m,{__index=b}) end}
          package.loaded.Widget={widgets=registry}
          package.loaded.LayoutFactory={}
          package.loaded.dxgui={
            WindowGetWidgetCount=function() return #children end,
            WindowGetWidget=function(_,index) return children[index+1] end,
            WindowInsertWidget=function(_,ptr,index) table.insert(children,index and index+1 or #children+1,ptr) end
          }
          assert(loadfile(windowPath))()
          local api=package.loaded.Window
          local window=setmetatable({widget='root'},{__index=api})
          local anchor={widget='anchor'}; registry.anchor=anchor
          local overlay={widget='overlay'}; registry.overlay=overlay
          local map={widget='map'}; registry.map=map
          window:insertWidget(anchor); window:insertWidget(overlay)
          assert(window.getWidgetIndex==nil, 'Panel method is not part of Window')
          local anchorIndex
          for i=0,window:getWidgetCount()-1 do
            if window:getWidget(i)==anchor then anchorIndex=i; break end
          end
          window:insertWidget(map,assert(anchorIndex)+1)
          assert(window:getWidget(0)==anchor)
          assert(window:getWidget(1)==map)
          assert(window:getWidget(2)==overlay)
        ''')

    def test_actual_loader_accepts_bounds_and_rejects_old_nested_shape(self):
        root = Path(os.environ.get('GROWLER_DCS_ROOT', r'C:\Program Files\Eagle Dynamics\DCS World Server'))
        loader = root / 'dxgui' / 'loader'
        if not (loader / 'DialogLoader.lua').exists():
            self.skipTest('Set GROWLER_DCS_ROOT to check the installed DCS loader')
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.globals().loaderPath = str(loader).replace('\\', '/')
        lua.globals().dialogPath = str(Path('dcs/Growler_NativePanel.dlg').resolve()).replace('\\', '/')
        lua.execute('''
          package.path=loaderPath..'/?.lua;'..package.path
          package.loaded.Factory={createClass=function(spec)
            spec.new=function(...)
              local o=setmetatable({}, {__index=spec}); spec.construct(o,...); return o
            end
            return spec
          end}
          package.loaded.LayoutFactory={}
          package.loaded.Skin={getSkin=function() return {skinData={}} end}
          local function nativeWidget()
            return {
              setBounds=function(self,x,y,w,h)
                assert(type(x)=='number' and type(y)=='number' and type(w)=='number' and type(h)=='number',
                       'Native bounds require four numbers')
                self.bounds={x=x,y=y,w=w,h=h}
              end,
              setText=function() end,setSkin=function() end,insertWidget=function() end,
              setResourceString=function() end
            }
          end
          package.loaded.Window={new=nativeWidget}
          package.loaded.Button={new=nativeWidget}
          realLoader=require('DialogLoader')
          window=realLoader.spawnDialogFromFile(dialogPath)
          assert(window.bounds.w==660 and window.bounds.h==720)
          local spec=realLoader.loadFile(dialogPath)
          spec.params.bounds={spec.params.bounds}
          local ok,err=pcall(realLoader.spawnWidget,'old',spec,nil,'test')
          assert(not ok and tostring(err):find('four numbers'), 'Old nested bounds must fail')
          button=realLoader.spawnWidget('test',{
            type='Button',params={text='TRANSMIT',bounds={x=12,y=153,w=309,h=35}},
            skin={params={name='buttonSkinAwacs'}}
          },nil,'test')
          assert(button.bounds.w==309)
        ''')
