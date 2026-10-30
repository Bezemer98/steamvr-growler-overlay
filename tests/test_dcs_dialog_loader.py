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
